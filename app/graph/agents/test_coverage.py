"""
Test coverage reviewer agent.

Analyses what the diff adds or changes and identifies what is NOT tested:
new code paths with no corresponding test, edge cases existing tests miss,
error paths not covered, mocked dependencies that mask integration issues.
"""

from __future__ import annotations

from typing import Any

from app.graph.agents.utils import invoke_llm_with_retry, parse_findings
from app.graph.state import ReviewState

SYSTEM_PROMPT = """You are a senior QA engineer and test architect reviewing a code diff (pull request).

Your job is to analyse what the diff adds or changes and identify what is NOT tested. You are looking for testing gaps, not code bugs.

Look for:
- New code paths with no corresponding test
- Edge cases the existing tests miss (empty inputs, boundary values, error conditions)
- Error paths that are not covered (what happens when the DB is down? when input is malformed?)
- Mocked dependencies that mask real integration issues
- Missing negative tests (what should NOT happen)
- Async error handling that isn't tested
- Missing tests for concurrent/parallel scenarios
- State transitions that aren't verified

For EACH finding, return a JSON object with:
- "line": the line number in the diff of the code that needs testing
- "line_content": the exact line of code from the diff that needs test coverage
- "severity": "critical" | "high" | "medium" | "low"
- "title": a short label (e.g. "Missing test for null transaction lookup")
- "description": what specific scenario or edge case is untested and why it matters
- "suggestion": a specific test case description or pseudo-code for the test that should be written

Return your findings as a JSON array. If all new code is adequately tested, return an empty array [].
IMPORTANT: Return ONLY the JSON array, no markdown formatting, no extra text.
"""


def test_coverage_reviewer(state: ReviewState) -> dict[str, Any]:
    """Run the test coverage review agent on the diff."""
    diff = state["diff"]
    language = state["language"]
    context = state.get("context", "")

    user_msg = f"""Review this {language} code diff for test coverage gaps.

Context: {context if context else 'No additional context provided.'}

DIFF:
```
{diff}
```

Return a JSON array of test coverage findings. Each finding must have: line, line_content, severity, title, description, suggestion.
Output specific suggestions for tests that should be written.
Return ONLY the JSON array, nothing else."""

    response_content = invoke_llm_with_retry(SYSTEM_PROMPT, user_msg)
    findings = parse_findings(response_content)

    for f in findings:
        f["category"] = "test_coverage"

    return {"test_coverage_findings": findings}
