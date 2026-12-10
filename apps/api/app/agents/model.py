"""Model routing through LiteLLM (v1.0).

LiteLLM routes model calls and records token use. With no API key
configured, or when the configured model is "stub", the router uses
the deterministic stub provider instead of calling any model. The
stub provider returns template text assembled from the supplied
inputs and labels itself as the stub provider; it never invents
facts, and it is never used for profit figures. A run that would
exceed its token budget stops and records that it stopped for
budget; it does not silently continue.

A live model call is only made when an API key is configured. No
key exists in this repository, so live calls are unverified and
blocked until Aqib supplies one.
"""

import json

from ..config import settings
from ..logging_config import get_logger

logger = get_logger(__name__)


class ModelNotConfiguredError(Exception):
    """No model provider is configured for a live call."""


class TokenBudgetExceededError(Exception):
    """The run would exceed its token budget."""


def estimate_tokens(text: str) -> int:
    """Rough token estimate for budget checks: one token per four characters."""
    return max(1, len(text) // 4)


class StubProvider:
    """Deterministic stand-in for a language model, used in tests.

    The stub returns structured JSON for the requested task, built
    only from the inputs given in the prompt payload. Its provider
    name is always "stub", so a stub result can never be mistaken
    for a live model result.
    """

    name = "stub"

    def complete(self, *, task: str, payload: dict) -> tuple[str, int]:
        if task == "listing_title":
            title = payload.get("product_name", "")
            brand = payload.get("brand") or ""
            parts = [part for part in (brand, title) if part]
            text = " ".join(parts)
            if payload.get("category"):
                text = f"{text} - {payload['category']}"
            return json.dumps({"title": text[:140]}), estimate_tokens(text)
        if task == "listing_description":
            name = payload.get("product_name", "")
            description = payload.get("description") or ""
            brand = payload.get("brand") or ""
            lines = [name]
            if brand:
                lines.append(f"Brand: {brand}.")
            if description:
                lines.append(description)
            if payload.get("keywords"):
                lines.append("Keywords: " + ", ".join(payload["keywords"]) + ".")
            text = "\n".join(lines)
            return json.dumps({"description": text}), estimate_tokens(text)
        if task == "support_reply":
            classification = payload.get("classification", "question")
            order_number = payload.get("order_number") or ""
            greeting = "Hello"
            if classification == "shipping":
                body = (
                    f"{greeting}, thanks for asking about shipping. "
                    + (
                        f"Your order {order_number} is being checked against our stored records. "
                        if order_number
                        else ""
                    )
                    + "We will update you once the tracking status is confirmed from the marketplace."
                )
            elif classification in ("return", "refund"):
                body = (
                    f"{greeting}, thanks for letting us know. "
                    "Your return or refund request has been noted and is waiting for a seller review "
                    "before any refund is issued."
                )
            elif classification in ("complaint", "dispute"):
                body = (
                    f"{greeting}, we are sorry about the problem. "
                    "Your case has been escalated to the seller for review."
                )
            else:
                body = f"{greeting}, thanks for your message. We have noted your question and will reply shortly."
            return json.dumps({"reply": body}), estimate_tokens(body)
        return json.dumps({"text": "Stub provider: no task matched."}), 1


class ModelRouter:
    """Route a model call through LiteLLM, or the stub provider."""

    def __init__(self, *, model: str | None = None, api_key: str | None = None, base_url: str | None = None):
        self.model = model or settings.llm_model
        self.api_key = api_key if api_key is not None else settings.llm_api_key
        self.base_url = base_url or settings.llm_base_url
        self.total_tokens_used = 0

    @property
    def provider(self) -> str:
        if not self.api_key or self.model in ("", "stub"):
            return "stub"
        return "litellm"

    def complete(self, *, task: str, payload: dict, token_budget: int = 10000) -> tuple[str, int, str]:
        """Complete a task and return (text, tokens_used, provider).

        Raises TokenBudgetExceededError when the estimated cost is
        above the budget, and ModelNotConfiguredError when a live
        call is requested without a key.
        """
        if self.provider == "stub":
            text, tokens = StubProvider().complete(task=task, payload=payload)
            if tokens > token_budget:
                raise TokenBudgetExceededError(f"Stub completion needs {tokens} tokens, budget is {token_budget}.")
            self.total_tokens_used += tokens
            return text, tokens, "stub"
        if not self.api_key:
            raise ModelNotConfiguredError("No LLM API key is configured.")
        import litellm

        messages = [
            {"role": "system", "content": "Return only valid JSON for the requested task."},
            {"role": "user", "content": json.dumps({"task": task, "payload": payload})},
        ]
        kwargs: dict = {"model": self.model, "messages": messages, "api_key": self.api_key, "timeout": 60}
        if self.base_url:
            kwargs["api_base"] = self.base_url
        response = litellm.completion(**kwargs)
        text = response.choices[0].message.content or ""
        usage = getattr(response, "usage", None)
        tokens = int(getattr(usage, "total_tokens", 0) or estimate_tokens(text))
        if tokens > token_budget:
            raise TokenBudgetExceededError(f"Model completion needs {tokens} tokens, budget is {token_budget}.")
        self.total_tokens_used += tokens
        logger.info("model completion", extra={"model": self.model, "tokens": tokens})
        return text, tokens, "litellm"
