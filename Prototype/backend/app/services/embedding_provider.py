
"""Configurable OpenAI-compatible embedding provider for synthetic prototype data."""

import math
import os
from urllib.parse import urlsplit

import httpx


class EmbeddingConfigurationError(Exception):
    """Raised when embedding provider configuration is missing or invalid."""


class EmbeddingUpstreamError(Exception):
    """Raised when the embedding service fails or returns invalid data."""


class OpenAICompatibleEmbedder:
    """Generate text embeddings through an OpenAI-compatible API."""

    def __init__(
        self,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.transport = transport

        self.base_url = os.getenv(
            "GONURSE_EMBEDDING_BASE_URL",
            "https://api.openai.com/v1",
        ).rstrip("/")

        self.model = os.getenv("GONURSE_EMBEDDING_MODEL", "").strip()
        self.api_key = os.getenv("GONURSE_EMBEDDING_API_KEY", "").strip()

        try:
            self.timeout = float(
                os.getenv("GONURSE_EMBEDDING_TIMEOUT_SECONDS", "20")
            )
        except ValueError:
            raise EmbeddingConfigurationError(
                "Embedding timeout must be a number."
            ) from None

        try:
            parsed = urlsplit(self.base_url)
            hostname = parsed.hostname
            parsed.port
        except ValueError:
            raise EmbeddingConfigurationError(
                "Embedding service URL is invalid."
            ) from None

        if (
            parsed.scheme not in {"https", "http"}
            or not parsed.netloc
            or not hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        ):
            raise EmbeddingConfigurationError(
                "Embedding service URL is invalid."
            )

        if parsed.scheme != "https" and hostname not in {
            "localhost",
            "127.0.0.1",
            "::1",
        }:
            raise EmbeddingConfigurationError(
                "Embedding service must use HTTPS."
            )

        if not self.model:
            raise EmbeddingConfigurationError(
                "GONURSE_EMBEDDING_MODEL is required."
            )

        if not self.api_key:
            raise EmbeddingConfigurationError(
                "GONURSE_EMBEDDING_API_KEY is required."
            )

        if not math.isfinite(self.timeout) or self.timeout <= 0:
            raise EmbeddingConfigurationError(
                "Embedding timeout must be a positive number."
            )

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Return one validated embedding vector for each input text."""
        if not texts or any(
            not isinstance(text, str) or not text.strip()
            for text in texts
        ):
            raise EmbeddingUpstreamError(
                "Embedding input must contain non-empty text."
            )

        try:
            with httpx.Client(
                timeout=self.timeout,
                transport=self.transport,
                follow_redirects=False,
                trust_env=False,
            ) as client:
                response = client.post(
                    f"{self.base_url}/embeddings",
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json",
                        "Accept-Encoding": "identity",
                    },
                    json={
                        "model": self.model,
                        "input": texts,
                        "encoding_format": "float",
                    },
                )

                response.raise_for_status()

                if len(response.content) > 10 * 1024 * 1024:
                    raise EmbeddingUpstreamError(
                        "Embedding service response is too large."
                    )

                payload = response.json()

        except EmbeddingUpstreamError:
            raise
        except (httpx.HTTPError, ValueError):
            raise EmbeddingUpstreamError(
                "Embedding service request failed."
            ) from None

        try:
            if not isinstance(payload, dict):
                raise ValueError("Invalid response.")

            records = payload["data"]

            if not isinstance(records, list) or len(records) != len(texts):
                raise ValueError("Unexpected embedding count.")

            vectors: list[list[float] | None] = [None] * len(texts)

            for record in records:
                if not isinstance(record, dict):
                    raise ValueError("Invalid embedding record.")

                index = record["index"]
                values = record["embedding"]

                if (
                    not isinstance(index, int)
                    or isinstance(index, bool)
                    or index < 0
                    or index >= len(texts)
                    or vectors[index] is not None
                    or not isinstance(values, list)
                    or not values
                ):
                    raise ValueError("Invalid embedding record.")

                vector = [float(value) for value in values]

                if not all(math.isfinite(value) for value in vector):
                    raise ValueError("Embedding contains invalid values.")

                vectors[index] = vector

            if any(vector is None for vector in vectors):
                raise ValueError("Embedding response is incomplete.")

            dimensions = {
                len(vector)
                for vector in vectors
                if vector is not None
            }

            if len(dimensions) != 1:
                raise ValueError("Embedding dimensions do not match.")

            return [
                vector
                for vector in vectors
                if vector is not None
            ]

        except (KeyError, TypeError, ValueError, OverflowError):
            raise EmbeddingUpstreamError(
                "Embedding service returned invalid data."
            ) from None
