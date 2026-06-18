"""
Merger node for the LangGraph review pipeline.

Collects findings from all 5 specialist agents, deduplicates overlapping
comments, assigns sequential IDs, determines overall severity and verdict,
and produces the final ReviewReport.
"""

from __future__ import annotations

import json
from typing import Any

from app.graph.agents.utils import invoke_llm_with_retry
from app.graph.state import ReviewState


MERGE_SYSTEM_PROMPT = """You are a senior engineering lead consolidating code review findings from 5 specialist reviewers.

You will receive findings from: security, performance, correctness, style, and test_coverage reviewers.

Your job:
1. DEDUPLICATE: If two reviewers flagged the same issue on the same line, keep the most detailed version and drop the duplicate.
2. PR SUMMARY: Write ONE sentence describing what this PR does.
3. POSITIVE OBSERVATIONS: List at least 2 things the PR does well (be genuine, not generic).
4. MISSING TESTS: List specific test cases that should be added.
5. VERDICT: Based on the findings, determine:
   - "approve" if no critical or high severity issues
   - "request_changes" if there are critical or high severity issues
   - "needs_discussion" if the issues are ambiguous or architectural
6. VERDICT REASON: ONE sentence explaining why.
7. OVERALL SEVERITY: The highest severity level found across all findings.

Return a JSON object with these fields:
{
  "pr_summary": "...",
  "verdict": "approve" | "request_changes" | "needs_discussion",
  "verdict_reason": "...",
  "overall_severity": "critical" | "high" | "medium" | "low" | "clean",
  "deduplicated_finding_indices": [list of indices to KEEP from the combined findings],
  "positive_observations": ["...", "..."],
  "missing_tests": ["...", "..."]
}

IMPORTANT: Return ONLY the JSON object, no markdown formatting, no extra text.
"""


def merger(state: ReviewState) -> dict[str, Any]:
    """
    Merge findings from all 5 specialist agents into a final ReviewReport.

    Uses the LLM to deduplicate and produce the summary/verdict,
    then constructs the final report dict.
    """
    # Collect all findings from state
    all_findings: list[dict[str, Any]] = []
    category_counts = {
        "security": 0,
        "performance": 0,
        "correctness": 0,
        "style": 0,
        "test_coverage": 0,
    }

    for category in category_counts:
        key = f"{category}_findings"
        findings = state.get(key, [])
        category_counts[category] = len(findings)
        all_findings.extend(findings)

    # If no findings at all, return a clean report
    if not all_findings:
        return {
            "final_report": {
                "pr_summary": "This PR makes code changes with no detected issues.",
                "verdict": "approve",
                "verdict_reason": "No issues were detected by any reviewer agent.",
                "overall_severity": "clean",
                "findings": [],
                "positive_observations": [
                    "Code appears to be clean and well-structured.",
                    "No security, performance, or correctness issues detected.",
                ],
                "missing_tests": [],
                "agent_findings_count": category_counts,
                "processing_time_ms": 0,
            }
        }

    # Format findings for the LLM
    findings_text = json.dumps(all_findings, indent=2)
    diff_excerpt = state["diff"][:2000]  # First 2000 chars for context

    user_msg = f"""Here are the combined findings from 5 specialist code reviewers analyzing a PR diff.

DIFF EXCERPT (first 2000 chars):
```
{diff_excerpt}
```

COMBINED FINDINGS ({len(all_findings)} total):
{findings_text}

Deduplicate overlapping findings, then produce the summary JSON object.
Return ONLY the JSON object."""

    response_content = invoke_llm_with_retry(MERGE_SYSTEM_PROMPT, user_msg)

    merge_result = _parse_merge_result(response_content)

    # Determine which findings to keep (if LLM provided dedup indices)
    kept_indices = merge_result.get("deduplicated_finding_indices")
    if kept_indices and isinstance(kept_indices, list):
        # Keep only the specified findings
        deduped = []
        for idx in kept_indices:
            if isinstance(idx, int) and 0 <= idx < len(all_findings):
                deduped.append(all_findings[idx])
        if deduped:
            all_findings = deduped

    # Programmatic deduplication as a robust post-processing step
    prog_deduped = []
    severity_order_map = {"critical": 0, "high": 1, "medium": 2, "low": 3, "clean": 4}
    
    # Sort findings so that more critical and detailed ones are processed first
    sorted_findings = sorted(
        all_findings,
        key=lambda x: (
            x.get("line", 0),
            severity_order_map.get(str(x.get("severity", "low")).lower(), 3),
            -len(str(x.get("description", "")))
        )
    )
    
    for f in sorted_findings:
        line = f.get("line")
        category = f.get("category")
        title = str(f.get("title", "")).lower()
        
        is_dup = False
        for existing in prog_deduped:
            if existing.get("line") == line:
                if existing.get("category") == category:
                    is_dup = True
                    break
                # Check for semantic title similarity (sharing keywords)
                existing_words = set(str(existing.get("title", "")).lower().split())
                current_words = set(title.split())
                shared_words = existing_words.intersection(current_words)
                # Ignore common short words
                shared_keywords = {w for w in shared_words if len(w) > 3 and w not in {"with", "that", "this", "from", "after", "error"}}
                if shared_keywords:
                    is_dup = True
                    break
                    
        if not is_dup:
            prog_deduped.append(f)
            
    all_findings = sorted(prog_deduped, key=lambda x: x.get("line", 0))

    # Assign sequential IDs: F-001, F-002, ...
    for i, finding in enumerate(all_findings, 1):
        finding["id"] = f"F-{i:03d}"

    # Recount after dedup
    deduped_counts = {
        "security": 0,
        "performance": 0,
        "correctness": 0,
        "style": 0,
        "test_coverage": 0,
    }
    for f in all_findings:
        cat = f.get("category", "style")
        if cat in deduped_counts:
            deduped_counts[cat] += 1

    # Determine overall severity from findings
    severity_order = ["critical", "high", "medium", "low", "clean"]
    overall_severity = merge_result.get("overall_severity", "clean")
    if overall_severity not in severity_order:
        # Compute from findings
        found_severities = [f.get("severity", "low") for f in all_findings]
        for sev in severity_order:
            if sev in found_severities:
                overall_severity = sev
                break

    # Build the final report
    final_report = {
        "pr_summary": merge_result.get("pr_summary", "Code review completed."),
        "verdict": merge_result.get("verdict", "request_changes"),
        "verdict_reason": merge_result.get("verdict_reason", "Issues were found that need attention."),
        "overall_severity": overall_severity,
        "findings": all_findings,
        "positive_observations": merge_result.get("positive_observations", [
            "Code attempts to implement the intended functionality.",
            "The overall structure follows common patterns.",
        ]),
        "missing_tests": merge_result.get("missing_tests", []),
        "agent_findings_count": deduped_counts,
        "processing_time_ms": 0,  # Will be set by the pipeline
    }

    return {"final_report": final_report}


def _parse_merge_result(content: str) -> dict[str, Any]:
    """Parse the merger LLM response into a dict."""
    text = content.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        lines = [l for l in lines if not l.strip().startswith("```")]
        text = "\n".join(lines)

    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
        return {}
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1:
            try:
                return json.loads(text[start:end + 1])
            except json.JSONDecodeError:
                return {}
        return {}
