from __future__ import annotations

import json
from pathlib import Path

import pytest

from crossword import budget, cli, config, llm


def test_config_loads_and_models_differ() -> None:
    cfg = config.load_config(Path("config.toml"))
    assert cfg.llm.creator_model != cfg.llm.player_model
    assert len(cfg.dates.dev_days) == 5
    assert len(cfg.dates.final_days) == 3
    assert cfg.target_band == (5, 6)


def test_config_rejects_same_creator_and_player_model(tmp_path: Path) -> None:
    bad = tmp_path / "config.toml"
    bad.write_text(
        """
[dates]
dev_days = ["2026-12-25"]
final_days = ["2026-12-31"]
spare_day = "2026-12-30"

[puzzle]
target_band = [5, 6]
target_center = 5.5
seed = 42

[llm]
base_url = "https://api.groq.com/openai/v1"
creator_model = "openai/gpt-oss-120b"
creator_cheap_model = "openai/gpt-oss-20b"
player_model = "openai/gpt-oss-120b"
cache_dir = "data/llm_cache"
timeout_s = 30
max_retries = 3
""".strip(),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="different"):
        config.load_config(bad)


def test_missing_api_key_raises_clear_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    client = llm.GroqClient(cache_dir=tmp_path / "cache", api_key=None)
    with pytest.raises(RuntimeError, match="GROQ_API_KEY"):
        client.chat(
            model="openai/gpt-oss-120b",
            messages=[{"role": "user", "content": "hi"}],
        )


def test_cache_miss_then_hit_costs_zero_tokens(tmp_path: Path) -> None:
    calls = 0

    def fake_post(url: str, headers: dict[str, str], payload: dict) -> llm.HttpResponse:
        nonlocal calls
        calls += 1
        return llm.HttpResponse(
            status_code=200,
            headers={
                "x-ratelimit-limit-requests": "1000",
                "x-ratelimit-limit-tokens": "200000",
            },
            body={
                "choices": [{"message": {"content": "pong"}}],
                "usage": {"prompt_tokens": 12, "completion_tokens": 3, "total_tokens": 15},
            },
        )

    client = llm.GroqClient(cache_dir=tmp_path / "cache", api_key="test-key", post_fn=fake_post)
    msgs = [{"role": "user", "content": "say pong"}]

    r1 = client.chat(model="openai/gpt-oss-120b", messages=msgs, temperature=0.0)
    assert r1.content == "pong"
    assert r1.cached is False
    assert r1.total_tokens == 15
    assert calls == 1
    assert client.stats.live_calls == 1
    assert client.stats.cache_hits == 0
    assert client.stats.total_tokens == 15

    r2 = client.chat(model="openai/gpt-oss-120b", messages=msgs, temperature=0.0)
    assert r2.content == "pong"
    assert r2.cached is True
    assert r2.total_tokens == 0
    assert calls == 1
    assert client.stats.live_calls == 1
    assert client.stats.cache_hits == 1
    assert client.stats.total_tokens == 15

    # Changing model or temperature must miss cache.
    r3 = client.chat(model="qwen/qwen3.8-27b", messages=msgs, temperature=0.0)
    assert r3.cached is False
    assert calls == 2


def test_retry_on_429_then_success(tmp_path: Path) -> None:
    attempts = 0
    sleeps: list[float] = []

    def fake_post(url: str, headers: dict[str, str], payload: dict) -> llm.HttpResponse:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return llm.HttpResponse(
                status_code=429,
                headers={"retry-after": "0.5"},
                body={"error": {"message": "rate limited"}},
            )
        return llm.HttpResponse(
            status_code=200,
            headers={},
            body={
                "choices": [{"message": {"content": "ok"}}],
                "usage": {"prompt_tokens": 5, "completion_tokens": 1, "total_tokens": 6},
            },
        )

    client = llm.GroqClient(
        cache_dir=tmp_path / "cache",
        api_key="test-key",
        post_fn=fake_post,
        sleep_fn=sleeps.append,
        max_retries=2,
    )
    res = client.chat(model="openai/gpt-oss-20b", messages=[{"role": "user", "content": "x"}])
    assert res.content == "ok"
    assert attempts == 2
    assert sleeps == [0.5]


