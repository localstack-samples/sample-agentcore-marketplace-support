import { RemovalPolicy } from "aws-cdk-lib";
import * as dynamodb from "aws-cdk-lib/aws-dynamodb";
import * as s3 from "aws-cdk-lib/aws-s3";
import * as ssm from "aws-cdk-lib/aws-ssm";
import { Construct } from "constructs";

type Key = [name: string, type: "S" | "N"];

interface TableSpec {
  partition: Key;
  sort?: Key;
  indexes?: Record<string, { partition: Key; sort?: Key }>;
}

const TABLES: Record<string, TableSpec> = {
  customers: { partition: ["customer_id", "S"] },
  sellers: { partition: ["seller_id", "S"] },
  orders: {
    partition: ["order_id", "S"],
    indexes: { by_customer: { partition: ["customer_id", "S"], sort: ["placed_at", "S"] } },
  },
  seller_cases: {
    partition: ["case_id", "S"],
    indexes: { by_order: { partition: ["order_id", "S"] } },
  },
  ticket_events: { partition: ["ticket_id", "S"], sort: ["seq", "N"] },
  approvals: {
    partition: ["approval_id", "S"],
    indexes: { by_status: { partition: ["status", "S"], sort: ["created_at", "S"] } },
  },
  metrics: { partition: ["day", "S"], sort: ["metric", "S"] },
  transactions: {
    partition: ["txn_id", "S"],
    indexes: {
      by_ticket: { partition: ["ticket_id", "S"] },
      by_order: { partition: ["order_id", "S"] },
    },
  },
  tickets: {
    partition: ["ticket_id", "S"],
    indexes: {
      by_customer: { partition: ["customer_id", "S"], sort: ["updated_at", "S"] },
      by_status: { partition: ["status", "S"], sort: ["updated_at", "S"] },
      by_order: { partition: ["order_id", "S"], sort: ["created_at", "S"] },
    },
  },
};

// Starting values. Rules are tuned live during demos, and CloudFormation only writes a
// parameter again when its value in this file changes.
const RULES: Record<string, string> = {
  auto_refund_limit_usd: "150",
  return_window_days_default: "30",
  non_returnable_categories: JSON.stringify(["gift_cards", "perishables", "digital"]),
  guarantee_auto_approve_limit_usd: "100",
  guarantee_seller_sla_hours: "48",
  guarantee_claim_window_days: "90",
  repeat_contact_threshold: "3",
  repeat_contact_window_days: "14",
  reopen_window_days: "7",
  auto_close_after_hours: "24",
};

function attribute([name, type]: Key): dynamodb.Attribute {
  return { name, type: type === "N" ? dynamodb.AttributeType.NUMBER : dynamodb.AttributeType.STRING };
}

/** DynamoDB tables, the content bucket (policy documents, return labels) and the business rules. */
export class Data extends Construct {
  readonly tablePrefix: string;
  readonly rulesPath: string;
  readonly tables: dynamodb.Table[] = [];
  readonly contentBucket: s3.Bucket;

  constructor(scope: Construct, id: string, props: { name: string }) {
    super(scope, id);
    this.tablePrefix = `${props.name}-`;
    this.rulesPath = `/${props.name.replace(/-/g, "/")}`;

    for (const [name, spec] of Object.entries(TABLES)) {
      const table = new dynamodb.Table(this, name, {
        tableName: `${this.tablePrefix}${name}`,
        billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
        partitionKey: attribute(spec.partition),
        sortKey: spec.sort && attribute(spec.sort),
        removalPolicy: RemovalPolicy.DESTROY,
      });
      for (const [indexName, index] of Object.entries(spec.indexes ?? {})) {
        table.addGlobalSecondaryIndex({
          indexName,
          partitionKey: attribute(index.partition),
          sortKey: index.sort && attribute(index.sort),
          projectionType: dynamodb.ProjectionType.ALL,
        });
      }
      this.tables.push(table);
    }

    // `make deploy` uploads data/policies into this bucket after the stack is up.
    this.contentBucket = new s3.Bucket(this, "Content", {
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      removalPolicy: RemovalPolicy.DESTROY,
    });

    for (const [name, value] of Object.entries(RULES)) {
      new ssm.StringParameter(this, `Rule-${name}`, {
        parameterName: `${this.rulesPath}/${name}`,
        stringValue: value,
      });
    }
  }

  /** Table and index ARNs, for IAM statements. */
  get tableAccess(): string[] {
    return this.tables.flatMap((table) => [table.tableArn, `${table.tableArn}/index/*`]);
  }
}
