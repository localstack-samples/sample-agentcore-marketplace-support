import { Aws, Fn } from "aws-cdk-lib";
import * as agentcore from "aws-cdk-lib/aws-bedrockagentcore";
import * as ecrAssets from "aws-cdk-lib/aws-ecr-assets";
import * as iam from "aws-cdk-lib/aws-iam";
import { Construct } from "constructs";
import { join } from "node:path";
import type { Auth } from "./auth.js";
import type { Config } from "./config.js";
import { allow } from "./function.js";

export interface AgentProps {
  name: string;
  agentcoreName: string;
  repoRoot: string;
  config: Config;
  auth: Auth;
  gatewayUrl: string;
}

const SPECIALIST_TARGET = "returns-specialist";

/** The agent image, its AgentCore Runtime and Memory, and the optional returns specialist. */
export class Agent extends Construct {
  readonly runtime: agentcore.CfnRuntime;
  readonly memory: agentcore.CfnMemory;

  constructor(scope: Construct, id: string, props: AgentProps) {
    super(scope, id);
    const { name, agentcoreName, config, auth } = props;
    const arnScope = `${Aws.REGION}:${Aws.ACCOUNT_ID}`;

    // CDK builds the image and pushes it to the bootstrap ECR repository. The tag is a hash
    // of the build context, so an unchanged agent is neither rebuilt nor pushed again.
    const image = new ecrAssets.DockerImageAsset(this, "Image", {
      directory: join(props.repoRoot, "agent"),
      platform: ecrAssets.Platform.LINUX_ARM64,
    });
    // LocalStack serves ECR on its own domain; the template default uses amazonaws.com.
    const imageUri =
      config.target === "aws"
        ? image.imageUri
        : `${Aws.ACCOUNT_ID}.dkr.ecr.${Aws.REGION}.${new URL(config.localstackEndpoint).host}/${image.repository.repositoryName}:${image.imageTag}`;

    const memoryStrategies: agentcore.CfnMemory.MemoryStrategyProperty[] = config.enableLongTermMemory
      ? [
          {
            userPreferenceMemoryStrategy: {
              name: "customer_preferences",
              namespaces: ["/customers/{actorId}/preferences"],
            },
          },
          { semanticMemoryStrategy: { name: "customer_facts", namespaces: ["/customers/{actorId}/facts"] } },
        ]
      : [];
    this.memory = new agentcore.CfnMemory(this, "Memory", {
      name: `${agentcoreName}_memory`,
      description: "Support ticket conversations",
      eventExpiryDuration: 30,
      memoryStrategies: memoryStrategies.length ? memoryStrategies : undefined,
    });

    const role = new iam.Role(this, "RuntimeRole", {
      assumedBy: new iam.ServicePrincipal("bedrock-agentcore.amazonaws.com", {
        conditions: { StringEquals: { "aws:SourceAccount": Aws.ACCOUNT_ID } },
      }),
    });
    const policy = new iam.Policy(this, "RuntimePolicy", {
      roles: [role],
      statements: [
        allow(["ecr:GetAuthorizationToken"], ["*"]),
        allow(["ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer"], [image.repository.repositoryArn]),
        allow(
          [
            "logs:CreateLogGroup",
            "logs:CreateLogStream",
            "logs:PutLogEvents",
            "logs:DescribeLogGroups",
            "logs:DescribeLogStreams",
          ],
          [`arn:${Aws.PARTITION}:logs:${arnScope}:log-group:/aws/bedrock-agentcore/runtimes/*`],
        ),
        allow(
          ["bedrock-agentcore:CreateEvent", "bedrock-agentcore:ListEvents", "bedrock-agentcore:RetrieveMemoryRecords"],
          [this.memory.attrMemoryArn],
        ),
        allow(
          [
            "bedrock-agentcore:GetWorkloadAccessToken",
            "bedrock-agentcore:GetWorkloadAccessTokenForJWT",
            "bedrock-agentcore:GetWorkloadAccessTokenForUserId",
          ],
          [
            `arn:${Aws.PARTITION}:bedrock-agentcore:${arnScope}:workload-identity-directory/default`,
            `arn:${Aws.PARTITION}:bedrock-agentcore:${arnScope}:workload-identity-directory/default/workload-identity/*`,
          ],
        ),
        allow(["secretsmanager:GetSecretValue"], [auth.openrouterSecret.secretArn, auth.gatewayClientSecret.secretArn]),
      ],
    });

    const environment: Record<string, string> = {
      MODEL_ID: config.modelId,
      OPENAI_BASE_URL: config.openaiBaseUrl,
      OPENROUTER_SECRET_ARN: auth.openrouterSecret.secretArn,
      GATEWAY_URL: props.gatewayUrl,
      COGNITO_TOKEN_URL: auth.tokenUrl,
      COGNITO_M2M_CLIENT_ID: auth.gatewayClient.userPoolClientId,
      COGNITO_M2M_SECRET_ARN: auth.gatewayClientSecret.secretArn,
      COGNITO_SCOPE: auth.toolsScope,
      MEMORY_ID: this.memory.attrMemoryId,
      MEMORY_LOAD_LAST_K: "30",
      MAX_TOOL_CALLS: "12",
      FEATURE_LTM: String(config.enableLongTermMemory),
    };

    const runtime = (id: string, runtimeName: string, description: string, env: Record<string, string>) => {
      const resource = new agentcore.CfnRuntime(this, id, {
        agentRuntimeName: runtimeName,
        description,
        roleArn: role.roleArn,
        environmentVariables: env,
        agentRuntimeArtifact: { containerConfiguration: { containerUri: imageUri } },
        networkConfiguration: { networkMode: "PUBLIC" },
        protocolConfiguration: "HTTP",
        lifecycleConfiguration: {
          idleRuntimeSessionTimeout: config.runtimeIdleTimeout,
          maxLifetime: config.runtimeMaxLifetime,
        },
      });
      resource.node.addDependency(policy);
      return resource;
    };

    let specialistUrl = "";
    if (config.enableSpecialistAgent) {
      // A second runtime from the same image. The triage agent reaches it through a plain
      // HTTP gateway (runtime targets cannot join an MCP gateway).
      const specialist = runtime("Specialist", `${agentcoreName}_returns_specialist`, "StackLift returns specialist", {
        ...environment,
        AGENT_ROLE: "returns_specialist",
      });
      const gatewayRole = new iam.Role(this, "SpecialistGatewayRole", {
        assumedBy: new iam.ServicePrincipal("bedrock-agentcore.amazonaws.com", {
          conditions: { StringEquals: { "aws:SourceAccount": Aws.ACCOUNT_ID } },
        }),
      });
      const gatewayPolicy = new iam.Policy(this, "SpecialistGatewayPolicy", {
        roles: [gatewayRole],
        statements: [
          allow(
            ["bedrock-agentcore:InvokeAgentRuntime"],
            [specialist.attrAgentRuntimeArn, `${specialist.attrAgentRuntimeArn}/runtime-endpoint/*`],
          ),
        ],
      });
      const gateway = new agentcore.CfnGateway(this, "SpecialistGateway", {
        name: `${name}-specialists`,
        roleArn: gatewayRole.roleArn,
        authorizerType: "CUSTOM_JWT",
        authorizerConfiguration: {
          customJwtAuthorizer: {
            discoveryUrl: auth.discoveryUrl,
            allowedClients: [auth.gatewayClient.userPoolClientId],
          },
        },
      });
      gateway.node.addDependency(gatewayPolicy);
      new agentcore.CfnGatewayTarget(this, "SpecialistTarget", {
        name: SPECIALIST_TARGET,
        gatewayIdentifier: gateway.attrGatewayIdentifier,
        // AWS copies the runtime description onto the target.
        description: "StackLift returns specialist",
        credentialProviderConfigurations: [{ credentialProviderType: "GATEWAY_IAM_ROLE" }],
        targetConfiguration: { http: { agentcoreRuntime: { arn: specialist.attrAgentRuntimeArn } } },
      });
      // Runtime targets answer on <gateway URL>/<target>/invocations. Use the URL the gateway
      // reports, without the /mcp suffix of an MCP gateway, so the domain is right everywhere.
      specialistUrl = `${Fn.select(0, Fn.split("/mcp", gateway.attrGatewayUrl))}/${SPECIALIST_TARGET}/invocations`;
    }

    this.runtime = runtime("Runtime", `${agentcoreName}_agent`, "StackLift support agent", {
      ...environment,
      AGENT_ROLE: "triage",
      SPECIALIST_URL: specialistUrl,
    });
  }
}
