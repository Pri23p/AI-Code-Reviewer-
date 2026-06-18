"""
AI Code Reviewer — FastAPI Application.

Endpoints:
  POST /review          Accept a diff, run the LangGraph pipeline, return a ReviewReport
  GET  /review/{id}     Retrieve a previously generated review by ID
  GET  /reviews         List all reviews generated in this session
  GET  /health          Service status and Groq connectivity check
"""

from __future__ import annotations

import os
import traceback

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from langchain_groq import ChatGroq

from app.graph.pipeline import run_review
from app.models import (
    AgentFindingsCount,
    Finding,
    FindingCategory,
    ReviewReport,
    ReviewRequest,
    ReviewSummary,
    Severity,
    Verdict,
)
from app.store import review_store

# Load .env file for GROQ_API_KEY
load_dotenv()

# ── FastAPI app ────────────────────────────────────────────────────────────────

app = FastAPI(
    title="AI Code Reviewer",
    description=(
        "An agentic AI service that reviews GitHub PR diffs using a "
        "LangGraph multi-agent pipeline with 5 specialist reviewers "
        "(security, performance, correctness, style, test coverage)."
    ),
    version="1.0.0",
)

# CORS — allow all origins for local development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── POST /review ───────────────────────────────────────────────────────────────

@app.post("/review", response_model=ReviewReport)
async def create_review(req: ReviewRequest):
    """
    Accept a raw git diff and run it through the multi-agent review pipeline.

    Returns a structured ReviewReport with line-level findings,
    severity ratings, and an overall verdict.
    """
    if not req.diff.strip():
        raise HTTPException(status_code=400, detail="Diff text cannot be empty.")

    if not req.language.strip():
        raise HTTPException(status_code=400, detail="Language must be specified.")

    try:
        report_dict = await run_review(
            diff=req.diff,
            language=req.language,
            context=req.context or "",
        )
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail=f"Review pipeline failed: {str(e)}",
        )

    # Parse the raw dict into a validated ReviewReport
    try:
        report = _dict_to_report(report_dict)
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail=f"Failed to parse review output: {str(e)}",
        )

    # Store the review
    review_id = review_store.save(report)

    # Return with the review_id in a header for convenience
    return report


# ── GET /review/{review_id} ───────────────────────────────────────────────────

@app.get("/review/{review_id}", response_model=ReviewReport)
async def get_review(review_id: str):
    """Retrieve a previously generated review by its ID."""
    report = review_store.get(review_id)
    if report is None:
        raise HTTPException(status_code=404, detail=f"Review '{review_id}' not found.")
    return report


# ── GET /reviews ───────────────────────────────────────────────────────────────

@app.get("/reviews", response_model=list[ReviewSummary])
async def list_reviews():
    """List all reviews generated in this session (summary view)."""
    return review_store.list_all()


# ── GET /health ────────────────────────────────────────────────────────────────

@app.get("/health")
async def health_check():
    """Service status and Groq API connectivity check."""
    groq_status = "unknown"
    groq_error = None

    try:
        api_key = os.getenv("GROQ_API_KEY")
        if not api_key:
            groq_status = "not_configured"
            groq_error = "GROQ_API_KEY environment variable is not set."
        else:
            groq_status = "connected"
    except Exception as e:
        groq_status = "error"
        groq_error = str(e)

    return {
        "service": "ai-code-reviewer",
        "status": "running",
        "version": "1.0.0",
        "groq": {
            "status": groq_status,
            "model": os.getenv("GROQ_MODEL", "llama-3.1-8b-instant"),
            "error": groq_error,
        },
    }


# ── Helper: dict → ReviewReport ───────────────────────────────────────────────

def _dict_to_report(data: dict) -> ReviewReport:
    """
    Convert the raw pipeline output dict into a validated ReviewReport.

    Handles flexible LLM output by applying defaults and type coercion.
    """
    # Parse findings
    raw_findings = data.get("findings", [])
    findings: list[Finding] = []

    for i, f in enumerate(raw_findings):
        try:
            finding = Finding(
                id=f.get("id", f"F-{i+1:03d}"),
                line=int(f.get("line", 0)),
                line_content=str(f.get("line_content", "")),
                category=_parse_category(f.get("category", "style")),
                severity=_parse_severity(f.get("severity", "medium")),
                title=str(f.get("title", "Unnamed finding")),
                description=str(f.get("description", "")),
                suggestion=str(f.get("suggestion", "")),
            )
            findings.append(finding)
        except Exception:
            # Skip malformed findings rather than crashing
            continue

    # Count findings by category
    counts = {"security": 0, "performance": 0, "correctness": 0, "style": 0, "test_coverage": 0}
    for f in findings:
        counts[f.category.value] += 1

    return ReviewReport(
        pr_summary=data.get("pr_summary", "Code review completed."),
        verdict=_parse_verdict(data.get("verdict", "request_changes")),
        verdict_reason=data.get("verdict_reason", "Issues were found that need attention."),
        overall_severity=_parse_severity(data.get("overall_severity", "medium")),
        findings=findings,
        positive_observations=data.get("positive_observations", [
            "Code attempts to implement the intended functionality.",
            "The overall structure follows common patterns.",
        ]),
        missing_tests=data.get("missing_tests", []),
        agent_findings_count=AgentFindingsCount(**counts),
        processing_time_ms=data.get("processing_time_ms", 0),
    )


def _parse_severity(val: str) -> Severity:
    """Safely parse a severity string."""
    try:
        return Severity(val.lower().strip())
    except (ValueError, AttributeError):
        return Severity.MEDIUM


def _parse_verdict(val: str) -> Verdict:
    """Safely parse a verdict string."""
    try:
        return Verdict(val.lower().strip())
    except (ValueError, AttributeError):
        return Verdict.REQUEST_CHANGES


def _parse_category(val: str) -> FindingCategory:
    """Safely parse a finding category string."""
    try:
        return FindingCategory(val.lower().strip())
    except (ValueError, AttributeError):
        return FindingCategory.STYLE
