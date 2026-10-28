"""Uploads the built web app (frontend/dist) to the site bucket and refreshes CloudFront.

config.json belongs to Terraform, so this script never overwrites or deletes it.
"""

import argparse
import json
import mimetypes
import time

import stack

DIST = stack.REPO_ROOT / "frontend" / "dist"
OWNED_BY_TERRAFORM = {"config.json"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=["aws", "localstack"], default="localstack")
    target = parser.parse_args().target
    outputs = stack.outputs(target)
    s3 = stack.client(target, "s3")
    uploaded = upload(s3, outputs["site_bucket"], target)
    remove_stale(s3, outputs["site_bucket"], uploaded)
    refresh_cdn(stack.client(target, "cloudfront"), outputs["distribution_id"])
    print(f"Web app: {outputs['site_url']}")


def upload(s3, bucket: str, target: str) -> set[str]:
    keys = set()
    for path in sorted(p for p in DIST.rglob("*") if p.is_file()):
        key = path.relative_to(DIST).as_posix()
        if key in OWNED_BY_TERRAFORM:
            continue
        s3.put_object(Bucket=bucket, Key=key, Body=path.read_bytes(), **headers(key))
        keys.add(key)
    if demo_mode(s3, bucket):
        logins = json.dumps(stack.load_personas(target)).encode()
        s3.put_object(Bucket=bucket, Key="personas.json", Body=logins, **headers("personas.json"))
        keys.add("personas.json")
    return keys


def headers(key: str) -> dict:
    content_type = mimetypes.guess_type(key)[0] or "application/octet-stream"
    hashed = key.startswith("assets/")
    cache = "public, max-age=31536000, immutable" if hashed else "no-cache"
    return {"ContentType": content_type, "CacheControl": cache}


def demo_mode(s3, bucket: str) -> bool:
    config = json.loads(s3.get_object(Bucket=bucket, Key="config.json")["Body"].read())
    return bool(config.get("demoMode"))


def remove_stale(s3, bucket: str, keep: set[str]) -> None:
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket):
        for entry in page.get("Contents", []):
            if entry["Key"] not in keep | OWNED_BY_TERRAFORM:
                s3.delete_object(Bucket=bucket, Key=entry["Key"])


def refresh_cdn(cloudfront, distribution_id: str) -> None:
    cloudfront.create_invalidation(
        DistributionId=distribution_id,
        InvalidationBatch={
            "Paths": {"Quantity": 1, "Items": ["/*"]},
            "CallerReference": str(time.time()),
        },
    )


if __name__ == "__main__":
    main()
