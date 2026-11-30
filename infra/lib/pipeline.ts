import { Aws, Duration } from "aws-cdk-lib";
import * as iam from "aws-cdk-lib/aws-iam";
import type * as lambda from "aws-cdk-lib/aws-lambda";
import * as lambdaEvents from "aws-cdk-lib/aws-lambda-event-sources";
import * as scheduler from "aws-cdk-lib/aws-scheduler";
import type * as sns from "aws-cdk-lib/aws-sns";
import * as sqs from "aws-cdk-lib/aws-sqs";
import { Construct } from "constructs";
import { join } from "node:path";
import type { Data } from "./data.js";
import { allow, PythonFunction } from "./function.js";

export interface PipelineProps {
  name: string;
  repoRoot: string;
  layer: lambda.ILayerVersion;
  logRetentionDays: number;
  data: Data;
  runtimeArn: string;
  topic: sns.ITopic;
  maxConcurrency: number;
  enableStopSession: boolean;
}

const MAX_RECEIVES = 3;
const INVOKER_TIMEOUT = 180;

/** The work queue, the invoker that runs agent turns, and the scheduled ticket closer. */
export class Pipeline extends Construct {
  readonly workQueue: sqs.Queue;

  constructor(scope: Construct, id: string, props: PipelineProps) {
    super(scope, id);
    const { name, data } = props;
    const runtimeArns = [props.runtimeArn, `${props.runtimeArn}/runtime-endpoint/*`];
    const rulesArn = `arn:${Aws.PARTITION}:ssm:${Aws.REGION}:${Aws.ACCOUNT_ID}:parameter${data.rulesPath}`;
    const tableActions = [
      "dynamodb:GetItem",
      "dynamodb:PutItem",
      "dynamodb:UpdateItem",
      "dynamodb:Query",
      "dynamodb:BatchWriteItem",
    ];

    const deadLetters = new sqs.Queue(this, "DeadLetters", {
      queueName: `${name}-ticket-work-dlq.fifo`,
      fifo: true,
      retentionPeriod: Duration.days(14),
    });
    this.workQueue = new sqs.Queue(this, "Work", {
      queueName: `${name}-ticket-work.fifo`,
      fifo: true,
      visibilityTimeout: Duration.seconds(INVOKER_TIMEOUT * 6),
      deadLetterQueue: { queue: deadLetters, maxReceiveCount: MAX_RECEIVES },
    });

    const invoker = new PythonFunction(this, "Invoker", {
      name: `${name}-invoker`,
      sourceDir: join(props.repoRoot, "lambdas", "invoker"),
      layer: props.layer,
      timeout: INVOKER_TIMEOUT,
      memorySize: 512,
      logRetentionDays: props.logRetentionDays,
      statements: [
        allow(tableActions, data.tableAccess),
        allow(
          ["bedrock-agentcore:InvokeAgentRuntime", ...(props.enableStopSession ? ["bedrock-agentcore:StopRuntimeSession"] : [])],
          runtimeArns,
        ),
        allow(["sns:Publish"], [props.topic.topicArn]),
        allow(
          ["sqs:ReceiveMessage", "sqs:DeleteMessage", "sqs:GetQueueAttributes", "sqs:ChangeMessageVisibility"],
          [this.workQueue.queueArn],
        ),
      ],
      environment: {
        TABLE_PREFIX: data.tablePrefix,
        AGENT_RUNTIME_ARN: props.runtimeArn,
        NOTIFICATIONS_TOPIC_ARN: props.topic.topicArn,
        WORK_QUEUE_URL: this.workQueue.queueUrl,
        MAX_RECEIVES: String(MAX_RECEIVES),
        FEATURE_STOP_SESSION: String(props.enableStopSession),
      },
    }).function;
    invoker.addEventSource(
      new lambdaEvents.SqsEventSource(this.workQueue, { batchSize: 1, maxConcurrency: props.maxConcurrency }),
    );

    const closer = new PythonFunction(this, "Closer", {
      name: `${name}-ticket-closer`,
      sourceDir: join(props.repoRoot, "lambdas", "ticket_closer"),
      layer: props.layer,
      timeout: 120,
      logRetentionDays: props.logRetentionDays,
      statements: [
        allow(tableActions, data.tableAccess),
        allow(["ssm:GetParametersByPath"], [rulesArn, `${rulesArn}/*`]),
        allow(["bedrock-agentcore:StopRuntimeSession"], runtimeArns),
      ],
      environment: {
        TABLE_PREFIX: data.tablePrefix,
        RULES_PATH: data.rulesPath,
        AGENT_RUNTIME_ARN: props.runtimeArn,
        FEATURE_STOP_SESSION: String(props.enableStopSession),
      },
    }).function;

    const schedulerRole = new iam.Role(this, "SchedulerRole", {
      assumedBy: new iam.ServicePrincipal("scheduler.amazonaws.com"),
      inlinePolicies: {
        invoke: new iam.PolicyDocument({ statements: [allow(["lambda:InvokeFunction"], [closer.functionArn])] }),
      },
    });
    new scheduler.CfnSchedule(this, "CloserSchedule", {
      name: `${name}-ticket-closer`,
      scheduleExpression: "rate(15 minutes)",
      flexibleTimeWindow: { mode: "OFF" },
      target: { arn: closer.functionArn, roleArn: schedulerRole.roleArn },
    });
  }
}
