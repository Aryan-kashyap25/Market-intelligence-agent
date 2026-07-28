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
) -> ChatOpenAI:
    return ChatOpenAI(
        base_url="https://openrouter.ai/api/v1",
        api_key=api_key,
        model=OPENROUTER_MODELS[0],
        extra_body={"models": OPENROUTER_MODELS.copy()},
        use_responses_api=False,
        timeout=timeout,
        max_retries=max_retries,
        max_tokens=max_tokens,
        temperature=temperature,
    )
