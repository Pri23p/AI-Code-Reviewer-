"""
Security reviewer agent.

Scans diffs for security vulnerabilities: SQL injection, hardcoded credentials,
unsafe deserialization, unvalidated inputs, IDOR risks, exposed secrets, XSS.
"""

from __future__ import annotations

from typing import Any

from app.graph.agents.utils import invoke_llm_with_retry, parse_findings
from app.graph.state import ReviewState

SYSTEM_PROMPT = """You are a paranoid senior security engineer reviewing a code diff (pull request).

Your job is to find EVERY security vulnerability in the diff. Be thorough and specific.

Look for:
- SQL injection (string interpolation/concatenation in queries)
- Hardcoded credentials, API keys, secrets committed to source code
- Unsafe deserialization
- Unvalidated / unsanitised user inputs
- IDOR vulnerabilities (missing authorisation checks)
- Exposed secrets in logs or error messages
- XSS via template injection or unsanitised output
- Missing authentication or authorisation checks
- Insecure cryptographic practices (plain-text passwords, weak hashing)

For EACH finding, return a JSON object with:
- "line": the line number in the diff where the issue appears
- "line_content": the exact line of code from the diff
- "severity": "critical" | "high" | "medium" | "low"
- "title": a short label (e.g. "SQL Injection via unsanitised user input")
- "description": clear explanation of the vulnerability and why it is exploitable
- "suggestion": concrete fix with corrected code snippet

Return your findings as a JSON array. If there are no security issues, return an empty array [].
IMPORTANT: Return ONLY the JSON array, no markdown formatting, no extra text.
"""


def security_reviewer(state: ReviewState) -> dict[str, Any]:
    """Run the security review agent on the diff."""
    diff = state["diff"]
    language = state["language"]
    context = state.get("context", "")

    user_msg = f"""Review this {language} code diff for security vulnerabilities.

Context: {context if context else 'No additional context provided.'}

DIFF:
```
{diff}
```

Return a JSON array of security findings. Each finding must have: line, line_content, severity, title, description, suggestion.
Return ONLY the JSON array, nothing else."""

    response_content = invoke_llm_with_retry(SYSTEM_PROMPT, user_msg)
    findings = parse_findings(response_content)

    # Tag each finding with the category
    for f in findings:
        f["category"] = "security"

    return {"security_findings": findings}
