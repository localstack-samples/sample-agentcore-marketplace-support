import os
from dataclasses import dataclass
from functools import cache

import boto3


@dataclass(frozen=True)
class Settings:
    model_id: str
    openai_base_url: str
    openrouter_secret_arn: str
    gateway_url: str
    token_url: str
    gateway_client_id: str
    gateway_client_secret_arn: str
    tools_scope: str
    memory_id: str
    memory_load_last_k: int
    max_tool_calls: int
    long_term_memory: bool
    agent_role: str
    specialist_url: str

    @classmethod
    def from_env(cls) -> "Settings":
        env = os.environ
        return cls(
            model_id=env["MODEL_ID"],
            openai_base_url=env.get("OPENAI_BASE_URL", "https://openrouter.ai/api/v1"),
            openrouter_secret_arn=env["OPENROUTER_SECRET_ARN"],
            gateway_url=env["GATEWAY_URL"],
            token_url=env["COGNITO_TOKEN_URL"],
            gateway_client_id=env["COGNITO_M2M_CLIENT_ID"],
            gateway_client_secret_arn=env["COGNITO_M2M_SECRET_ARN"],
            tools_scope=env["COGNITO_SCOPE"],
            memory_id=env["MEMORY_ID"],
            memory_load_last_k=int(env.get("MEMORY_LOAD_LAST_K", "30")),
            max_tool_calls=int(env.get("MAX_TOOL_CALLS", "12")),
            long_term_memory=env.get("FEATURE_LTM", "false") == "true",
            agent_role=env.get("AGENT_ROLE", "triage"),
            specialist_url=env.get("SPECIALIST_URL", ""),
        )


@cache
def read_secret(arn: str) -> str:
    return boto3.client("secretsmanager").get_secret_value(SecretId=arn)["SecretString"]
