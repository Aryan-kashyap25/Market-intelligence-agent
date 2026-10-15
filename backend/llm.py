import os

from langchain_openai import ChatOpenAI


OPENROUTER_MODELS = [
    "nvidia/nemotron-3.5-lightning:free",
    "google/gemma-4-31b-it:free",
]


def create_openrouter_chat(
    api_key: str,
    *,
    temperature: float | None = None,
    max_tokens: int | None = None,
    max_retries: int = 3,
    timeout: float = 45,
    reasoning: bool = False,
) -> ChatOpenAI:
    models = OPENROUTER_MODELS.copy()
    if reasoning:
        stronger = os.getenv("OPENROUTER_REASONING_MODEL") or "nvidia/nemotron-3-super-120b-a12b:free"
        models = list(dict.fromkeys([stronger, *models]))
    return ChatOpenAI(
        base_url="https://openrouter.ai/api/v1",
        api_key=api_key,
        model=models[0],
        extra_body={"models": models},
        use_responses_api=False,
        timeout=timeout,
        max_retries=max_retries,
        max_tokens=max_tokens,
        temperature=temperature,
    )
