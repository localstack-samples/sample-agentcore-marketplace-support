import { Aws } from "aws-cdk-lib";
import * as apigw from "aws-cdk-lib/aws-apigatewayv2";
import * as iam from "aws-cdk-lib/aws-iam";
import type * as lambda from "aws-cdk-lib/aws-lambda";
import type * as sns from "aws-cdk-lib/aws-sns";
import type * as sqs from "aws-cdk-lib/aws-sqs";
import { Construct } from "constructs";
import { join } from "node:path";
import type { Auth } from "./auth.js";
import type { Data } from "./data.js";
import { allow, PythonFunction } from "./function.js";

const ROUTES: Record<string, "customer" | "console"> = {
  "GET /me": "customer",
  "GET /me/orders": "customer",
  "POST /tickets": "customer",
  "GET /tickets": "customer",
  "GET /tickets/{id}": "customer",
  "GET /tickets/{id}/events": "customer",
  "POST /tickets/{id}/messages": "customer",
  "POST /tickets/{id}/human": "customer",
  "POST /tickets/{id}/csat": "customer",
  "GET /console/queue": "console",
  "GET /console/tickets/{id}": "console",
  "GET /console/tickets/{id}/events": "console",
  "POST /console/tickets/{id}/claim": "console",
  "POST /console/tickets/{id}/reply": "console",
  "POST /console/approvals/{id}": "console",
  "GET /console/metrics": "console",
};

export interface ApiProps {
  name: string;
  repoRoot: string;
  layer: lambda.ILayerVersion;
  logRetentionDays: number;
  data: Data;
  auth: Auth;
  workQueue: sqs.IQueue;
  memoryArn: string;
  memoryId: string;
  topic: sns.ITopic;
}

/** The HTTP API for the web app: customer and console handlers behind a Cognito JWT authorizer. */
export class Api extends Construct {
  readonly url: string;

  constructor(scope: Construct, id: string, props: ApiProps) {
    super(scope, id);
    const { name, data, auth } = props;
    const rulesArn = `arn:${Aws.PARTITION}:ssm:${Aws.REGION}:${Aws.ACCOUNT_ID}:parameter${data.rulesPath}`;
    const common = [
      allow(
        ["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem", "dynamodb:Query", "dynamodb:BatchWriteItem"],
        data.tableAccess,
      ),
      allow(["sqs:SendMessage"], [props.workQueue.queueArn]),
      allow(["bedrock-agentcore:CreateEvent"], [props.memoryArn]),
    ];
    const extra = {
      customer: [allow(["ssm:GetParametersByPath"], [rulesArn, `${rulesArn}/*`])],
      console: [allow(["sns:Publish"], [props.topic.topicArn])],
    };

    // Requests carry a bearer token, not cookies, so any origin may call the API.
    const api = new apigw.CfnApi(this, "Api", {
      name,
      protocolType: "HTTP",
      corsConfiguration: {
        allowOrigins: ["*"],
        allowMethods: ["GET", "POST", "OPTIONS"],
        allowHeaders: ["authorization", "content-type"],
        maxAge: 3600,
      },
    });

    const authorizer = new apigw.CfnAuthorizer(this, "Cognito", {
      apiId: api.ref,
      name: "cognito",
      authorizerType: "JWT",
      identitySource: ["$request.header.Authorization"],
      jwtConfiguration: { issuer: auth.issuer, audience: [auth.webClient.userPoolClientId] },
    });

    const integrations: Record<string, apigw.CfnIntegration> = {};
    for (const [key, statements] of Object.entries(extra)) {
      const handler = new PythonFunction(this, key, {
        name: `${name}-${key}-api`,
        sourceDir: join(props.repoRoot, "lambdas", `${key}_api`),
        layer: props.layer,
        statements: [...common, ...statements],
        logRetentionDays: props.logRetentionDays,
        environment: {
          TABLE_PREFIX: data.tablePrefix,
          RULES_PATH: data.rulesPath,
          WORK_QUEUE_URL: props.workQueue.queueUrl,
          MEMORY_ID: props.memoryId,
          NOTIFICATIONS_TOPIC_ARN: props.topic.topicArn,
        },
      }).function;
      handler.addPermission("ApiInvoke", {
        principal: new iam.ServicePrincipal("apigateway.amazonaws.com"),
        sourceArn: `arn:${Aws.PARTITION}:execute-api:${Aws.REGION}:${Aws.ACCOUNT_ID}:${api.ref}/*/*`,
      });
      integrations[key] = new apigw.CfnIntegration(this, `${key}Integration`, {
        apiId: api.ref,
        integrationType: "AWS_PROXY",
        integrationUri: `arn:${Aws.PARTITION}:apigateway:${Aws.REGION}:lambda:path/2015-03-31/functions/${handler.functionArn}/invocations`,
        payloadFormatVersion: "2.0",
      });
    }

    const stage = new apigw.CfnStage(this, "Default", {
      apiId: api.ref,
      stageName: "$default",
      autoDeploy: true,
      defaultRouteSettings: { throttlingBurstLimit: 50, throttlingRateLimit: 20 },
    });

    for (const [routeKey, handler] of Object.entries(ROUTES)) {
      const route = new apigw.CfnRoute(this, `Route ${routeKey}`, {
        apiId: api.ref,
        routeKey,
        target: `integrations/${integrations[handler].ref}`,
        authorizationType: "JWT",
        authorizerId: authorizer.ref,
      });
      stage.addResourceDependency(route);
    }

    // The API reports its own endpoint, which is right on AWS and on LocalStack.
    this.url = api.attrApiEndpoint;
  }
}
