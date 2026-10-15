import pytest
from pydantic import ValidationError

from app.ai.providers import ai_status, fallback_chain, parse_providers

pytestmark = pytest.mark.feature("FP-110")


def test_self_hosted_providers_without_key_are_parsed() -> None:
    [ollama, vllm] = parse_providers(
        '[{"name":"local","model":"ollama/qwen2.5:14b","stream":true,"api_base":"http://host.docker.internal:11434"},'
        '{"name":"vllm","model":"openai/llama-3","stream":true,"api_base":"http://gpu.lan:8000/v1",'
        '"max_concurrency":1,"extra":{"temperature":0.7}}]'
    )
    assert (ollama.model, ollama.api_key) == ("ollama/qwen2.5:14b", None)
    assert ollama.api_base == "http://host.docker.internal:11434"
    assert (vllm.api_base, vllm.api_key, vllm.max_concurrency) == (
        "http://gpu.lan:8000/v1",
        None,
        1,
    )
    assert vllm.extra == {"temperature": 0.7}
    assert ai_status('[{"name":"local","model":"ollama/x","stream":true}]') == ("configured", [])


def test_duplicate_provider_names_are_a_configuration_error() -> None:
    with pytest.raises(ValidationError, match="duplicate provider names: a"):
        parse_providers(
            '[{"name":"a","model":"m","stream":true},{"name":"a","model":"n","stream":true}]'
        )
    assert (
        ai_status(
            '[{"name":"a","model":"m","stream":true},{"name":"a","model":"n","stream":true}]'
        )[0]
        == "misconfigured"
    )


@pytest.mark.feature("FP-113")
def test_routes_must_name_a_configured_provider() -> None:
    raw = '[{"name":"a","model":"m","stream":true}]'
    assert ai_status(raw, {"narration": "a", "image": None}) == ("configured", [])
    assert ai_status(raw, {"narration": "nope"}) == ("misconfigured", ["AI_ROUTES.narration"])


@pytest.mark.feature("FP-113")
def test_fallback_chain_puts_the_routed_provider_first() -> None:
    providers = parse_providers(
        '[{"name":"a","model":"m","stream":true},{"name":"b","model":"m","stream":true},{"name":"c","model":"m","stream":true}]'
    )
    names = lambda purpose: [p.name for p in fallback_chain(providers, routes, purpose)]  # noqa: E731
    routes = {"narration": "b", "image": None}
    assert names("narration") == ["b", "a", "c"]
    assert names("background") == ["a", "b", "c"]  # unrouted: list order
    assert names("image") == []  # routed to null: disabled
