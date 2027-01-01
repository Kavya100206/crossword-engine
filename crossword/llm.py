from __future__ import annotations

import hashlib
import json
import os
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, TypeVar

import requests

T = TypeVar("T")

DEFAULT_BASE_URL = "https://api.groq.com/openai/v1"
RATE_LIMIT_PREFIX = "x-ratelimit-"


class RateLimitPauseError(RuntimeError):
    """Raised when a model hits a long rate limit so a run can wait or resume cleanly."""

    def __init__(self, model: str, retry_after_s: float | None, message: str) -> None:
        super().__init__(message)
        self.model = model
        self.retry_after_s = retry_after_s


@dataclass
class HttpResponse:
    status_code: int
    headers: dict[str, str]
    body: dict[str, Any]


@dataclass
class LLMStats:
    live_calls: int = 0
    cache_hits: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0

    def record_live(self, prompt: int, completion: int, total: int) -> None:
        self.live_calls += 1
        self.prompt_tokens += prompt
        self.completion_tokens += completion
        self.total_tokens += total

    def record_hit(self) -> None:
        self.cache_hits += 1

    def to_dict(self) -> dict[str, int]:
        return {
            "live_calls": self.live_calls,
            "cache_hits": self.cache_hits,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
        }


@dataclass(frozen=True)
class ChatResult:
    content: str
    model: str
    cached: bool
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    rate_limits: dict[str, str] = field(default_factory=dict)
    cache_path: Path | None = None


PostFn = Callable[[str, dict[str, str], dict[str, Any]], HttpResponse]
SleepFn = Callable[[float], None]
ValidatorFn = Callable[[Any], T]


