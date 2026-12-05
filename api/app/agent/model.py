"""The agent's chat model: any OpenAI-compatible endpoint (default OpenRouter) through langchain-openai.
No LLM_API_KEY = the agent is off (contracts/agent.md)."""
from .. import config

TIMEOUT_S = 60


def configured() -> bool:
    return bool(config.LLM_API_KEY and config.LLM_BASE_URL)


def model_name() -> str:
    return config.LLM_MODEL


def build_model():
    from langchain_openai import ChatOpenAI
    return ChatOpenAI(base_url=config.LLM_BASE_URL, api_key=config.LLM_API_KEY, model=config.LLM_MODEL,
                      temperature=0.2, timeout=TIMEOUT_S, max_retries=1,
                      default_headers={"HTTP-Referer": "https://postclick.app", "X-Title": "Postclick"})
