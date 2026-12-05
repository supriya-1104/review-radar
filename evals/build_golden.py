"""Create the golden sets you label (spec 06). Safe to re-run: never overwrites
labels you've already given.

Run: python -m evals.build_golden

- golden_aspects.jsonl: 100 reviews across the 3 places, with the AI's tags
  pre-filled (20 shown blind, to check you don't just agree with the AI).
- golden_replies.jsonl: 15 recent bad reviews with an AI reply draft each.
- golden_answers.jsonl: your 30 pass/fail verdicts, read from
  docs/error-analysis.md.
Only review ids and labels are stored (no review text), so these files can be
committed; the labelling app reads the text from the local database.
"""

import json
import random
import re
import sys
from pathlib import Path

from src import db, metrics, tools

HERE = Path(__file__).resolve().parent
ASPECTS_FILE = HERE / "golden_aspects.jsonl"
REPLIES_FILE = HERE / "golden_replies.jsonl"
ANSWERS_FILE = HERE / "golden_answers.jsonl"
PLACES = {"meghana": 40, "sanshu": 30, "coffee day": 30}   # reviews per place
BLIND = 20


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def place_id(conn, fragment: str) -> tuple[str, str]:
    return conn.execute("SELECT place_id, name FROM places WHERE name LIKE ?", (f"%{fragment}%",)).fetchone()


def build_aspects(conn) -> None:
    if ASPECTS_FILE.exists():
        print(f"{ASPECTS_FILE.name} exists ({len(read_jsonl(ASPECTS_FILE))} rows), keeping it.")
        return
    rng = random.Random(2026)
    rows = []
    for frag, n in PLACES.items():
        pid, _ = place_id(conn, frag)
        ids = [r[0] for r in conn.execute(
            "SELECT t.review_id FROM tagged_reviews t JOIN reviews r USING (review_id) "
            "WHERE r.place_id = ? ORDER BY t.review_id", (pid,))]
        for rid in rng.sample(ids, min(n, len(ids))):
            ai = [[a, s] for a, s in conn.execute(
                "SELECT aspect, sentiment FROM aspects WHERE review_id = ? ORDER BY aspect", (rid,))]
            rows.append({"review_id": rid, "place": frag, "ai": ai, "blind": False, "human": None})
    rng.shuffle(rows)
    for r in rng.sample(rows, BLIND):
        r["blind"] = True
    write_jsonl(ASPECTS_FILE, rows)
    print(f"{ASPECTS_FILE.name}: {len(rows)} reviews ({BLIND} blind)")


def build_replies(conn) -> None:
    if REPLIES_FILE.exists():
        print(f"{REPLIES_FILE.name} exists, keeping it.")
        return
    rows = []
    for frag in PLACES:
        pid, name = place_id(conn, frag)
        ids = [r[0] for r in conn.execute(
            "SELECT review_id FROM reviews WHERE place_id = ? AND stars <= 2 AND has_text = 1 "
            "ORDER BY published_at DESC LIMIT 5", (pid,))]
        ctx = tools.ToolContext(conn, pid, name, metrics.today())
        for rid in ids:
            out = tools.draft_reply(ctx, rid, "apologetic")
            rows.append({"review_id": rid, "place": frag, "draft": out["draft"], "human": None})
            print(f"  drafted {frag} {len(rows)}/15")
    write_jsonl(REPLIES_FILE, rows)
    print(f"{REPLIES_FILE.name}: {len(rows)} drafts")


def build_answers() -> None:
    text = (HERE.parent / "docs" / "error-analysis.md").read_text(encoding="utf-8")
    rows = []
    for m in re.finditer(r"^\| (q\d\d) \| [^|]+\| (Pass|Fail) \|([^|]*)\|", text, re.M):
        rows.append({"id": m[1], "human": m[2].upper(), "reason": m[3].strip()})
    write_jsonl(ANSWERS_FILE, rows)
    print(f"{ANSWERS_FILE.name}: {len(rows)} verdicts ({sum(r['human'] == 'PASS' for r in rows)} pass)")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    conn = db.connect()
    build_aspects(conn)
    build_answers()
    build_replies(conn)


if __name__ == "__main__":
    main()
