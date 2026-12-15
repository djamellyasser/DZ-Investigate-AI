from dataclasses import asdict
from typing import Sequence

import groq
import httpx
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from app.core.config import Settings
from app.services.llm.base import Completion, LLMError, Message


class GroqService:
    def __init__(self, settings: Settings, client: httpx.Client | None = None) -> None:
        self._settings = settings
        key = settings.groq_api_key.get_secret_value().strip()
        self._client = groq.Groq(
            api_key=key, timeout=settings.llm_timeout, max_retries=1, http_client=client,
        ) if key else None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        if self._client is not None:
            self._client.close()

    @property
    def configured(self) -> bool:
        return self._client is not None

    def generate(self, messages: Sequence[Message]) -> str:
        return self._complete(messages, self._settings.llm_max_completion_tokens).text

    def generate_structured(self, messages: Sequence[Message], tokens: int, timeout: float) -> Completion:
        return self._complete(messages, min(tokens, self._settings.llm_max_completion_tokens),
                              structured=True, timeout=timeout)

    def test_connectivity(self) -> None:
        self._complete([Message("user", "Reply with the word READY.")], 128, probe=True)

    def _complete(self, messages: Sequence[Message], tokens: int, *, probe: bool = False,
                  structured: bool = False, timeout: float | None = None) -> Completion:
        if self._client is None:
            raise LLMError("not_configured", "Set GROQ_API_KEY in the root .env and restart the backend.")
        options = {}
        if self._settings.llm_model.startswith("openai/gpt-oss-"):
            options.update(reasoning_effort="low", include_reasoning=False)
        if structured:
            options["response_format"] = {"type": "json_object"}
        client = self._client
        if probe or structured:
            # One SDK retry uses bounded exponential backoff for provider 429s.
            client = client.with_options(max_retries=1, timeout=timeout or self._settings.llm_timeout)
        try:
            result = client.chat.completions.create(
                model=self._settings.llm_model,
                messages=[asdict(message) for message in messages],
                temperature=self._settings.llm_temperature,
                max_completion_tokens=tokens,
                **options,
            )
        except groq.APITimeoutError:
            raise LLMError("network_timeout", "Groq did not respond within the configured timeout.", 504) from None
        except groq.APIConnectionError:
            raise LLMError("network_error", "Groq could not be reached. Check backend network access.") from None
        except groq.APIStatusError as exc:
            status = exc.status_code
            body = exc.body
            if isinstance(body, dict) and isinstance(body.get("error"), dict):
                body = body["error"]
            code = body.get("code") if isinstance(body, dict) else None
            if status in (401, 403):
                raise LLMError("authentication_failed", "Groq rejected the API key or its permissions.", 502) from None
            if status == 429:
                raise LLMError("rate_limited", "Groq rate limit reached. Try again later.", 429) from None
            if status == 404 or code in ("model_not_found", "model_decommissioned", "model_not_available"):
                raise LLMError("model_unavailable", "The configured Groq model is unavailable.") from None
            if status in (400, 422):
                raise LLMError("invalid_request", "Groq rejected the request parameters. Check the model settings.", 502) from None
            if status == 408:
                raise LLMError("network_timeout", "Groq reported a request timeout.", 504) from None
            raise LLMError("provider_unavailable", "Groq could not complete the request. Try again later.") from None
        except groq.APIResponseValidationError:
            raise LLMError("invalid_response", "Groq returned an invalid completion.", 502) from None

        choices = getattr(result, "choices", None)
        if choices:
            content = getattr(choices[0].message, "content", None)
            if structured or isinstance(content, str) and content.strip():
                usage = getattr(result, "usage", None)
                return Completion(content or "", getattr(usage, "prompt_tokens", None),
                                  getattr(usage, "completion_tokens", None))
        raise LLMError("invalid_response", "Groq returned an invalid completion.", 502)

    def stream_text(self, messages: Sequence[Message], tokens: int, timeout: float):
        """Yield visible content only and close the provider connection on cancellation."""
        if self._client is None:
            raise LLMError("not_configured", "Groq is not configured.")
        options = {"reasoning_effort": "low", "include_reasoning": False} if (
            self._settings.llm_model.startswith("openai/gpt-oss-")) else {}
        for attempt in range(2):
            try:
                with self._client.with_options(max_retries=0, timeout=timeout).chat.completions.create(
                    model=self._settings.llm_model, messages=[asdict(message) for message in messages],
                    max_completion_tokens=min(tokens, self._settings.llm_max_completion_tokens),
                    temperature=min(self._settings.llm_temperature, 0.2), stream=True, **options,
                ) as response:
                    for chunk in response:
                        if chunk.choices and chunk.choices[0].delta.content:
                            yield chunk.choices[0].delta.content
                return
            except groq.RateLimitError as exc:
                if attempt == 1:
                    retry_after = getattr(getattr(exc, "response", None), "headers", {}).get("retry-after")
                    message = f"Groq rate limit reached (Retry-After: {retry_after}s)." if retry_after else "Groq rate limit reached after one retry."
                    raise LLMError("rate_limited", message, 429) from None
                headers = getattr(getattr(exc, "response", None), "headers", {})
                try:
                    retry_after = headers.get("retry-after")
                    delay = 0.5 * (2 ** attempt)
                    if retry_after is None:
                        pass
                    else:
                        try:
                            provider_delay = float(retry_after)
                        except ValueError:
                            provider_delay = (parsedate_to_datetime(retry_after) - datetime.now(timezone.utc)).total_seconds()
                        delay = max(delay, max(0.0, provider_delay))
                except (TypeError, ValueError):
                    delay = 0.5
                if delay > 3:
                    raise LLMError("rate_limited", f"Groq rate limit reached (Retry-After: {headers.get('retry-after')}).", 429) from None
                time.sleep(delay)
            except groq.APITimeoutError:
                raise LLMError("network_timeout", "Groq did not respond within the configured timeout.", 504) from None
            except groq.APIError:
                raise LLMError("stream_unavailable", "Groq could not complete the response.") from None
