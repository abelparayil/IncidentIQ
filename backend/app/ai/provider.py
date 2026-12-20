"""Embedding provider boundary: the rest of the app never imports a vendor SDK."""

import hashlib
import math
import re
from typing import Protocol

from app.errors import InvalidModelOutputError, ProviderUnavailableError
from app.models import EMBEDDING_DIM

TIMEOUT_SECONDS = 20


class EmbeddingProvider(Protocol):
    """Like a C# interface, but matched by shape: implementations need not inherit from it."""

    model: str

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class MockEmbeddings:
    """Deterministic word hashing. Matches shared words only and understands no meaning."""

    model = "mock-hash-v1"

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_query(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        vector = [0.0] * EMBEDDING_DIM
        for word in re.findall(r"\w+", text.lower()) or ["<empty>"]:
            # hashlib, not hash(): Python randomizes hash() on every process start.
            digest = hashlib.sha256(word.encode()).digest()
            vector[int.from_bytes(digest[:4]) % EMBEDDING_DIM] += 1.0
        return vector


class GeminiEmbeddings:
    model = "gemini-embedding-001"

    def __init__(self, api_key: str) -> None:
        # Imported here so mock mode and tests do not pay for loading the SDK.
        from google.genai import Client
        from google.genai.types import HttpOptions
        from langchain_google_genai import GoogleGenerativeAIEmbeddings

        self._client = GoogleGenerativeAIEmbeddings(
            model=self.model,
            api_key=api_key,
            vertexai=False,
            output_dimensionality=EMBEDDING_DIM,
        )
        # The adapter has no working timeout option (the SDK overrides client_args), so give it
        # a client that has one. HttpOptions takes milliseconds.
        self._client.client = Client(
            api_key=api_key,
            vertexai=False,
            http_options=HttpOptions(timeout=TIMEOUT_SECONDS * 1000),
        )

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._call(self._client.embed_documents, texts)

    def embed_query(self, text: str) -> list[float]:
        return self._call(self._client.embed_query, text)

    @staticmethod
    def _call(function, argument):
        from langchain_google_genai._common import GoogleGenerativeAIError

        try:
            return function(argument)
        except GoogleGenerativeAIError as exc:
            raise ProviderUnavailableError(
                "The embedding provider is unavailable. Check the API key and quota, then retry."
            ) from exc


def embed_chunks(provider: EmbeddingProvider, texts: list[str]) -> list[list[float]]:
    return _validated(provider.embed_documents(texts), expected_count=len(texts))


def embed_query(provider: EmbeddingProvider, text: str) -> list[float]:
    return _validated([provider.embed_query(text)], expected_count=1)[0]


def _validated(vectors: list[list[float]], expected_count: int) -> list[list[float]]:
    """Reject anything that would pair text with the wrong vector or break cosine distance."""
    valid = len(vectors) == expected_count and all(
        len(vector) == EMBEDDING_DIM and all(map(math.isfinite, vector)) and any(vector)
        for vector in vectors
    )
    if not valid:
        raise InvalidModelOutputError("The embedding provider returned unusable vectors")
    return vectors
