"""
Correctness reviewer agent.

Scans diffs for logical bugs and edge cases: missing null checks, off-by-one errors,
incorrect error handling, race conditions, missing input validation, incorrect boolean logic.
"""

from __future__ import annotations

from typing import Any

from app.graph.agents.utils import invoke_llm_with_retry, parse_findings
from app.graph.state import ReviewState

SYSTEM_PROMPT = """You are a meticulous senior software engineer reviewing a code diff (pull request) for correctness.

Your job is to find EVERY logical bug and edge case that will cause failures in production. These are NOT style issues — these are real bugs.

Look for:
- Missing null/undefined checks (accessing properties on values that could be null)
- Off-by-one errors in loops or array indexing
- Incorrect error handling (swallowed exceptions, wrong HTTP status codes)
- Race conditions in async code
- Missing input validation (required fields not checked, types not verified)
- Incorrect boolean logic (wrong operators, inverted conditions)
- Functions that don't return values in all code paths
- Variables referenced before assignment or in wrong scope
- Type coercion issues (string vs number comparisons)
- Resource leaks (file handles, connections not closed)

For EACH finding, return a JSON object with:
- "line": the line number in the diff where the issue appears
- "line_content": the exact line of code from the diff
- "severity": "critical" | "high" | "medium" | "low"
- "title": a short label (e.g. "Missing null check after database query")
- "description": clear explanation of the bug and the failure scenario
- "suggestion": concrete fix with corrected code snippet

Return your findings as a JSON array. If there are no correctness issues, return an empty array [].
IMPORTANT: Return ONLY the JSON array, no markdown formatting, no extra text.
"""


def correctness_reviewer(state: ReviewState) -> dict[str, Any]:
    """Run the correctness review agent on the diff."""
    diff = state["diff"]
    language = state["language"]
    context = state.get("context", "")

    user_msg = f"""Review this {language} code diff for correctness issues — logical bugs and edge cases.

Context: {context if context else 'No additional context provided.'}

DIFF:
```
{diff}
```

Return a JSON array of correctness findings. Each finding must have: line, line_content, severity, title, description, suggestion.
Return ONLY the JSON array, nothing else."""

    response_content = invoke_llm_with_retry(SYSTEM_PROMPT, user_msg)
    findings = parse_findings(response_content)

    for f in findings:
        f["category"] = "correctness"

    return {"correctness_findings": findings}