def test_json_helper_accepts_fenced_and_validates(tmp_path: Path) -> None:
    def fake_post(url: str, headers: dict[str, str], payload: dict) -> llm.HttpResponse:
        return llm.HttpResponse(
            status_code=200,
            headers={},
            body={
                "choices": [{"message": {"content": "```json\n{\"ok\": true, \"n\": 3}\n```"}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20},
            },
        )

    client = llm.GroqClient(cache_dir=tmp_path / "cache", api_key="test-key", post_fn=fake_post)

    def validate(data: object) -> dict:
        if not isinstance(data, dict) or data.get("ok") is not True or not isinstance(data.get("n"), int):
            raise ValueError("expected {ok: true, n: int}")
        return data

    out, _ = client.chat_json(
        model="openai/gpt-oss-120b",
        messages=[{"role": "user", "content": "return json"}],
        validator=validate,
    )
    assert out == {"ok": True, "n": 3}
    assert client.stats.live_calls == 1


def test_json_helper_repairs_once_on_bad_output(tmp_path: Path) -> None:
    replies = iter(["not json at all", '{"answer": "WICKET"}'])

    def fake_post(url: str, headers: dict[str, str], payload: dict) -> llm.HttpResponse:
        return llm.HttpResponse(
            status_code=200,
            headers={},
            body={
                "choices": [{"message": {"content": next(replies)}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            },
        )

    client = llm.GroqClient(cache_dir=tmp_path / "cache", api_key="test-key", post_fn=fake_post)

    def validate(data: object) -> dict:
        if not isinstance(data, dict) or not isinstance(data.get("answer"), str):
            raise ValueError("missing answer")
        return data

    out, _ = client.chat_json(
        model="openai/gpt-oss-120b",
        messages=[{"role": "user", "content": "give answer"}],
        validator=validate,
    )
    assert out == {"answer": "WICKET"}
    assert client.stats.live_calls == 2


def test_json_helper_fails_after_one_repair(tmp_path: Path) -> None:
    replies = iter(['{"wrong": 1}', '{"still_wrong": 2}'])

    def fake_post(url: str, headers: dict[str, str], payload: dict) -> llm.HttpResponse:
        return llm.HttpResponse(
            status_code=200,
            headers={},
            body={
                "choices": [{"message": {"content": next(replies)}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            },
        )

    client = llm.GroqClient(cache_dir=tmp_path / "cache", api_key="test-key", post_fn=fake_post)

    def validate(data: object) -> dict:
        if not isinstance(data, dict) or "answer" not in data:
            raise ValueError("missing answer key")
        return data

    with pytest.raises(ValueError, match="missing answer key"):
        client.chat_json(
            model="openai/gpt-oss-120b",
            messages=[{"role": "user", "content": "give answer"}],
            validator=validate,
        )
    assert client.stats.live_calls == 2
    # Both invalid cache files MUST be deleted so a rerun can try again!
    assert list((tmp_path / "cache").glob("*.json")) == []

    # Next identical call hits HTTP fresh instead of re-reading broken cache.
    fresh_replies = iter(['{"answer": "WICKET"}'])
    client._post_fn = lambda url, headers, payload: llm.HttpResponse(
        status_code=200,
        headers={},
        body={
            "choices": [{"message": {"content": next(fresh_replies)}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        },
    )
    out, res = client.chat_json(
        model="openai/gpt-oss-120b",
        messages=[{"role": "user", "content": "give answer"}],
        validator=validate,
    )
    assert out == {"answer": "WICKET"}
    assert res.cached is False
    assert client.stats.live_calls == 3


def test_estimate_defaults_and_last_run(tmp_path: Path) -> None:
    est_default = budget.estimate_tokens("run-dev", num_days=5, counters_path=tmp_path / "missing.json")
    assert est_default.source == "docs/02"
    assert est_default.total_tokens == 310_000

    est_base = budget.estimate_tokens("baseline", num_days=5, counters_path=tmp_path / "missing.json")
    assert est_base.source == "docs/02"
    assert est_base.total_tokens == 230_000

    counters = tmp_path / "last_run.json"
    counters.write_text(
        json.dumps({"run-dev": {"tokens_per_day": 40_000, "calls_per_day": 36}}),
        encoding="utf-8",
    )
    est_measured = budget.estimate_tokens("run-dev", num_days=5, counters_path=counters)
    assert est_measured.source == str(counters)
    assert est_measured.total_tokens == 200_000


def test_cli_run_dev_and_baseline_exit_without_yes(capsys: pytest.CaptureFixture[str]) -> None:
    for cmd in ("run-dev", "baseline"):
        code = cli.main([cmd])
        captured = capsys.readouterr()
        assert code == 2
        assert "estimated" in captured.out.lower()
        assert "--yes" in captured.out


def test_cli_check_passes_sample_and_fails_bad_puzzle(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = cli.main(["check", "starter/sample_puzzle.json"])
    out = capsys.readouterr().out
    assert code == 0
    assert "PASS starter/sample_puzzle.json" in out

    bad_file = tmp_path / "bad.json"
    data = json.loads(Path("starter/sample_puzzle.json").read_text(encoding="utf-8"))
    data["words"][0]["clue"] = "Contains TRAILER right here"
    bad_file.write_text(json.dumps(data), encoding="utf-8")

    bad_code = cli.main(["check", str(bad_file)])
    bad_out = capsys.readouterr().out
    assert bad_code == 1
    assert "FAIL" in bad_out
    assert "clue contains the answer" in bad_out
