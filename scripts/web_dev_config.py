"""Writes frontend/public/config.json from the stack outputs, for `npm run dev`."""

import argparse
import json
import os

import stack


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=["aws", "localstack"], default="localstack")
    target = parser.parse_args().target
    outputs = stack.outputs(target)
    endpoint = (
        f"https://cognito-idp.{outputs['region']}.amazonaws.com/"
        if target == "aws"
        else os.environ["AWS_ENDPOINT_URL"].rstrip("/") + "/"
    )
    config = {
        "apiUrl": outputs["api_url"],
        "region": outputs["region"],
        "userPoolId": outputs["user_pool_id"],
        "webClientId": outputs["web_client_id"],
        "cognitoEndpoint": endpoint,
        "demoMode": True,
    }
    public = stack.REPO_ROOT / "frontend" / "public"
    (public / "config.json").write_text(json.dumps(config, indent=2))
    (public / "personas.json").write_text(json.dumps(stack.load_personas(target)))
    print("Wrote frontend/public/config.json and personas.json (both git-ignored).")


if __name__ == "__main__":
    main()
