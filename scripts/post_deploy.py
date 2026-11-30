"""Puts the files the stack serves into its buckets, right after `cdk deploy`.

CloudFormation has no resource for an S3 object, and a CDK BucketDeployment runs a
Lambda function on every deploy. Uploading here with boto3 takes a second:

- data/policies/*.md into the content bucket, for the knowledge tool;
- config.json into the site bucket, for the web app.

With --empty-buckets it removes every object instead, so `make destroy` can delete them.
"""

import argparse
import json

import stack

POLICIES = stack.REPO_ROOT / "data" / "policies"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=["aws", "localstack"], default="localstack")
    parser.add_argument("--empty-buckets", action="store_true")
    args = parser.parse_args()
    try:
        outputs = stack.outputs(args.target)
    except Exception as error:  # noqa: BLE001 - nothing to do when the stack is gone
        if args.empty_buckets:
            print(f"No stack to empty: {error}")
            return
        raise
    s3 = stack.client(args.target, "s3")
    if args.empty_buckets:
        for bucket in (outputs["content_bucket"], outputs["site_bucket"]):
            empty(s3, bucket)
        return
    for path in sorted(POLICIES.glob("*.md")):
        s3.put_object(
            Bucket=outputs["content_bucket"],
            Key=f"policies/{path.name}",
            Body=path.read_bytes(),
            ContentType="text/markdown",
        )
    s3.put_object(
        Bucket=outputs["site_bucket"],
        Key="config.json",
        Body=json.dumps(outputs["web_config"]).encode(),
        ContentType="application/json",
        CacheControl="no-cache",
    )
    print(f"Uploaded the policies and config.json. API: {outputs['api_url']}")


def empty(s3, bucket: str) -> None:
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket):
        keys = [{"Key": entry["Key"]} for entry in page.get("Contents", [])]
        if keys:
            s3.delete_objects(Bucket=bucket, Delete={"Objects": keys, "Quiet": True})


if __name__ == "__main__":
    main()
