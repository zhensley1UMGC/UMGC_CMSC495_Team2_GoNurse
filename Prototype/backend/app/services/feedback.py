"""Read-only aggregation for offline recommendation feedback."""

import logging

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import database as db

logger = logging.getLogger("gonurse")
RATINGS = ("helpful", "not_helpful", "declined")


class UnexpectedFeedbackRatingError(RuntimeError):
    """Signal that stored feedback contains an unsupported category."""


def feedback_summary(session: Session) -> dict[str, int]:
    """Count every stored feedback submission by supported rating."""
    counts = dict.fromkeys(RATINGS, 0)
    statement = select(db.Feedback.rating, func.count()).group_by(db.Feedback.rating)
    for rating, count in session.execute(statement):
        if rating not in counts:
            logger.error("Feedback aggregation failed: unsupported stored rating.")
            raise UnexpectedFeedbackRatingError()
        counts[rating] = count
    return counts
