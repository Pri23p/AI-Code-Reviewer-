"""
LangGraph state schema for the review pipeline.

This TypedDict defines the data that flows through the graph.
Each specialist agent writes its findings to a dedicated key,
and the merger reads all of them to produce the final report.
"""

from __future__ import annotations

import operator
from typing import Annotated, Any, Optional

from typing_extensions import TypedDict


class ReviewState(TypedDict):
    """State that flows through the LangGraph review pipeline."""

    # ── Inputs (set once at the start) ─────────────────────────────────────
    diff: str                        # Raw diff text
    language: str                    # Primary language hint
    context: str                     # Optional PR description

    # ── Agent outputs (appended by each specialist) ────────────────────────
    # Each agent appends its findings as a list of dicts.
    # Using Annotated with operator.add so parallel agents can
    # each write to the same key and LangGraph merges via concatenation.
    security_findings: Annotated[list[dict[str, Any]], operator.add]
    performance_findings: Annotated[list[dict[str, Any]], operator.add]
    correctness_findings: Annotated[list[dict[str, Any]], operator.add]
    style_findings: Annotated[list[dict[str, Any]], operator.add]
    test_coverage_findings: Annotated[list[dict[str, Any]], operator.add]

    # ── Merger output ──────────────────────────────────────────────────────
    final_report: Optional[dict[str, Any]]
