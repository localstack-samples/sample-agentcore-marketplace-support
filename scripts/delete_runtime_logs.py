"""Deletes the log groups that AgentCore Runtime creates for the stack's agents.

The CDK stack does not own them, because the service creates them with the runtime.
"""

import argparse

import boto3

PREFIX = "/aws/bedrock-agentcore/runtimes/"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--agent-prefix", default="stacklift_support_")
    parser.add_argument("--region", required=True)
    args = parser.parse_args()
    logs = boto3.client("logs", region_name=args.region)
    pages = logs.get_paginator("describe_log_groups").paginate(
        logGroupNamePrefix=PREFIX + args.agent_prefix
    )
    for group in (g for page in pages for g in page["logGroups"]):
        logs.delete_log_group(logGroupName=group["logGroupName"])
        print(f"deleted {group['logGroupName']}")


if __name__ == "__main__":
    main()
