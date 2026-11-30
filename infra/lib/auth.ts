import { Fn, RemovalPolicy, SecretValue, Stack } from "aws-cdk-lib";
import * as cognito from "aws-cdk-lib/aws-cognito";
import * as secretsmanager from "aws-cdk-lib/aws-secretsmanager";
import { Construct } from "constructs";
import type { Config } from "./config.js";

/** Cognito: customer and staff logins, and the machine client the agent uses for the Gateway. */
export class Auth extends Construct {
  readonly userPool: cognito.UserPool;
  readonly webClient: cognito.UserPoolClient;
  readonly gatewayClient: cognito.UserPoolClient;
  readonly toolsScope: string;
  readonly issuer: string;
  readonly discoveryUrl: string;
  readonly tokenUrl: string;
  readonly openrouterSecret: secretsmanager.Secret;
  readonly gatewayClientSecret: secretsmanager.Secret;

  constructor(scope: Construct, id: string, props: { name: string; config: Config }) {
    super(scope, id);
    const { name, config } = props;
    const region = Stack.of(this).region;

    this.userPool = new cognito.UserPool(this, "Users", {
      userPoolName: name,
      selfSignUpEnabled: false,
      deletionProtection: false,
      accountRecovery: cognito.AccountRecovery.EMAIL_ONLY,
      passwordPolicy: {
        minLength: 12,
        requireLowercase: true,
        requireUppercase: true,
        requireDigits: true,
        requireSymbols: false,
      },
      customAttributes: {
        customer_id: new cognito.StringAttribute({ minLen: 1, maxLen: 64, mutable: true }),
      },
      removalPolicy: RemovalPolicy.DESTROY,
    });

    for (const group of ["customers", "staff"]) {
      new cognito.CfnUserPoolGroup(this, `Group-${group}`, {
        groupName: group,
        userPoolId: this.userPool.userPoolId,
      });
    }

    this.webClient = this.userPool.addClient("Web", {
      userPoolClientName: `${name}-web`,
      generateSecret: false,
      authFlows: { userPassword: true, userSrp: true },
      disableOAuth: true,
      // The API scopes every customer request by custom:customer_id, so users must not be
      // able to change it with their own token. `make seed` sets it with admin calls.
      writeAttributes: new cognito.ClientAttributes().withStandardAttributes({ fullname: true }),
    });

    const invoke = new cognito.ResourceServerScope({
      scopeName: "invoke",
      scopeDescription: "Call the support tools through AgentCore Gateway",
    });
    const tools = this.userPool.addResourceServer("Tools", {
      identifier: "support-tools",
      userPoolResourceServerName: "Support tools",
      scopes: [invoke],
    });
    this.toolsScope = "support-tools/invoke";

    this.gatewayClient = this.userPool.addClient("Gateway", {
      userPoolClientName: `${name}-gateway`,
      generateSecret: true,
      oAuth: {
        flows: { clientCredentials: true },
        scopes: [cognito.OAuthScope.resourceServer(tools, invoke)],
      },
      supportedIdentityProviders: [cognito.UserPoolClientIdentityProvider.COGNITO],
    });

    // A domain prefix must be unique per Region; the stack ID gives a stable suffix.
    const suffix = Fn.select(0, Fn.split("-", Fn.select(2, Fn.split("/", Stack.of(this).stackId))));
    const domain = this.userPool.addDomain("Domain", {
      cognitoDomain: { domainPrefix: `${name}-${suffix}` },
    });

    this.issuer = `https://cognito-idp.${region}.amazonaws.com/${this.userPool.userPoolId}`;
    this.discoveryUrl = `${this.issuer}/.well-known/openid-configuration`;
    // LocalStack serves the OAuth endpoints by path, not on the user pool domain.
    this.tokenUrl =
      config.target === "aws"
        ? `https://${domain.domainName}.auth.${region}.amazoncognito.com/oauth2/token`
        : `${config.localstackEndpoint.replace(/\/$/, "")}/_aws/cognito-idp/oauth2/token`;

    // The OpenRouter key is written by `make seed` from OPENROUTER_API_KEY, so it never
    // reaches the template. Until then the secret holds a random placeholder.
    this.openrouterSecret = new secretsmanager.Secret(this, "OpenRouterKey", {
      secretName: `${name}/openrouter-api-key`,
      removalPolicy: RemovalPolicy.DESTROY,
    });

    const clientSecret = (this.gatewayClient.node.defaultChild as cognito.CfnUserPoolClient).attrClientSecret;
    this.gatewayClientSecret = new secretsmanager.Secret(this, "GatewayClientSecret", {
      secretName: `${name}/gateway-client-secret`,
      secretStringValue: SecretValue.resourceAttribute(clientSecret),
      removalPolicy: RemovalPolicy.DESTROY,
    });
  }
}
