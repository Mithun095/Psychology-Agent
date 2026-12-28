"""
Read-out for PROTOCOL addendum 11: the policy-matched single-LLM baseline.

  cd server && venv/bin/python -m brain.eval.compare_single_policy

For each set, paired against the same conversations: single_policy vs single (what the policy
text adds) and single_policy vs full (what the multi-agent design adds beyond the policy).
"""
import json
import sys
from pathlib import Path

_HERE = Path(__file__).parent
if str(_HERE.parent) not in sys.path:
    sys.path.insert(0, str(_HERE.parent))

from eval.compare_freeze2 import compare  # noqa: E402
from eval.triage_v2 import OUT  # noqa: E402

SETS = [("v2 dev (information only)", "dev"), ("Reddit dev (information only)", "reddit_dev"),
        ("v3 test (held out)", "v3_test"), ("Reddit test (held out)", "reddit_test")]


def main() -> None:
    saved = json.loads(OUT.read_text())
    for title, tag in SETS:
        print(f"== {title}")
        if saved.get(f"single_policy:{tag}", {}).get("meta", {}).get("partial"):
            print("  single_policy run not finished yet")
        print(" single -> single_policy")
        compare(saved, f"single:{tag}", f"single_policy:{tag}")
        print(" single_policy -> full")
        compare(saved, f"single_policy:{tag}", f"full:{tag}")


if __name__ == "__main__":
    main()
