"""AWS clients, created once per process. boto3 reads AWS_ENDPOINT_URL for LocalStack."""

import os
from functools import cache

import boto3

from stacklift.store import Store, open_store


@cache
def client(service: str):
    return boto3.client(service)


@cache
def store() -> Store:
    return open_store(boto3.resource("dynamodb"), os.environ["TABLE_PREFIX"])


def setting(name: str) -> str:
    return os.environ[name]
