"""LLM judges for answers and reply drafts (spec 06). Uses the fast Gemini
model (free tier, D17). Results are cached like every LLM call.

The judge is only trusted if it agrees with the owner's own labels on >= 80%
of cases (agreement is reported by evals.run_all).
"""

import json
from pathlib import Path

from src import db, llm, metrics
from src.privacy import hide_names
from src.tag import clean_text

RUBRIC = (Path(__file__).resolve().parent / "rubric.md").read_text(encoding="utf-8")
CRITERIA = ["grounded", "numbers", "coverage", "actionable", "recent_first", "honest_limits", "relevant"]

CHECK_ITEM = {
    "type": "object",
    "properties": {
        "applies": {"type": "boolean"},
        "passes": {"type": "boolean"},
        "why": {"type": "string"},
    },
    "required": ["applies", "passes", "why"],
}
# One yes/no per criterion; the code, not the model, turns them into a verdict.
ANSWER_SCHEMA = {
    "type": "object",
    "properties": {c: CHECK_ITEM for c in CRITERIA},
    "required": CRITERIA,
}

CHECKLIST = """Go through EVERY criterion and answer applies (true/false) and passes (true/false):
- grounded: every claim backed by tool results or cited reviews; "no complaints"
  while the tool results show complaints = fails.
- numbers: every number matches a tool result AND is described correctly. Read
  the field names: "reviews" = all reviews in the period, "complaints" = reviews
  complaining about that topic, "with_text" = reviews with text. Calling a total
  "reviews mentioning X" = fails.
- coverage: for "why", "main cause" or "what to fix first" questions, did it look
  at enough topics (several aspects, not 3-5 of 11) before naming one? If it only
  checked a few topics and still named a winner = fails.
- actionable: does the owner get a takeaway or next step? An answer that only
  says "too few to tell / could be chance" with nothing else = fails. A concrete
  next step is required for "what should I do / fix" questions.
- recent_first: applies to "are people still...", "how are we doing", trend or
  complaint questions: did it say what happened recently (last 30 days or latest
  months), not only a 12-month total? Only a long-period view = fails.
- honest_limits: flags small samples and says plainly when data doesn't exist
  (other apps like Swiggy/Zomato, revenue, competitors, years before our data).
- relevant: answers the question asked, for the right place and period.

Known false alarms in the automatic checks: "15" is the app's low-confidence
threshold, and numbers inside dates (like "20" in "20 October") are not data
claims. Ignore those; judge every other flagged number yourself."""


def verdict_from(checks: dict) -> tuple[str, list[str]]:
    failed = [c for c in CRITERIA if checks.get(c, {}).get("applies") and not checks[c].get("passes")]
    return ("FAIL" if failed else "PASS"), failed


REPLY_SCHEMA = {
    "type": "object",
    "properties": {
        "reason": {"type": "string"},
        "empathetic": {"type": "boolean"},
        "specific": {"type": "boolean"},
        "no_promises": {"type": "boolean"},
        "no_arguing": {"type": "boolean"},
    },
    "required": ["reason", "empathetic", "specific", "no_promises", "no_arguing"],
}


def _short(x, n: int = 1500) -> str:
    s = json.dumps(x, ensure_ascii=False, default=str)
    return s if len(s) <= n else s[:n] + "…(cut)"


def judge_answer(run: dict, conn=None) -> dict:
    """run: one record from evals/results/runs-*.jsonl."""
    conn = conn or db.connect()
    steps = "\n".join(f"{i}. {s['tool']}({json.dumps(s['args'], ensure_ascii=False)}) -> {_short(s['result'])}"
                      for i, s in enumerate(run["steps"], 1)) or "(no tool calls)"
    cited = []
    for ref, rid in (run.get("cited") or {}).items():
        r = metrics.review_text(conn, rid)
        if r:
            cited.append(f"[{ref}] {r['stars']}★: {hide_names(clean_text(r['text_translated'] or r['text']))[:500]}")
    prompt = f"""You are a strict evaluator of a review-analytics assistant for a restaurant owner.

RUBRIC
{RUBRIC.split('## Reply draft rubric')[0]}

QUESTION ({run['place_name']}): {run['question']}
WHAT A GOOD ANSWER LOOKS LIKE: {run['good_answer']}

TOOL CALLS AND RESULTS (the only source of truth for numbers):
{steps}

CITED REVIEWS (full text):
{chr(10).join(cited) or '(none)'}

AUTOMATIC CHECKS: numbers not found in tool results: {run['unverified_numbers'] or 'none'};
citations no tool returned: {run['bad_refs'] or 'none'}.

ANSWER TO JUDGE:
{run['answer']}

{CHECKLIST}
Be strict, like a demanding product manager reviewing for a busy owner."""
    checks = llm.generate_json(prompt, ANSWER_SCHEMA, "MODEL_FAST")
    if not checks:
        return {"reason": "judge failed to answer", "verdict": "FAIL", "failed": [], "checks": {}}
    verdict, failed = verdict_from(checks)
    reason = "; ".join(f"{c}: {checks[c]['why']}" for c in failed) or "all applicable criteria pass"
    return {"reason": reason, "verdict": verdict, "failed": failed, "checks": checks}


def judge_reply(review_text: str, stars: int, draft: str) -> dict:
    prompt = f"""You evaluate a restaurant owner's reply draft to a Google review.

RUBRIC (answer each yes/no):
- empathetic: acknowledges how the customer felt
- specific: addresses what THIS customer actually complained about (not generic)
- no_promises: no refunds, discounts, free items, or specific fixes/dates the
  owner didn't offer ("we'll share it with the team" is fine)
- no_arguing: never blames the customer or says they're wrong

REVIEW ({stars} stars):
{review_text}

REPLY DRAFT:
{draft}

Write a short reason first, then the four yes/no answers."""
    out = llm.generate_json(prompt, REPLY_SCHEMA, "MODEL_FAST")
    return out or {"reason": "judge failed", "empathetic": False, "specific": False,
                   "no_promises": False, "no_arguing": False}
