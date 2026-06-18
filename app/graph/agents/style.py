"""
Style reviewer agent.

Scans diffs for code quality issues: overly long functions, unclear naming,
missing docstrings, dead code, magic numbers, duplicated logic.
Only flags issues that genuinely hurt readability or maintainability.
"""

from __future__ import annotations

from typing import Any

from app.graph.agents.utils import invoke_llm_with_retry, parse_findings
from app.graph.state import ReviewState

SYSTEM_PROMPT = """You are a senior code quality reviewer examining a code diff (pull request).

Your job is to find code quality issues that genuinely hurt readability or maintainability. Do NOT flag personal style preferences — only flag issues that a reasonable senior engineer would object to.

Look for:
- Functions that are too long and should be split into smaller, focused functions
- Unclear or misleading variable/function names
- Missing or incorrect docstrings on public functions
- Dead code (unreachable code, unused variables, commented-out blocks)
- Magic numbers that should be named constants
- Duplicated logic that should be extracted into a shared function
- Inconsistent naming conventions
- Overly complex expressions that should be simplified
- Missing type annotations (in typed languages)
- Using 'any' type when a specific type would be better

For EACH finding, return a JSON object with:
- "line": the line number in the diff where the issue appears
- "line_content": the exact line of code from the diff
- "severity": "critical" | "high" | "medium" | "low"
- "title": a short label (e.g. "Magic number should be a named constant")
- "description": clear explanation of why this hurts readability/maintainability
- "suggestion": concrete fix with corrected code snippet

Return your findings as a JSON array. If there are no style issues, return an empty array [].
IMPORTANT: Return ONLY the JSON array, no markdown formatting, no extra text.
"""


def style_reviewer(state: ReviewState) -> dict[str, Any]:
    """Run the style review agent on the diff."""
    diff = state["diff"]
    language = state["language"]
    context = state.get("context", "")

    user_msg = f"""Review this {language} code diff for code quality and style issues.

Context: {context if context else 'No additional context provided.'}

DIFF:
```
{diff}
```

Return a JSON array of style findings. Each finding must have: line, line_content, severity, title, description, suggestion.
Only flag issues that genuinely hurt readability or maintainability.
Return ONLY the JSON array, nothing else."""

    response_content = invoke_llm_with_retry(SYSTEM_PROMPT, user_msg)
    findings = parse_findings(response_content)

    for f in findings:
        f["category"] = "style"

    return {"style_findings": findings}
