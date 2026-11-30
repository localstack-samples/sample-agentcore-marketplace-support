import { App, Aspects, CfnResource, type IAspect, RemovalPolicy, Tags } from "aws-cdk-lib";
import type { IConstruct } from "constructs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { loadConfig } from "../lib/config.js";
import { SupportStack } from "../lib/stack.js";

const appRoot = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const repoRoot = resolve(appRoot, "..");
const config = loadConfig();

/** `make destroy` removes everything: no resource is kept after the stack is deleted. */
class DestroyOnDelete implements IAspect {
  visit(node: IConstruct): void {
    if (node instanceof CfnResource) node.applyRemovalPolicy(RemovalPolicy.DESTROY);
  }
}

const app = new App();
const stack = new SupportStack(app, "SupportStack", {
  stackName: config.project,
  description: "StackLift support agent on Amazon Bedrock AgentCore",
  env: { account: process.env.CDK_DEFAULT_ACCOUNT, region: config.region },
  config,
  appRoot,
  repoRoot,
});
Tags.of(stack).add("Project", config.project);
Aspects.of(stack).add(new DestroyOnDelete());
