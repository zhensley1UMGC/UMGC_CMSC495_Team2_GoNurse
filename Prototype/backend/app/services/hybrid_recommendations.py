
"""Hybrid recommendation ranking using deterministic and semantic relevance."""

import math
from collections.abc import Iterable, Sequence

from .. import database as db
from .embedding_provider import (
    EmbeddingUpstreamError,
    OpenAICompatibleEmbedder,
)
from .recommendations import rank


def _normalize_text(value: str) -> str:
    """Normalize text consistently before sending it for embedding."""
    return " ".join(value.strip().casefold().split())


def _normalize_labels(values: list[str]) -> str:
    """Normalize and consistently order profile and opportunity labels."""
    return ", ".join(
        sorted(
            (_normalize_text(value) for value in values),
            key=str.casefold,
        )
    )


def profile_text(profile: db.Profile) -> str:
    """Build embedding text from limited, non-identifying profile fields."""
    return "\n".join(
        (
            f"Profile skills: {_normalize_labels(profile.skills)}",
            f"Profile interests: {_normalize_labels(profile.interests)}",
            f"Profile availability: {_normalize_labels(profile.availability)}",
        )
    )


def opportunity_text(opportunity: db.Opportunity) -> str:
    """Build embedding text without IDs, ownership, or status information."""
    return "\n".join(
        (
            f"Opportunity title: {_normalize_text(opportunity.title)}",
            f"Opportunity description: {_normalize_text(opportunity.description)}",
            f"Opportunity category: {_normalize_text(opportunity.category)}",
            f"Opportunity required skills: {_normalize_labels(opportunity.required_skills)}",
            f"Opportunity interests: {_normalize_labels(opportunity.interests)}",
            f"Opportunity availability: {_normalize_labels(opportunity.availability)}",
        )
    )


def cosine_similarity(left: Sequence[float], right: Sequence[float]) -> float:
    """Calculate cosine similarity for two finite, non-empty vectors."""
    if len(left) != len(right) or not left:
        raise EmbeddingUpstreamError(
            "Embedding service returned incompatible vector dimensions."
        )

    if any(
        not math.isfinite(value)
        for value in (*left, *right)
    ):
        raise EmbeddingUpstreamError(
            "Embedding service returned invalid vector values."
        )

    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))

    if left_norm == 0 or right_norm == 0:
        return 0.0

    similarity = sum(
        a * b for a, b in zip(left, right, strict=True)
    ) / (left_norm * right_norm)

    if not math.isfinite(similarity):
        raise EmbeddingUpstreamError(
            "Embedding similarity calculation failed."
        )

    return similarity


def _normalized_cosine(similarity: float) -> float:
    """Map cosine similarity from [-1, 1] into [0, 1]."""
    return min(1.0, max(0.0, (similarity + 1.0) / 2.0))


def _min_max(scores: dict[str, float]) -> dict[str, float]:
    """Normalize deterministic scores into [0, 1]."""
    if not scores:
        return {}

    low = min(scores.values())
    high = max(scores.values())

    if high == low:
        return {item_id: 0.0 for item_id in scores}

    return {
        item_id: (score - low) / (high - low)
        for item_id, score in scores.items()
    }


def rank_hybrid(
    profile: db.Profile,
    opportunities: Iterable[db.Opportunity],
    limit: int,
    embedder: OpenAICompatibleEmbedder,
) -> list[tuple[float, db.Opportunity, str]]:
    """Rank eligible opportunities using equal-weight deterministic and semantic scores.

    Existing deterministic eligibility rules are applied first. Only eligible
    opportunities are sent to the embedding provider.
    """
    if limit < 1:
        return []

    eligible = rank(profile, opportunities, 2**31 - 1)

    if not eligible:
        return []

    profile_embedding_text = profile_text(profile)
    opportunity_embedding_texts = [
        opportunity_text(item)
        for _, item, _ in eligible
    ]

    vectors = embedder.embed(
        [profile_embedding_text, *opportunity_embedding_texts]
    )

    if len(vectors) != len(eligible) + 1:
        raise EmbeddingUpstreamError(
            "Embedding service returned an unexpected number of vectors."
        )

    profile_vector = vectors[0]
    opportunity_vectors = vectors[1:]

    if not profile_vector:
        raise EmbeddingUpstreamError(
            "Embedding service returned an empty profile vector."
        )

    if any(
        len(vector) != len(profile_vector)
        for vector in opportunity_vectors
    ):
        raise EmbeddingUpstreamError(
            "Embedding service returned inconsistent vector dimensions."
        )

    deterministic_scores = {
        item.id: float(score)
        for score, item, _ in eligible
    }

    deterministic_normalized = _min_max(deterministic_scores)

    semantic_scores = {
        item.id: _normalized_cosine(
            cosine_similarity(profile_vector, vector)
        )
        for (_, item, _), vector in zip(
            eligible,
            opportunity_vectors,
            strict=True,
        )
    }

    by_id = {
        item.id: item
        for _, item, _ in eligible
    }

    combined_scores = {
        item_id: (
            deterministic_normalized[item_id] + semantic_scores[item_id]
        ) / 2.0
        for item_id in deterministic_scores
    }

    explanations = {
        item.id: explanation
        for _, item, explanation in eligible
    }

    ordered = sorted(
        combined_scores,
        key=lambda item_id: (
            -combined_scores[item_id],
            by_id[item_id].title.casefold(),
            by_id[item_id].id,
        ),
    )

    return [
        (
            combined_scores[item_id],
            by_id[item_id],
            (
                f"{explanations[item_id]} "
                "Ranked using equal-weight deterministic and semantic relevance."
            ),
        )
        for item_id in ordered[:limit]
    ]
