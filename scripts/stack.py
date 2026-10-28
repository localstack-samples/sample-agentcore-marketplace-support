"""Reads the outputs of the deployed stack and opens clients for it."""

import json
import os
import subprocess
from functools import cache
from pathlib import Path

import boto3

from stacklift.store import Store, open_store

REPO_ROOT = Path(__file__).resolve().parents[1]


@cache
def outputs(target: str) -> dict:
    terraform = ["terraform"] if target == "aws" else ["lstk", "--non-interactive", "terraform"]
    result = subprocess.run(
        [*terraform, f"-chdir={REPO_ROOT / 'infra'}", "output", "-json"],
        env={**os.environ, "TF_WORKSPACE": target},
        capture_output=True,
        text=True,
        check=True,
    )
    return {name: value["value"] for name, value in json.loads(result.stdout).items()}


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
