
"""Test the embedding provider without network access or real credentials."""

import json

import httpx
import pytest

from app.services.embedding_provider import (
    EmbeddingConfigurationError,
    EmbeddingUpstreamError,
    OpenAICompatibleEmbedder,
)


@pytest.fixture(autouse=True)
def embedding_environment(monkeypatch):
    """Provide isolated synthetic provider configuration."""
    monkeypatch.setenv(
        "GONURSE_EMBEDDING_BASE_URL",
        "https://embeddings.example.test/v1",
    )
    monkeypatch.setenv("GONURSE_EMBEDDING_MODEL", "synthetic-embedding-model")
    monkeypatch.setenv("GONURSE_EMBEDDING_API_KEY", "synthetic-secret")
    monkeypatch.setenv("GONURSE_EMBEDDING_TIMEOUT_SECONDS", "12.5")


def response_with_json(body):
    return httpx.Response(
        200,
        stream=httpx.ByteStream(json.dumps(body).encode()),
    )


def embedding_response(vectors):
    return {
        "data": [
            {"index": index, "embedding": vector}
            for index, vector in enumerate(vectors)
        ]
    }


def test_configured_request_and_valid_embeddings():
    requests = []

    def handle(request):
        requests.append(request)

        assert str(request.url) == (
            "https://embeddings.example.test/v1/embeddings"
        )
        assert request.headers["authorization"] == "Bearer synthetic-secret"
        assert request.headers["content-type"] == "application/json"

        payload = json.loads(request.content)

        assert payload == {
            "model": "synthetic-embedding-model",
            "input": ["nursing education", "critical care"],
            "encoding_format": "float",
        }

        return response_with_json(
            embedding_response([[0.1, 0.2], [0.3, 0.4]])
        )

    provider = OpenAICompatibleEmbedder(
        transport=httpx.MockTransport(handle)
    )

    result = provider.embed(["nursing education", "critical care"])

    assert result == [[0.1, 0.2], [0.3, 0.4]]
    assert len(requests) == 1


def test_response_order_uses_embedding_indexes():
    def handle(request):
        return response_with_json(
            {
                "data": [
                    {"index": 1, "embedding": [0.3, 0.4]},
                    {"index": 0, "embedding": [0.1, 0.2]},
                ]
            }
        )

    provider = OpenAICompatibleEmbedder(
        transport=httpx.MockTransport(handle)
    )

    assert provider.embed(["first", "second"]) == [
        [0.1, 0.2],
        [0.3, 0.4],
    ]


@pytest.mark.parametrize(
    "missing_variable",
    [
        "GONURSE_EMBEDDING_MODEL",
        "GONURSE_EMBEDDING_API_KEY",
    ],
)
def test_missing_required_configuration_fails(
    monkeypatch,
    missing_variable,
):
    monkeypatch.delenv(missing_variable)

    with pytest.raises(EmbeddingConfigurationError):
        OpenAICompatibleEmbedder()


@pytest.mark.parametrize(
    "url",
    [
        "ftp://embeddings.example.test/v1",
        "http://embeddings.example.test/v1",
        "https://user:password@embeddings.example.test/v1",
        "https://embeddings.example.test/v1?secret=value",
        "not-a-valid-url",
    ],
)
def test_invalid_service_url_fails(monkeypatch, url):
    monkeypatch.setenv("GONURSE_EMBEDDING_BASE_URL", url)

    with pytest.raises(EmbeddingConfigurationError):
        OpenAICompatibleEmbedder()


@pytest.mark.parametrize(
    "timeout",
    [
        "not-a-number",
        "0",
        "-1",
        "inf",
    ],
)
def test_invalid_timeout_fails(monkeypatch, timeout):
    monkeypatch.setenv("GONURSE_EMBEDDING_TIMEOUT_SECONDS", timeout)

    with pytest.raises(EmbeddingConfigurationError):
        OpenAICompatibleEmbedder()


@pytest.mark.parametrize(
    "texts",
    [
        [],
        [""],
        ["   "],
        ["valid text", ""],
    ],
)
def test_empty_embedding_input_fails(texts):
    provider = OpenAICompatibleEmbedder(
        transport=httpx.MockTransport(
            lambda request: pytest.fail("Unexpected network request")
        )
    )

    with pytest.raises(EmbeddingUpstreamError):
        provider.embed(texts)


def test_http_error_is_reported_without_exposing_provider_details():
    def handle(request):
        return httpx.Response(503, text="synthetic provider failure")

    provider = OpenAICompatibleEmbedder(
        transport=httpx.MockTransport(handle)
    )

    with pytest.raises(
        EmbeddingUpstreamError,
        match="Embedding service request failed",
    ):
        provider.embed(["synthetic text"])


def test_malformed_json_response_fails():
    def handle(request):
        return httpx.Response(200, text="not-json")

    provider = OpenAICompatibleEmbedder(
        transport=httpx.MockTransport(handle)
    )

    with pytest.raises(EmbeddingUpstreamError):
        provider.embed(["synthetic text"])


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"data": []},
        {"data": [{"index": 0, "embedding": []}]},
        {"data": [{"index": 0, "embedding": [float("nan")]}]},
        {"data": [{"index": 0, "embedding": [float("inf")]}]},
        {
            "data": [
                {"index": 0, "embedding": [0.1, 0.2]},
                {"index": 0, "embedding": [0.3, 0.4]},
            ]
        },
        {
            "data": [
                {"index": 2, "embedding": [0.1, 0.2]},
            ]
        },
        {
            "data": [
                {"index": 0, "embedding": [0.1, 0.2]},
                {"index": 1, "embedding": [0.3]},
            ]
        },
    ],
)
def test_invalid_embedding_response_fails(body):
    def handle(request):
        return response_with_json(body)

    provider = OpenAICompatibleEmbedder(
        transport=httpx.MockTransport(handle)
    )

    with pytest.raises(EmbeddingUpstreamError):
        provider.embed(["first", "second"])


def test_oversized_response_fails():
    def handle(request):
        return httpx.Response(
            200,
            content=b"x" * (10 * 1024 * 1024 + 1),
        )

    provider = OpenAICompatibleEmbedder(
        transport=httpx.MockTransport(handle)
    )

    with pytest.raises(
        EmbeddingUpstreamError,
        match="response is too large",
    ):
        provider.embed(["synthetic text"])
