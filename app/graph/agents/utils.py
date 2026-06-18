"""
Shared utilities for reviewer agents.

Provides LLM invocation with retry/backoff for Groq rate limits,
and common JSON parsing logic.
"""

from __future__ import annotations

import json
import os
import random
import threading
import time
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_groq import ChatGroq


# Global lock to serialize LLM requests and avoid concurrent rate limit (429) errors on Groq
_llm_lock = threading.Lock()


def get_llm() -> ChatGroq:
    """Create a ChatGroq LLM instance from environment config."""
    model_name = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
    # Redirect decommissioned models to their active, supported successors on Groq
    if model_name in ["llama3-70b-8192", "llama-3.1-70b-versatile"]:
        model_name = "llama-3.3-70b-versatile"
    elif model_name in ["llama3-8b-8192"]:
        model_name = "llama-3.1-8b-instant"

    return ChatGroq(
        model=model_name,
        temperature=0,
        api_key=os.getenv("GROQ_API_KEY"),
    )


def invoke_llm_with_retry(
    system_prompt: str,
    user_msg: str,
    max_retries: int = 5,
    initial_delay: float = 2.0,
) -> str:
    """
    Invoke the Groq LLM with automatic retry on rate limit (429) or transient errors.

    Uses a global thread lock to serialize requests, and exponential backoff on failure.
    Returns the LLM response content string.
    """
    llm = get_llm()
    delay = initial_delay

    for attempt in range(max_retries):
        # Acquire the lock to ensure serial execution of API calls
        with _llm_lock:
            try:
                response = llm.invoke([
                    SystemMessage(content=system_prompt),
                    HumanMessage(content=user_msg),
                ])
                return response.content
            except Exception as e:
                error_class = e.__class__.__name__
                error_str = str(e).lower()

                is_retryable = (
                    "429" in error_str
                    or "rate" in error_str
                    or "connection" in error_str
                    or "connect" in error_str
                    or "timeout" in error_str
                    or "500" in error_str
                    or "502" in error_str
                    or "503" in error_str
                    or "504" in error_str
                    or "apiconnectionerror" in error_class.lower()
                    or "apitimeouterror" in error_class.lower()
                    or "apistatuserror" in error_class.lower()
                )

                if not is_retryable or attempt == max_retries - 1:
                    raise

        # If the error is retryable, we sleep outside of the lock and then retry
        jitter = random.uniform(0.5, 2.0)
        total_delay = delay + jitter
        print(f"    [TRANSIENT ERROR] Attempt {attempt + 1}/{max_retries}, waiting {total_delay:.1f}s (including {jitter:.1f}s jitter)...")
        time.sleep(total_delay)
        delay *= 1.2  # Shorter exponential backoff multiplier

    return ""


def parse_findings(content: str) -> list[dict[str, Any]]:
    """Parse LLM response into a list of finding dicts."""
    text = content.strip()

    # Strip markdown code fences if present
    if text.startswith("```"):
        lines = text.split("\n")
        lines = [l for l in lines if not l.strip().startswith("```")]
        text = "\n".join(lines)

    try:
        parsed = json.loads(text)
        if isinstance(parsed, list):
            return parsed
        return []
    except json.JSONDecodeError:
        # Try to extract JSON array from the text
        start = text.find("[")
        end = text.rfind("]")
        if start != -1 and end != -1:
            try:
                return json.loads(text[start:end + 1])
            except json.JSONDecodeError:
                return []
        return []
