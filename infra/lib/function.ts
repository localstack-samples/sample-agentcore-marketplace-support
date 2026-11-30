import { Duration, RemovalPolicy } from "aws-cdk-lib";
import * as iam from "aws-cdk-lib/aws-iam";
import * as lambda from "aws-cdk-lib/aws-lambda";
import * as logs from "aws-cdk-lib/aws-logs";
import { Construct } from "constructs";

export interface PythonFunctionProps {
  name: string;
  sourceDir: string;
  layer: lambda.ILayerVersion;
  /** IAM statements for the function, on top of writing its own logs. */
  statements: iam.PolicyStatement[];
  environment?: Record<string, string>;
  timeout?: number;
  memorySize?: number;
  logRetentionDays: number;
}

/** A Python Lambda handler with the shared layer and its own log group. */
export class PythonFunction extends Construct {
  readonly function: lambda.Function;

  constructor(scope: Construct, id: string, props: PythonFunctionProps) {
    super(scope, id);

    const logGroup = new logs.LogGroup(this, "Logs", {
      logGroupName: `/aws/lambda/${props.name}`,
      retention: props.logRetentionDays as logs.RetentionDays,
      removalPolicy: RemovalPolicy.DESTROY,
    });

    this.function = new lambda.Function(this, "Function", {
      functionName: props.name,
      runtime: lambda.Runtime.PYTHON_3_13,
      architecture: lambda.Architecture.ARM_64,
      handler: "handler.handler",
      code: lambda.Code.fromAsset(props.sourceDir, { exclude: ["__pycache__"] }),
      layers: [props.layer],
      timeout: Duration.seconds(props.timeout ?? 30),
      memorySize: props.memorySize ?? 256,
      environment: props.environment,
      logGroup,
    });

    for (const statement of props.statements) {
      this.function.addToRolePolicy(statement);
    }
  }
}

export function allow(actions: string[], resources: string[]): iam.PolicyStatement {
  return new iam.PolicyStatement({ actions, resources });
}
