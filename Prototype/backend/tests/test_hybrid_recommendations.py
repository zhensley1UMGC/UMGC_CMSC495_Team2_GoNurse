
"""Tests for hybrid recommendation ranking."""

from types import SimpleNamespace

import pytest

from app.services.embedding_provider import EmbeddingUpstreamError
from app.services.hybrid_recommendations import (
    cosine_similarity,
    opportunity_text,
    profile_text,
    rank_hybrid,
)


class StubEmbedder:
    """Return controlled vectors without making an external API request."""

    def __init__(self, vectors):
        self.vectors = vectors
        self.received_texts = None

    def embed(self, texts):
        self.received_texts = texts
        return self.vectors


@pytest.fixture
def profile():
    return SimpleNamespace(
        skills=["ICU", "Patient Care"],
        interests=["Mentoring"],
        availability=["Weekdays"],
    )


@pytest.fixture
def opportunities():
    return [
        SimpleNamespace(
            id="opp-a",
            title="Alpha Nursing",
            description="Provide patient care and mentoring.",
            category="Clinical",
            required_skills=["ICU"],
            interests=["Mentoring"],
            availability=["Weekdays"],
        ),
        SimpleNamespace(
            id="opp-b",
            title="Beta Nursing",
            description="Support clinical education.",
            category="Education",
            required_skills=["ICU", "Patient Care"],
            interests=[],
            availability=["Weekdays"],
        ),
        SimpleNamespace(
            id="opp-c",
            title="Gamma Nursing",
            description="Coordinate patient services.",
            category="Clinical",
            required_skills=["Pediatrics"],
            interests=["Mentoring"],
            availability=["Weekdays"],
        ),
    ]


def test_profile_text_contains_only_expected_fields(profile):
    result = profile_text(profile)

    assert "Profile skills: icu, patient care" in result
    assert "Profile interests: mentoring" in result
    assert "Profile availability: weekdays" in result
    assert "id" not in result.casefold()


def test_opportunity_text_contains_expected_fields(opportunities):
    result = opportunity_text(opportunities[0])

    assert "Opportunity title: alpha nursing" in result
    assert "Opportunity description: provide patient care and mentoring." in result
    assert "Opportunity category: clinical" in result
    assert "Opportunity required skills: icu" in result
    assert "Opportunity interests: mentoring" in result
    assert "Opportunity availability: weekdays" in result
    assert "opp-a" not in result


def test_cosine_similarity_returns_expected_value():
    assert cosine_similarity([1.0, 0.0], [1.0, 0.0]) == pytest.approx(1.0)
    assert cosine_similarity([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)
    assert cosine_similarity([1.0, 0.0], [-1.0, 0.0]) == pytest.approx(-1.0)


def test_cosine_similarity_rejects_invalid_vectors():
    with pytest.raises(EmbeddingUpstreamError):
        cosine_similarity([1.0], [1.0, 2.0])

    with pytest.raises(EmbeddingUpstreamError):
        cosine_similarity([], [])

    with pytest.raises(EmbeddingUpstreamError):
        cosine_similarity([float("nan")], [1.0])


def test_hybrid_ranking_preserves_eligibility(profile, opportunities):
    embedder = StubEmbedder(
        [
            [1.0, 0.0],
            [1.0, 0.0],
            [0.0, 1.0],
        ]
    )

    results = rank_hybrid(profile, opportunities, 5, embedder)

    result_ids = [item.id for _, item, _ in results]

    assert result_ids == ["opp-a", "opp-b"]
    assert "opp-c" not in result_ids
    assert len(embedder.received_texts) == 3


def test_hybrid_ranking_returns_empty_without_calling_provider(
    profile,
    opportunities,
):
    profile.skills = ["Unmatched Skill"]
    embedder = StubEmbedder([])

    results = rank_hybrid(profile, opportunities, 5, embedder)

    assert results == []
    assert embedder.received_texts is None


def test_hybrid_ranking_respects_limit(profile, opportunities):
    embedder = StubEmbedder(
        [
            [1.0, 0.0],
            [1.0, 0.0],
            [1.0, 0.0],
        ]
    )

    results = rank_hybrid(profile, opportunities, 1, embedder)

    assert len(results) == 1
    assert results[0][1].id == "opp-a"


def test_hybrid_ranking_uses_stable_tie_breaking(profile):
    first = SimpleNamespace(
        id="opp-b",
        title="Same Title",
        description="First opportunity.",
        category="Clinical",
        required_skills=["ICU"],
        interests=[],
        availability=[],
    )
    second = SimpleNamespace(
        id="opp-a",
        title="Same Title",
        description="Second opportunity.",
        category="Clinical",
        required_skills=["ICU"],
        interests=[],
        availability=[],
    )

    embedder = StubEmbedder(
        [
            [1.0, 0.0],
            [1.0, 0.0],
            [1.0, 0.0],
        ]
    )

    results = rank_hybrid(profile, [first, second], 5, embedder)

    assert [item.id for _, item, _ in results] == ["opp-a", "opp-b"]


def test_hybrid_ranking_rejects_wrong_embedding_count(
    profile,
    opportunities,
):
    embedder = StubEmbedder([[1.0, 0.0]])

    with pytest.raises(EmbeddingUpstreamError):
        rank_hybrid(profile, opportunities, 5, embedder)


def test_hybrid_ranking_rejects_inconsistent_dimensions(
    profile,
    opportunities,
):
    embedder = StubEmbedder(
        [
            [1.0, 0.0],
            [1.0, 0.0],
            [1.0, 0.0, 0.0],
        ]
    )

    with pytest.raises(EmbeddingUpstreamError):
        rank_hybrid(profile, opportunities, 5, embedder)


def test_hybrid_explanation_mentions_ranking_method(
    profile,
    opportunities,
):
    embedder = StubEmbedder(
        [
            [1.0, 0.0],
            [1.0, 0.0],
            [1.0, 0.0],
        ]
    )

    results = rank_hybrid(profile, opportunities, 5, embedder)

    assert results
    assert "deterministic and semantic relevance" in results[0][2]
