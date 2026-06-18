"""
Pydantic models for the AI Code Reviewer.

Defines the ReviewReport output schema (the API contract),
the ReviewRequest input schema, and all supporting types.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


# ── Enums ──────────────────────────────────────────────────────────────────────

class Verdict(str, Enum):
    APPROVE = "approve"
    REQUEST_CHANGES = "request_changes"
    NEEDS_DISCUSSION = "needs_discussion"


class Severity(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    CLEAN = "clean"


class FindingCategory(str, Enum):
    SECURITY = "security"
    PERFORMANCE = "performance"
    CORRECTNESS = "correctness"
    STYLE = "style"
    TEST_COVERAGE = "test_coverage"


# ── Core Schemas ───────────────────────────────────────────────────────────────

class Finding(BaseModel):
    """A single code-review finding tied to a specific line."""
    id: str = Field(..., description="Finding ID, e.g. F-001")
    line: int = Field(..., description="Line number in the diff")
    line_content: str = Field(..., description="Exact line of code from the diff")
    category: FindingCategory
    severity: Severity
    title: str = Field(..., description="Short label, e.g. 'SQL Injection via unsanitised user input'")
    description: str = Field(..., description="Clear explanation of the issue and why it matters")
    suggestion: str = Field(..., description="Concrete fix, ideally with a corrected code snippet")


class AgentFindingsCount(BaseModel):
    """Per-category count of findings produced by each specialist agent."""
    security: int = 0
    performance: int = 0
    correctness: int = 0
    style: int = 0
    test_coverage: int = 0


class ReviewReport(BaseModel):
    """
    The full structured review report — this is the API contract.
    Every review endpoint returns exactly this shape.
    """
    pr_summary: str = Field(..., description="One sentence describing what the PR does")
    verdict: Verdict
    verdict_reason: str = Field(..., description="One sentence explaining the verdict")
    overall_severity: Severity
    findings: list[Finding] = Field(default_factory=list)
    positive_observations: list[str] = Field(
        default_factory=list,
        description="Things the PR does well (at least 2)",
    )
    missing_tests: list[str] = Field(
        default_factory=list,
        description="Specific test cases that should be added",
    )
    agent_findings_count: AgentFindingsCount = Field(default_factory=AgentFindingsCount)
    processing_time_ms: int = Field(0, description="Wall-clock processing time in milliseconds")


# ── API Request / Response helpers ─────────────────────────────────────────────

class ReviewRequest(BaseModel):
    """Input payload for POST /review."""
    diff: str = Field(..., description="Raw text output of git diff for a PR")
    language: str = Field(..., description="Primary language (python, javascript, typescript, etc.)")
    context: Optional[str] = Field(
        None,
        description="Optional sentence about what this PR is supposed to do",
    )


class ReviewSummary(BaseModel):
    """Lightweight summary returned by GET /reviews."""
    review_id: str
    pr_summary: str
    verdict: Verdict
    overall_severity: Severity
    created_at: datetime
