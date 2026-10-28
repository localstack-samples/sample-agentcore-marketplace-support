"""The LLM behind the agent. Any OpenAI-compatible API works; OpenRouter is the default."""

from strands.models.openai import OpenAIModel

from support_agent.config import Settings, read_secret

MAX_RETRIES = 4
REQUEST_TIMEOUT_SECONDS = 60


def build_model(settings: Settings) -> OpenAIModel:
    # The OpenAI client retries 429 and 5xx responses with backoff and honours Retry-After.
    client_args = {
        "base_url": settings.openai_base_url,
        "api_key": read_secret(settings.openrouter_secret_arn),
        "max_retries": MAX_RETRIES,
        "timeout": REQUEST_TIMEOUT_SECONDS,
        "default_headers": {"X-Title": "StackLift support sample"},
    }
    return OpenAIModel(
        client_args=client_args,
        model_id=settings.model_id,
        params={
            "temperature": 0.2,
            # Reasoning tokens count toward max_tokens on Gemini, so leave room for both.
            "max_tokens": 4096,
            "extra_body": {"reasoning": {"effort": "low"}},
        },
    )
