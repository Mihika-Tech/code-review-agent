from openai import OpenAI

from code_review_agent.config import Settings

def make_client(settings: Settings) -> OpenAI:
    """Create an LLM client using the provider set in .env."""
    return OpenAI(
        api_key=settings.llm_api_key.get_secret_value(),
        base_url=settings.llm_base_url,
        max_retries=5,
    )