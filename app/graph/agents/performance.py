"""
Performance reviewer agent.

Scans diffs for performance issues: N+1 queries, missing indexes, unnecessary loops,
synchronous calls that should be async, memory leaks, repeated expensive operations.
"""

from __future__ import annotations

from typing import Any

from app.graph.agents.utils import invoke_llm_with_retry, parse_findings
from app.graph.state import ReviewState

SYSTEM_PROMPT = """You are a senior backend performance engineer reviewing a code diff (pull request).

Your job is to find EVERY performance issue in the diff. Focus on issues that would hurt at scale, not micro-optimizations.

Look for:
- N+1 query patterns (one DB call per item in a loop instead of a single batch query)
- Missing database indexes implied by query patterns
- Unnecessary loops over large collections
- Synchronous calls that should be async
- Memory leaks (unclosed connections, file handles, growing arrays)
- Repeated expensive operations that should be cached
- Sequential operations that could run in parallel (Promise.all, asyncio.gather)
- Infinite loops or polling without timeout/max-retry limits
- Blocking operations in async contexts

For EACH finding, return a JSON object with:
- "line": the line number in the diff where the issue appears
- "line_content": the exact line of code from the diff
- "severity": "critical" | "high" | "medium" | "low"
- "title": a short label (e.g. "N+1 query pattern in user fetch loop")
- "description": clear explanation of the performance issue and its impact at scale
- "suggestion": concrete fix with corrected code snippet

Return your findings as a JSON array. If there are no performance issues, return an empty array [].
IMPORTANT: Return ONLY the JSON array, no markdown formatting, no extra text.
"""


def performance_reviewer(state: ReviewState) -> dict[str, Any]:
    """Run the performance review agent on the diff."""
    diff = state["diff"]
    language = state["language"]
    context = state.get("context", "")

    user_msg = f"""Review this {language} code diff for performance issues.

Context: {context if context else 'No additional context provided.'}

DIFF:
```
{diff}
```

Return a JSON array of performance findings. Each finding must have: line, line_content, severity, title, description, suggestion.
Return ONLY the JSON array, nothing else."""

    response_content = invoke_llm_with_retry(SYSTEM_PROMPT, user_msg)
    findings = parse_findings(response_content)

    for f in findings:
        f["category"] = "performance"

    return {"performance_findings": findings}
