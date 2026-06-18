"""
In-memory review storage.

Reviews are stored for the duration of the server session.
Each review gets a UUID and a creation timestamp.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from app.models import ReviewReport, ReviewSummary


class ReviewStore:
    """Thread-safe-ish in-memory store for ReviewReports."""

    def __init__(self) -> None:
        self._reviews: dict[str, dict] = {}  # review_id -> {report, created_at}

    def save(self, report: ReviewReport) -> str:
        """Persist a review and return its unique ID."""
        review_id = str(uuid.uuid4())
        self._reviews[review_id] = {
            "report": report,
            "created_at": datetime.now(timezone.utc),
        }
        return review_id

    def get(self, review_id: str) -> Optional[ReviewReport]:
        """Retrieve a review by ID, or None if not found."""
        entry = self._reviews.get(review_id)
        return entry["report"] if entry else None

    def list_all(self) -> list[ReviewSummary]:
        """Return lightweight summaries of every stored review."""
        summaries: list[ReviewSummary] = []
        for rid, entry in self._reviews.items():
            report: ReviewReport = entry["report"]
            summaries.append(
                ReviewSummary(
                    review_id=rid,
                    pr_summary=report.pr_summary,
                    verdict=report.verdict,
                    overall_severity=report.overall_severity,
                    created_at=entry["created_at"],
                )
            )
        return summaries


# Singleton instance used by the FastAPI app
review_store = ReviewStore()
