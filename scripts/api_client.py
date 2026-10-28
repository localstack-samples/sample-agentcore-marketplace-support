"""Signs in as a persona and calls the public HTTP API, the same way the web app does."""

from typing import Any

import boto3
import httpx

import stack


class Persona:
    def __init__(self, target: str, username: str):
        outputs, logins = stack.outputs(target), stack.load_personas(target)
        idp = boto3.client("cognito-idp", region_name=outputs["region"])
        result = idp.initiate_auth(
            AuthFlow="USER_PASSWORD_AUTH",
            ClientId=outputs["web_client_id"],
            AuthParameters={"USERNAME": username, "PASSWORD": logins["password"]},
        )
        self._http = httpx.Client(
            base_url=outputs["api_url"],
            headers={"Authorization": result["AuthenticationResult"]["IdToken"]},
            timeout=30,
        )

    def call(self, method: str, path: str, body: dict | None = None) -> Any:
        response = self._http.request(method, path, json=body)
        response.raise_for_status()
        return response.json()
