"""Reads the outputs of the deployed stack and opens clients for it."""

import argparse
import json
import os
import re
from functools import cache
from pathlib import Path

import boto3

from stacklift.store import Store, open_store

REPO_ROOT = Path(__file__).resolve().parents[1]
STACK_NAME = os.environ.get("PROJECT", "stacklift-support")
JSON_OUTPUTS = {"features", "web_config"}


@cache
def outputs(target: str) -> dict:
    """CloudFormation outputs of the CDK stack, with the snake_case names the scripts use.

    `make` points the AWS SDK at LocalStack (AWS_ENDPOINT_URL) when TARGET=localstack.
    """
    region = os.environ.get("AWS_REGION", "us-east-1")
    cloudformation = boto3.client("cloudformation", region_name=region)
    stack = cloudformation.describe_stacks(StackName=STACK_NAME)["Stacks"][0]
    result = {}
    for output in stack.get("Outputs", []):
        name = re.sub(r"(?<!^)(?=[A-Z])", "_", output["OutputKey"]).lower()
        value = output["OutputValue"]
        result[name] = json.loads(value) if name in JSON_OUTPUTS else value
    return result


def client(target: str, service: str):
    return boto3.client(service, region_name=outputs(target)["region"])


def store(target: str) -> Store:
    stack = outputs(target)
    dynamodb = boto3.resource("dynamodb", region_name=stack["region"])
    return open_store(dynamodb, stack["table_prefix"])


def personas_file(target: str) -> Path:
    return REPO_ROOT / f".personas.{target}.json"


def load_personas(target: str) -> dict:
    return json.loads(personas_file(target).read_text())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Print the stack outputs as JSON.")
    parser.add_argument("--target", choices=["aws", "localstack"], default="localstack")
    print(json.dumps(outputs(parser.parse_args().target), indent=2))
