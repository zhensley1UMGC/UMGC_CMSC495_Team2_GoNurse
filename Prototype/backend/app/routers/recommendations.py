
"""Recommendation generation and feedback endpoints."""

from collections.abc import Callable
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import database as db
from ..common import (
    OPPORTUNITY_FIELDS,
    audit,
    own_profile,
    owned_recommendation,
    public,
)
from ..identity import Actor, actor, require
from ..schemas import FeedbackInput, FeedbackSummaryOutput, RecommendationInput
from ..services.embedding_provider import (
    EmbeddingConfigurationError,
    EmbeddingUpstreamError,
    OpenAICompatibleEmbedder,
)
from ..services.feedback import feedback_summary
from ..services.hybrid_recommendations import rank_hybrid
from ..services.recommendations import rank

router = APIRouter(prefix="/api/v1")


def get_embedding_provider() -> Callable[[], OpenAICompatibleEmbedder]:
    """Return a factory so provider configuration is checked only when needed."""
    return OpenAICompatibleEmbedder


@router.post("/recommendations")
def generate(
    body: RecommendationInput,
    current: Actor = Depends(actor),
    session: Session = Depends(db.get_db),
    provider_factory: Callable[
        [], OpenAICompatibleEmbedder
    ] = Depends(get_embedding_provider),
):
    """Check opt-in, retrieve open listings, and persist hybrid-ranked results."""
    profile = own_profile(session, current)

    if not profile.recommendations_opt_in:
        raise HTTPException(
            403,
            "Enable recommendations before generating results.",
        )

    opportunities = session.scalars(
        select(db.Opportunity).where(db.Opportunity.status == "open")
    ).all()

    # Avoid requiring an embedding provider when no opportunities are eligible.
    eligible = rank(profile, opportunities, body.limit)

    if not eligible:
        ranked = []
    else:
        try:
            ranked = rank_hybrid(
                profile,
                opportunities,
                body.limit,
                provider_factory(),
            )
        except EmbeddingConfigurationError:
            raise HTTPException(
                503,
                "Recommendation embedding provider is not configured.",
            ) from None
        except EmbeddingUpstreamError:
            raise HTTPException(
                502,
                "Recommendation embedding service is unavailable.",
            ) from None

    generated_at = db.now()
    results = []

    # Save the result and audit event together; the engine only receives data.
    for position, (_, item, explanation) in enumerate(ranked, 1):
        snapshot = public(item, OPPORTUNITY_FIELDS)
        snapshot["updated_at"] = item.updated_at.isoformat()

        rec = db.Recommendation(
            id=str(uuid4()),
            owner_id=current[0],
            opportunity_snapshot=snapshot,
            rank=position,
            explanation=explanation,
            generated_at=generated_at,
        )

        session.add(rec)
        results.append(
            {
                "id": rec.id,
                "opportunity": snapshot,
                "rank": position,
                "explanation": explanation,
            }
        )

    audit(session, current, "recommendations.generated", current[0])
    session.commit()

    return {"items": results, "generated_at": generated_at}


@router.post(
    "/recommendations/{recommendation_id}/feedback",
    status_code=201,
)
def feedback(
    recommendation_id: UUID,
    body: FeedbackInput,
    current: Actor = Depends(actor),
    session: Session = Depends(db.get_db),
):
    """Record feedback for an owned result without changing future rankings."""
    owned_recommendation(session, current, recommendation_id)

    entry = db.Feedback(
        id=str(uuid4()),
        owner_id=current[0],
        recommendation_id=str(recommendation_id),
        rating=body.rating,
        comment=body.comment,
        created_at=db.now(),
    )

    session.add(entry)
    audit(session, current, "feedback.created", entry.id)
    session.commit()

    return public(
        entry,
        ("id", "recommendation_id", "rating", "comment", "created_at"),
    )


@router.get(
    "/admin/recommendation-feedback/summary",
    response_model=FeedbackSummaryOutput,
)
def recommendation_feedback_summary(
    current: Actor = Depends(actor),
    session: Session = Depends(db.get_db),
):
    """Return all-time feedback counts for offline administrator evaluation."""
    require(current, "admin")
    return feedback_summary(session)
