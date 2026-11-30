import { CfnOutput, Stack, type StackProps } from "aws-cdk-lib";
import * as lambda from "aws-cdk-lib/aws-lambda";
import * as sns from "aws-cdk-lib/aws-sns";
import { Construct } from "constructs";
import { join } from "node:path";
import { Agent } from "./agent.js";
import { Api } from "./api.js";
import { Auth } from "./auth.js";
import type { Config } from "./config.js";
import { Data } from "./data.js";
import { Pipeline } from "./pipeline.js";
import { Tools } from "./tools.js";
import { Web } from "./web.js";

export interface SupportStackProps extends StackProps {
  config: Config;
  appRoot: string;
  repoRoot: string;
}

/** The whole StackLift support sample in one stack. */
export class SupportStack extends Stack {
  constructor(scope: Construct, id: string, props: SupportStackProps) {
    super(scope, id, props);
    const { config, appRoot, repoRoot } = props;
    const name = config.project;
    const agentcoreName = name.replace(/-/g, "_");
    const logRetentionDays = config.logRetentionDays;
    const localstack = new URL(config.localstackEndpoint);

    // `make build` fills build/layer with the shared package and its dependencies.
    const layer = new lambda.LayerVersion(this, "SharedLayer", {
      layerVersionName: `${name}-shared`,
      code: lambda.Code.fromAsset(join(repoRoot, "build", "layer")),
      compatibleRuntimes: [lambda.Runtime.PYTHON_3_13],
      compatibleArchitectures: [lambda.Architecture.ARM_64],
    });

    const data = new Data(this, "Data", { name });
    const auth = new Auth(this, "Auth", { name, config });
    const tools = new Tools(this, "Tools", { name, appRoot, repoRoot, layer, logRetentionDays, data, auth });
    const agent = new Agent(this, "Agent", {
      name,
      agentcoreName,
      repoRoot,
      config,
      auth,
      gatewayUrl: tools.gateway.attrGatewayUrl,
    });

    const topic = new sns.Topic(this, "Notifications", { topicName: `${name}-notifications` });
    if (config.notificationEmail) {
      new sns.CfnSubscription(this, "TeamEmail", {
        topicArn: topic.topicArn,
        protocol: "email",
        endpoint: config.notificationEmail,
        filterPolicy: { audience: ["team"] },
      });
    }

    const pipeline = new Pipeline(this, "Pipeline", {
      name,
      repoRoot,
      layer,
      logRetentionDays,
      data,
      runtimeArn: agent.runtime.attrAgentRuntimeArn,
      topic,
      maxConcurrency: config.invokerMaxConcurrency,
      enableStopSession: config.enableStopSession,
    });

    const api = new Api(this, "Api", {
      name,
      repoRoot,
      layer,
      logRetentionDays,
      data,
      auth,
      workQueue: pipeline.workQueue,
      memoryArn: agent.memory.attrMemoryArn,
      memoryId: agent.memory.attrMemoryId,
      topic,
    });

    const web = new Web(this, "Web", {
      name,
      distributionId: config.target === "localstack" ? config.localstackSiteName : undefined,
    });
    const domainName = web.distribution.attrDomainName;
    const siteUrl =
      config.target === "aws"
        ? `https://${domainName}`
        : `${localstack.protocol}//${domainName}:${localstack.port || "4566"}`;

    // Outputs keep the names the scripts read (`snake_case` here, PascalCase in CloudFormation).
    const outputs: Record<string, string> = {
      region: this.region,
      table_prefix: data.tablePrefix,
      rules_path: data.rulesPath,
      user_pool_id: auth.userPool.userPoolId,
      web_client_id: auth.webClient.userPoolClientId,
      gateway_url: tools.gateway.attrGatewayUrl,
      openrouter_secret_arn: auth.openrouterSecret.secretArn,
      cognito_token_url: auth.tokenUrl,
      gateway_client_id: auth.gatewayClient.userPoolClientId,
      gateway_client_secret_arn: auth.gatewayClientSecret.secretArn,
      tools_scope: auth.toolsScope,
      runtime_arn: agent.runtime.attrAgentRuntimeArn,
      memory_id: agent.memory.attrMemoryId,
      api_url: api.url,
      site_url: siteUrl,
      site_bucket: web.bucket.bucketName,
      distribution_id: web.distribution.ref,
      work_queue_url: pipeline.workQueue.queueUrl,
      notifications_topic_arn: topic.topicArn,
      content_bucket: data.contentBucket.bucketName,
      features: JSON.stringify({
        long_term_memory: config.enableLongTermMemory,
        specialist_agent: config.enableSpecialistAgent,
        stop_session: config.enableStopSession,
      }),
      // Settings the web app reads from config.json at start; `make deploy` writes the file.
      web_config: this.toJsonString({
        apiUrl: api.url,
        region: this.region,
        userPoolId: auth.userPool.userPoolId,
        webClientId: auth.webClient.userPoolClientId,
        cognitoEndpoint:
          config.target === "aws"
            ? `https://cognito-idp.${this.region}.amazonaws.com/`
            : `${config.localstackEndpoint.replace(/\/$/, "")}/`,
        demoMode: config.demoMode,
      }),
    };
    for (const [key, value] of Object.entries(outputs)) {
      const id = key.replace(/(^|_)([a-z])/g, (_, __, letter: string) => letter.toUpperCase());
      new CfnOutput(this, id, { value });
    }
  }
}