def _cache_key(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _extract_rate_limits(headers: dict[str, str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for k, v in headers.items():
        lk = k.lower()
        if lk.startswith(RATE_LIMIT_PREFIX) or lk == "retry-after":
            out[lk] = str(v)
    return out


def _strip_json_fences(text: str) -> str:
    stripped = text.strip()
    match = re.match(r"^```(?:json)?\s*\n?(.*?)\n?```$", stripped, flags=re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return stripped


def _parse_retry_after(value: str | None) -> float | None:
    if not value:
        return None
    try:
        delay = float(value.strip())
    except ValueError:
        return None
    return max(0.0, delay)


class GroqClient:
    """Minimal Groq OpenAI-compatible client with disk cache, backoff, and counters."""

    def __init__(
        self,
        cache_dir: Path = Path("data/llm_cache"),
        base_url: str = DEFAULT_BASE_URL,
        api_key: str | None = None,
        timeout_s: int = 60,
        max_retries: int = 4,
        post_fn: PostFn | None = None,
        sleep_fn: SleepFn = time.sleep,
        ratelimits_path: Path | None = None,
    ) -> None:
        self.cache_dir = Path(cache_dir)
        self.base_url = base_url.rstrip("/")
        self._api_key = api_key if api_key is not None else os.environ.get("GROQ_API_KEY")
        self.timeout_s = timeout_s
        self.max_retries = max_retries
        self._post_fn = post_fn or self._requests_post
        self._sleep_fn = sleep_fn
        self.ratelimits_path = ratelimits_path or (self.cache_dir.parent / "ratelimits.json")
        self.stats = LLMStats()
        self.last_rate_limits: dict[str, dict[str, str]] = {}

    def _require_key(self) -> str:
        if not self._api_key or not self._api_key.strip():
            raise RuntimeError("GROQ_API_KEY is not set in the environment")
        return self._api_key.strip()

    def _requests_post(self, url: str, headers: dict[str, str], payload: dict[str, Any]) -> HttpResponse:
        resp = requests.post(url, headers=headers, json=payload, timeout=self.timeout_s)
        try:
            body = resp.json()
        except ValueError:
            body = {"error": {"message": resp.text[:300]}}
        return HttpResponse(
            status_code=resp.status_code,
            headers={k.lower(): v for k, v in resp.headers.items()},
            body=body,
        )

    def _record_rate_limits(self, model: str, headers: dict[str, str]) -> dict[str, str]:
        limits = _extract_rate_limits(headers)
        if not limits:
            return {}
        self.last_rate_limits[model] = limits
        try:
            self.ratelimits_path.parent.mkdir(parents=True, exist_ok=True)
            existing: dict[str, Any] = {}
            if self.ratelimits_path.exists():
                existing = json.loads(self.ratelimits_path.read_text(encoding="utf-8"))
            existing[model] = {
                "updated_at": datetime.now(timezone.utc).isoformat(),
                "headers": limits,
            }
            self.ratelimits_path.write_text(json.dumps(existing, indent=2, sort_keys=True), encoding="utf-8")
        except OSError:
            pass
        return limits

    def list_models(self) -> list[dict[str, Any]]:
        key = self._require_key()
        resp = requests.get(
            f"{self.base_url}/models",
            headers={"Authorization": f"Bearer {key}", "User-Agent": "dubdub-crossword-engine/0.1"},
            timeout=self.timeout_s,
        )
        resp.raise_for_status()
        data = resp.json().get("data", [])
        return sorted(data, key=lambda item: item.get("id", ""))

    def chat(
        self,
        model: str,
        messages: list[dict[str, str]],
        temperature: float = 0.0,
        max_tokens: int | None = None,
        response_format: dict[str, Any] | None = None,
        extra_params: dict[str, Any] | None = None,
    ) -> ChatResult:
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
        }
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        if response_format is not None:
            payload["response_format"] = response_format
        if extra_params:
            payload.update(extra_params)

        key_hash = _cache_key(payload)
        cache_path = self.cache_dir / f"{key_hash}.json"
        if cache_path.exists():
            cached = json.loads(cache_path.read_text(encoding="utf-8"))
            self.stats.record_hit()
            return ChatResult(
                content=str(cached["content"]),
                model=str(cached["model"]),
                cached=True,
                prompt_tokens=0,
                completion_tokens=0,
                total_tokens=0,
                rate_limits=cached.get("rate_limits", {}),
                cache_path=cache_path,
            )

        api_key = self._require_key()
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "dubdub-crossword-engine/0.1",
        }

        last_err: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                resp = self._post_fn(url, headers, payload)
            except requests.RequestException as exc:
                last_err = exc
                if attempt >= self.max_retries:
                    raise RuntimeError(f"Groq request failed after {attempt + 1} attempts: {exc}") from exc
                self._sleep_fn(min(2.0 ** attempt, 30.0))
                continue

            limits = self._record_rate_limits(model, resp.headers)
            if resp.status_code == 200:
                choices = resp.body.get("choices") or []
                if not choices:
                    raise RuntimeError(f"Groq response missing choices for model {model}")
                message = choices[0].get("message") or {}
                content = str(message.get("content") or "")
                usage = resp.body.get("usage") or {}
                prompt_t = int(usage.get("prompt_tokens") or 0)
                comp_t = int(usage.get("completion_tokens") or 0)
                total_t = int(usage.get("total_tokens") or (prompt_t + comp_t))
                self.stats.record_live(prompt_t, comp_t, total_t)

                self.cache_dir.mkdir(parents=True, exist_ok=True)
                record = {
                    "model": model,
                    "content": content,
                    "usage": {
                        "prompt_tokens": prompt_t,
                        "completion_tokens": comp_t,
                        "total_tokens": total_t,
                    },
                    "rate_limits": limits,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                }
                cache_path.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
                return ChatResult(
                    content=content,
                    model=model,
                    cached=False,
                    prompt_tokens=prompt_t,
                    completion_tokens=comp_t,
                    total_tokens=total_t,
                    rate_limits=limits,
                    cache_path=cache_path,
                )

            retryable = resp.status_code == 429 or 500 <= resp.status_code < 600
            err_msg = ""
            if isinstance(resp.body, dict):
                err_obj = resp.body.get("error")
                if isinstance(err_obj, dict):
                    err_msg = str(err_obj.get("message") or "")
                else:
                    err_msg = str(resp.body)[:200]
            last_err = RuntimeError(f"Groq HTTP {resp.status_code}: {err_msg}")
            if retryable and attempt < self.max_retries:
                retry_after = _parse_retry_after(
                    resp.headers.get("retry-after") or resp.headers.get("Retry-After")
                )
                if resp.status_code == 429 and retry_after is not None and retry_after > 60.0:
                    raise RateLimitPauseError(model, retry_after, str(last_err))
                delay = retry_after if retry_after is not None else min(2.0 ** attempt, 30.0)
                self._sleep_fn(delay)
                continue
            if resp.status_code == 429:
                retry_after = _parse_retry_after(
                    resp.headers.get("retry-after") or resp.headers.get("Retry-After")
                )
                raise RateLimitPauseError(model, retry_after, str(last_err))
            raise last_err

        raise last_err or RuntimeError("Groq request failed")

    def chat_json(
        self,
        model: str,
        messages: list[dict[str, str]],
        validator: ValidatorFn[T],
        temperature: float = 0.0,
        max_tokens: int | None = None,
        response_format: dict[str, Any] | None = None,
        extra_params: dict[str, Any] | None = None,
    ) -> tuple[T, ChatResult]:
        res = self.chat(
            model=model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            response_format=response_format,
            extra_params=extra_params,
        )
        first_error = ""
        try:
            parsed = json.loads(_strip_json_fences(res.content))
            return validator(parsed), res
        except (json.JSONDecodeError, ValueError, TypeError) as exc:
            first_error = str(exc)

        repair_messages = [
            *messages,
            {"role": "assistant", "content": res.content},
            {
                "role": "user",
                "content": (
                    f"Your previous output was invalid: {first_error}. "
                    "Return the COMPLETE valid JSON matching the required schema with ALL required items "
                    "(not only the missing ones), with no prose."
                ),
            },
        ]
        res2 = self.chat(
            model=model,
            messages=repair_messages,
            temperature=0.0,
            max_tokens=max_tokens,
            response_format=response_format,
            extra_params=extra_params,
        )
        try:
            parsed2 = json.loads(_strip_json_fences(res2.content))
            return validator(parsed2), res2
        except (json.JSONDecodeError, ValueError, TypeError):
            for path in (res.cache_path, res2.cache_path):
                if path is not None:
                    try:
                        path.unlink(missing_ok=True)
                    except OSError:
                        pass
            raise
