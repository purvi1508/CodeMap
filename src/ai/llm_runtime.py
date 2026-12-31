import os
import time
import threading
from collections import deque

import tiktoken


class RequestBudgetError(ValueError):
    """Raised when a request exceeds its configured budget."""


class TokenRateLimiter:

    def __init__(self, tokens_per_minute: int):
        self.limit = tokens_per_minute
        self.requests = deque()
        self.lock = threading.Lock()

    def reserve(self, tokens: int):

        if self.limit <= 0:
            return

        if tokens > self.limit:
            raise RequestBudgetError(
                f"Request requires approximately {tokens} "
                f"tokens, exceeding TPM limit {self.limit}."
            )

        while True:

            with self.lock:

                now = time.monotonic()

                # Remove reservations older than 60 seconds
                while (
                    self.requests
                    and now - self.requests[0][0] >= 60
                ):
                    self.requests.popleft()

                used = sum(
                    count for _, count in self.requests
                )

                # Reserve tokens if budget is available
                if used + tokens <= self.limit:
                    self.requests.append((now, tokens))
                    return

                wait_time = max(
                    0.1,
                    60 - (now - self.requests[0][0]),
                )

            # Release the lock while waiting
            print(
                f"  [RateLimiter] Waiting "
                f"{wait_time:.1f}s for token budget..."
            )

            time.sleep(wait_time)


# Shared rate limiters for all LLM components
_limiters = {}
_registry_lock = threading.Lock()


def get_rate_limiter():

    provider = os.getenv(
        "LLM_PROVIDER", "openai"
    ).strip().lower()

    model = os.getenv("LLM_MODEL", "default")

    limit = int(os.getenv(
        "LLM_TPM_LIMIT",
        "8000" if provider == "groq" else "0",
    ))

    key = (provider, model, limit)

    with _registry_lock:

        if key not in _limiters:
            _limiters[key] = TokenRateLimiter(limit)

        return _limiters[key]


def invoke_llm(llm, messages, **kwargs):
    """Run an LLM request with token-budget protection."""

    provider = os.getenv(
        "LLM_PROVIDER", "openai"
    ).strip().lower()

    tokenizer = tiktoken.get_encoding("o200k_base")

    text = "\n".join(
        str(getattr(message, "content", message))
        for message in messages
    )

    input_tokens = (
        len(tokenizer.encode(
            text,
            disallowed_special=(),
        )) + 512
    )

    max_input = int(os.getenv(
        "LLM_MAX_INPUT_TOKENS",
        "4500" if provider == "groq" else "0",
    ))

    if max_input > 0 and input_tokens > max_input:
        raise RequestBudgetError(
            f"Estimated input: {input_tokens} tokens. "
            f"Input budget: {max_input} tokens."
        )

    max_output = int(kwargs.get(
        "max_tokens",
        os.getenv(
            "LLM_MAX_OUTPUT_TOKENS",
            "2500" if provider == "groq" else "0",
        ),
    ))

    if max_output > 0:
        kwargs["max_tokens"] = max_output

    limiter = get_rate_limiter()

    if limiter.limit > 0 and max_output <= 0:
        raise RequestBudgetError(
            "Set LLM_MAX_OUTPUT_TOKENS "
            "when TPM limiting is enabled."
        )
    from .groq_failover import GroqPool

    def reserve():
        limiter.reserve(input_tokens + max_output)

    def send(client):
        with _usage_lock:
            _usage["attempted_calls"] += 1
        try:
            response = client.invoke(messages, **kwargs)
        except Exception:
            with _usage_lock:
                _usage["failed_calls"] += 1
            raise
        record_success(response)
        return response

    if isinstance(llm, GroqPool):
        return llm.dispatch(send, reserve)
    reserve()
    return send(llm)


def is_non_retryable_error(error: Exception) -> bool:

    if isinstance(error, RequestBudgetError):
        return True

    status_code = getattr(error, "status_code", None)

    return status_code in {
        400, 401, 403, 404, 413, 422
    }


def retry_after_seconds(error: Exception) -> float:

    if getattr(error, "status_code", None) != 429:
        return 0.0

    from .groq_failover import PoolCoolingDown
    if isinstance(error, PoolCoolingDown):
        return error.retry_seconds
    response = getattr(error, "response", None)
    headers = getattr(response, "headers", {})

    try:
        return max(
            1.0,
            float(headers.get("retry-after", 60))
        )
    except (ValueError, TypeError):
        return 60.0
    
def estimate_prompt_tokens(system: str, user: str) -> int:

    tokenizer = tiktoken.get_encoding("o200k_base")

    return len(
        tokenizer.encode(
            system + "\n" + user,
            disallowed_special=(),
        )
    ) + 512


def get_input_budget() -> int:

    provider = os.getenv(
        "LLM_PROVIDER", "openai"
    ).strip().lower()

    return int(os.getenv(
        "LLM_MAX_INPUT_TOKENS",
        "4500" if provider == "groq" else "0",
    ))


def fit_prompt_sections(
    system: str,
    intro: str,
    sections: dict[str, list[str]],
) -> str:

    budget = get_input_budget()

    selected = {
        name: []
        for name in sections
    }

    def build_prompt():

        parts = [intro]

        for name, records in selected.items():

            parts.append(
                f"\n## {name} "
                f"({len(records)}/{len(sections[name])} included)"
            )

            parts.extend(records)

        return "\n".join(parts)

    if budget == 0:

        selected = {
            name: list(records)
            for name, records in sections.items()
        }

        return build_prompt()

    if estimate_prompt_tokens(
        system, build_prompt()
    ) > budget:
        raise RequestBudgetError(
            "Prompt metadata alone exceeds token budget."
        )

    max_records = max(
        (len(records) for records in sections.values()),
        default=0,
    )

    # Select evidence across all sections
    for index in range(max_records):

        for name, records in sections.items():

            if index >= len(records):
                continue

            selected[name].append(records[index])

            if estimate_prompt_tokens(
                system, build_prompt()
            ) > budget:

                selected[name].pop()

    return build_prompt()

_usage_lock = threading.Lock()

_usage = {
    "attempted_calls": 0,
    "successful_calls": 0,
    "failed_calls": 0,
    "input_tokens": 0,
    "output_tokens": 0,
    "total_tokens": 0,
    "responses_without_usage": 0,
}


def reset_usage_stats():

    with _usage_lock:
        for key in _usage:
            _usage[key] = 0


def get_usage_stats() -> dict:

    with _usage_lock:
        return dict(_usage)


def record_success(response):

    metadata = getattr(
        response, "usage_metadata", None
    ) or {}

    with _usage_lock:

        _usage["successful_calls"] += 1

        if (
            "input_tokens" not in metadata
            or "output_tokens" not in metadata
        ):
            _usage["responses_without_usage"] += 1
            return

        input_tokens = metadata["input_tokens"]
        output_tokens = metadata["output_tokens"]

        _usage["input_tokens"] += input_tokens
        _usage["output_tokens"] += output_tokens

        _usage["total_tokens"] += metadata.get(
            "total_tokens",
            input_tokens + output_tokens,
        )