"""
run_reviews.py -- Review automation script.

Reads each diff .txt file from the /diffs folder, POSTs it to the
POST /review endpoint, and saves each ReviewReport JSON response
to the /reviews folder.

Usage:
    1. Start the server:  uvicorn app.main:app --reload
    2. Run this script:   python run_reviews.py
"""

import json
import os
import sys
import time

import httpx

# -- Configuration ----------------------------------------------------------

BASE_URL = os.getenv("REVIEW_API_URL", "http://127.0.0.1:8000")
DIFFS_DIR = os.path.join(os.path.dirname(__file__), "diffs")
REVIEWS_DIR = os.path.join(os.path.dirname(__file__), "reviews")

# Mapping of diff file names -> (language, context)
DIFF_CONFIG = {
    "diff1_python.txt": {
        "language": "python",
        "context": "PR adds a refund endpoint and modifies transaction query logic in a payment processing service.",
    },
    "diff2_javascript.txt": {
        "language": "javascript",
        "context": "PR adds a bulk user fetch endpoint and updates the password reset logic in a Node.js/Express controller.",
    },
    "diff3_typescript.txt": {
        "language": "typescript",
        "context": "PR adds order cancellation logic and a status polling mechanism in a TypeScript order processing service.",
    },
}


def main():
    """Read all diffs and POST them to the review API."""
    # Ensure reviews directory exists
    os.makedirs(REVIEWS_DIR, exist_ok=True)

    # Check if server is reachable
    print(f"[*] Connecting to API at {BASE_URL}...")
    try:
        health = httpx.get(f"{BASE_URL}/health", timeout=10)
        health_data = health.json()
        print(f"[OK] Server is {health_data.get('status', 'unknown')}")
        print(f"     Groq: {health_data.get('groq', {}).get('status', 'unknown')}")
        print()
    except httpx.ConnectError:
        print("[ERROR] Could not connect to the API server.")
        print(f"        Make sure the server is running: uvicorn app.main:app --reload")
        sys.exit(1)

    # Process each diff
    diff_files = sorted(
        [f for f in os.listdir(DIFFS_DIR) if f.endswith(".txt")]
    )

    if not diff_files:
        print(f"[ERROR] No .txt files found in {DIFFS_DIR}/")
        sys.exit(1)

    print(f"[*] Found {len(diff_files)} diff file(s) to review:\n")

    for diff_file in diff_files:
        config = DIFF_CONFIG.get(diff_file, {"language": "unknown", "context": ""})
        diff_path = os.path.join(DIFFS_DIR, diff_file)

        # Determine output file name: diff1_python.txt -> diff1_review.json
        base_name = diff_file.replace(".txt", "").replace("_python", "").replace("_javascript", "").replace("_typescript", "")
        output_file = f"{base_name}_review.json"
        output_path = os.path.join(REVIEWS_DIR, output_file)

        print(f"{'=' * 50}")
        print(f"[REVIEW] {diff_file}")
        print(f"  Language:  {config['language']}")
        print(f"  Context:   {config['context'][:80]}...")
        print()

        # Read the diff
        with open(diff_path, "r", encoding="utf-8") as f:
            diff_text = f.read()

        # POST to the review endpoint
        payload = {
            "diff": diff_text,
            "language": config["language"],
            "context": config["context"],
        }

        print(f"  [SENDING] POST /review ...")
        start = time.time()

        try:
            response = httpx.post(
                f"{BASE_URL}/review",
                json=payload,
                timeout=300,  # LLM calls can take a while, especially with serialization and retries
            )
            elapsed = time.time() - start

            if response.status_code == 200:
                review = response.json()

                # Save the review JSON
                with open(output_path, "w", encoding="utf-8") as f:
                    json.dump(review, f, indent=2, ensure_ascii=False)

                # Print summary
                n_findings = len(review.get("findings", []))
                verdict = review.get("verdict", "unknown")
                severity = review.get("overall_severity", "unknown")

                print(f"  [DONE] Review complete in {elapsed:.1f}s")
                print(f"  [RESULT] Verdict: {verdict} | Severity: {severity} | Findings: {n_findings}")
                print(f"  [SAVED] {output_path}")
            else:
                print(f"  [ERROR] API returned {response.status_code}: {response.text[:200]}")

        except httpx.ReadTimeout:
            print(f"  [TIMEOUT] Request timed out after 120s. The LLM may be slow.")
        except Exception as e:
            print(f"  [ERROR] {e}")

        print()

    # Final summary
    print(f"{'=' * 50}")
    print(f"[COMPLETE] All reviews done!")
    print(f"[OUTPUT] Review JSONs saved in: {REVIEWS_DIR}/")

    # List all reviews via GET /reviews
    try:
        reviews_resp = httpx.get(f"{BASE_URL}/reviews", timeout=10)
        if reviews_resp.status_code == 200:
            reviews_list = reviews_resp.json()
            print(f"\n[SESSION] Reviews ({len(reviews_list)}):")
            for r in reviews_list:
                print(f"  - {r['review_id'][:8]}... | {r['verdict']} | {r['overall_severity']} | {r['pr_summary'][:60]}")
    except Exception:
        pass


if __name__ == "__main__":
    main()
