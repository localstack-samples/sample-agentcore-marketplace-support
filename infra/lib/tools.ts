import { Aws } from "aws-cdk-lib";
import * as agentcore from "aws-cdk-lib/aws-bedrockagentcore";
import * as iam from "aws-cdk-lib/aws-iam";
import type * as lambda from "aws-cdk-lib/aws-lambda";
import { Construct } from "constructs";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import type { Auth } from "./auth.js";
import type { Data } from "./data.js";
import { allow, PythonFunction } from "./function.js";

interface JsonSchema {
  type: string;
  description?: string;
  properties?: Record<string, JsonSchema>;
  required?: string[];
  items?: JsonSchema;
}

interface ToolSpec {
  name: string;
  description: string;
  inputSchema: JsonSchema;
}

// Each tool Lambda serves one or more gateway targets; a target's tools are in schemas/<target>.json.
const FUNCTIONS: Record<string, { targets: string[]; writesLabels: boolean }> = {
  orders: { targets: ["orders", "support"], writesLabels: false },
  returns: { targets: ["returns"], writesLabels: true },
  claims: { targets: ["claims"], writesLabels: false },
  knowledge: { targets: ["knowledge"], writesLabels: false },
};

function schema(spec: JsonSchema): agentcore.CfnGatewayTarget.SchemaDefinitionProperty {
  return {
    type: spec.type,
    description: spec.description,
    required: spec.required,
    items: spec.items && schema(spec.items),
    properties: spec.properties && Object.fromEntries(Object.entries(spec.properties).map(([k, v]) => [k, schema(v)])),
  };
}

export interface ToolsProps {
  name: string;
  appRoot: string;
  repoRoot: string;
  layer: lambda.ILayerVersion;
  logRetentionDays: number;
  data: Data;
  auth: Auth;
}

/** Tool Lambdas and the MCP gateway that exposes them to the agent. */
export class Tools extends Construct {
  readonly gateway: agentcore.CfnGateway;

  constructor(scope: Construct, id: string, props: ToolsProps) {
    super(scope, id);
    const { name, data, auth } = props;
    const rulesArn = `arn:${Aws.PARTITION}:ssm:${Aws.REGION}:${Aws.ACCOUNT_ID}:parameter${data.rulesPath}`;
    const bucket = data.contentBucket.bucketArn;
    const environment = {
      TABLE_PREFIX: data.tablePrefix,
      RULES_PATH: data.rulesPath,
      LABELS_BUCKET: data.contentBucket.bucketName,
      POLICIES_BUCKET: data.contentBucket.bucketName,
    };

    const functions: Record<string, lambda.IFunction> = {};
    for (const [key, settings] of Object.entries(FUNCTIONS)) {
      const statements = [
        allow(["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem", "dynamodb:Query"], data.tableAccess),
        allow(["ssm:GetParametersByPath"], [rulesArn, `${rulesArn}/*`]),
        allow(["s3:GetObject", "s3:ListBucket"], [bucket, `${bucket}/policies/*`]),
      ];
      if (settings.writesLabels) statements.push(allow(["s3:PutObject", "s3:GetObject"], [`${bucket}/labels/*`]));
      functions[key] = new PythonFunction(this, key, {
        name: `${name}-tools-${key}`,
        sourceDir: join(props.repoRoot, "lambdas", `tools_${key}`),
        layer: props.layer,
        environment,
        statements,
        logRetentionDays: props.logRetentionDays,
      }).function;
    }

    const role = new iam.Role(this, "GatewayRole", {
      assumedBy: new iam.ServicePrincipal("bedrock-agentcore.amazonaws.com", {
        conditions: { StringEquals: { "aws:SourceAccount": Aws.ACCOUNT_ID } },
      }),
    });
    const policy = new iam.Policy(this, "GatewayPolicy", {
      roles: [role],
      statements: [allow(["lambda:InvokeFunction"], Object.values(functions).map((fn) => fn.functionArn))],
    });

    this.gateway = new agentcore.CfnGateway(this, "Gateway", {
      name,
      roleArn: role.roleArn,
      protocolType: "MCP",
      authorizerType: "CUSTOM_JWT",
      authorizerConfiguration: {
        customJwtAuthorizer: {
          discoveryUrl: auth.discoveryUrl,
          allowedClients: [auth.gatewayClient.userPoolClientId],
        },
      },
    });
    this.gateway.node.addDependency(policy);

    for (const [key, settings] of Object.entries(FUNCTIONS)) {
      for (const target of settings.targets) {
        const tools: ToolSpec[] = JSON.parse(readFileSync(join(props.appRoot, "schemas", `${target}.json`), "utf8"));
        new agentcore.CfnGatewayTarget(this, `Target-${target}`, {
          name: target,
          gatewayIdentifier: this.gateway.attrGatewayIdentifier,
          credentialProviderConfigurations: [{ credentialProviderType: "GATEWAY_IAM_ROLE" }],
          targetConfiguration: {
            mcp: {
              lambda: {
                lambdaArn: functions[key].functionArn,
                toolSchema: {
                  inlinePayload: tools.map((tool) => ({
                    name: tool.name,
                    description: tool.description,
                    inputSchema: schema(tool.inputSchema),
                  })),
                },
              },
            },
          },
        });
      }
    }
  }
}
