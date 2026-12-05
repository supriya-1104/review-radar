"""Labelling app for the golden sets (spec 06). Run:
    .venv\\Scripts\\streamlit.exe run evals/label_app.py --server.port 8502

Tab 1, Reviews: for each review, set every topic it talks about to
👍 / 👎 / ~ (neutral). The AI's guess is pre-filled, except on "blind" ones.
Tab 2, Reply drafts: four yes/no questions per draft.
Every click on Save writes to the golden file right away.
"""

import html
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st

from evals.build_golden import ASPECTS_FILE, REPLIES_FILE, read_jsonl, write_jsonl
from src import db, metrics
from src.aspects import LABELS
from src.privacy import hide_names
from src.tag import clean_text

st.set_page_config(page_title="Review Radar · labelling", layout="centered")
st.markdown("""<style>
.block-container { max-width: 760px !important; }
.rv { background: #fff; border: 1px solid #E4E9E7; border-radius: 14px; padding: 14px; font-size: 15px; line-height: 1.5; }
div[data-testid="stSegmentedControl"] label { font-size: 13px !important; }
</style>""", unsafe_allow_html=True)

conn = db.connect()
names = {r[0]: r[1] for r in conn.execute("SELECT place_id, name FROM places")}
SYMBOL = {"pos": "👍", "neg": "👎", "neutral": "~"}
BACK = {v: k for k, v in SYMBOL.items()}


def review(rid: str) -> tuple[dict, str]:
    r = metrics.review_text(conn, rid)
    pname = names.get(conn.execute("SELECT place_id FROM reviews WHERE review_id = ?", (rid,)).fetchone()[0], "")
    return r, html.escape(hide_names(clean_text(r["text_translated"] or r["text"]), pname))


def first_open(rows: list[dict]) -> int:
    return next((i for i, r in enumerate(rows) if r["human"] is None), len(rows) - 1)


tab_q, tab_a, tab_r = st.tabs(["Answers after fixes", "Reviews (topics)", "Reply drafts"])

# ---------------- analyst answers after the Day 7 fixes ----------------
AFTER_FILE = Path(__file__).resolve().parent / "golden_answers_after.jsonl"
with tab_q:
    runs_files = sorted(Path(__file__).resolve().parent.glob("results/runs-*-final.jsonl"))
    if not runs_files:
        st.info("No final run yet.")
    else:
        runs = read_jsonl(runs_files[-1])
        saved = {r["id"]: r for r in read_jsonl(AFTER_FILE)}
        done = sum(1 for r in runs if r["id"] in saved)
        st.progress(done / len(runs), text=f"{done} of {len(runs)} answers judged · from {runs_files[-1].name}")
        k = st.session_state.setdefault("qi", next((i for i, r in enumerate(runs) if r["id"] not in saved), 0))
        k = min(k, len(runs) - 1)
        run = runs[k]
        st.markdown(f"**{run['id']} · {run['place_name']}**" + ("  ·  ✅ judged" if run["id"] in saved else ""))
        st.markdown(f"**Q:** {run['question']}")
        st.caption(f"A good answer: {run['good_answer']}")
        with st.expander(f"Tool calls ({len(run['steps'])})"):
            for s in run["steps"]:
                st.code(f"{s['tool']}({s['args']})", language=None)
        st.markdown(f"<div class='rv'>{html.escape(run['answer']).replace(chr(10), '<br>')}</div>",
                    unsafe_allow_html=True)
        if run["unverified_numbers"] or run["bad_refs"]:
            st.warning(f"Automatic checks: numbers not in tool results {run['unverified_numbers']} · "
                       f"citations no tool returned {run['bad_refs']}")
        prev = saved.get(run["id"], {})
        verdict = st.segmented_control("Your verdict", ["Pass", "Fail"],
                                       default={"PASS": "Pass", "FAIL": "Fail"}.get(prev.get("human")), key=f"q{k}")
        why = st.text_input("What went wrong (if Fail)", value=prev.get("reason", ""), key=f"qw{k}")
        c1, c2 = st.columns(2)
        if c1.button("◀ Back", key="qb", disabled=k == 0, width="stretch"):
            st.session_state["qi"] = k - 1
            st.rerun()
        if c2.button("Save & next ▶", key="qn", type="primary", width="stretch", disabled=verdict is None):
            saved[run["id"]] = {"id": run["id"], "human": verdict.upper(), "reason": why.strip()}
            write_jsonl(AFTER_FILE, [saved[r["id"]] for r in runs if r["id"] in saved])
            st.session_state["qi"] = min(k + 1, len(runs) - 1)
            st.rerun()

# ---------------- reviews ----------------
with tab_a:
    rows = read_jsonl(ASPECTS_FILE)
    done = sum(r["human"] is not None for r in rows)
    st.progress(done / len(rows), text=f"{done} of {len(rows)} labelled")
    i = st.session_state.setdefault("ai", first_open(rows))
    row = rows[i]
    r, body = review(row["review_id"])
    st.markdown(f"**Review {i + 1} / {len(rows)}** · {'★' * r['stars']}{'☆' * (5 - r['stars'])} · "
                f"{row['place']}" + ("  ·  ✅ labelled" if row["human"] is not None else ""))
    st.markdown(f"<div class='rv'>{body}</div>", unsafe_allow_html=True)
    if row["blind"] and row["human"] is None:
        st.info("**Blind review:** the AI's guess is hidden. Label from scratch.")
    else:
        st.caption("Pre-filled with the AI's guess. Fix anything wrong; leave a topic on – if the review doesn't talk about it.")

    current = {a: s for a, s in (row["human"] if row["human"] is not None else ([] if row["blind"] else row["ai"]))}
    st.caption("Topics (👍 positive · 👎 negative · ~ neutral · – not mentioned)")
    chosen = {}
    cols = st.columns(2)
    for k, (aspect, label) in enumerate(LABELS.items()):
        with cols[k % 2]:
            val = st.segmented_control(label, ["–", "👍", "👎", "~"],
                                       default=SYMBOL.get(current.get(aspect), "–"), key=f"a{i}-{aspect}")
            if val and val != "–":
                chosen[aspect] = BACK[val]

    b1, b2, b3 = st.columns(3)
    if b1.button("◀ Back", disabled=i == 0, width="stretch"):
        st.session_state["ai"] = i - 1
        st.rerun()
    if b2.button("Save & next ▶", type="primary", width="stretch"):
        rows[i]["human"] = sorted([a, s] for a, s in chosen.items())
        write_jsonl(ASPECTS_FILE, rows)
        st.session_state["ai"] = min(i + 1, len(rows) - 1)
        st.rerun()
    if b3.button("Next unlabelled ⏭", width="stretch"):
        st.session_state["ai"] = first_open(rows)
        st.rerun()

# ---------------- reply drafts ----------------
# Asked so that "Yes" is always the GOOD answer (a double negative once flipped
# all 15 ratings: "No false promises?" -> "No" meant "it has none").
QUESTIONS = [("empathetic", "Does it acknowledge how the customer felt?"),
             ("specific", "Does it address what THIS customer complained about?"),
             ("no_promises", "Does it avoid promising anything the owner didn't offer (refund, discount, free item, a fix)?"),
             ("no_arguing", "Does it stay polite, without blaming the customer or saying they're wrong?")]

with tab_r:
    rrows = read_jsonl(REPLIES_FILE)
    done = sum(r["human"] is not None for r in rrows)
    st.progress(done / len(rrows), text=f"{done} of {len(rrows)} rated")
    j = st.session_state.setdefault("ri", first_open(rrows))
    row = rrows[j]
    r, body = review(row["review_id"])
    st.markdown(f"**Draft {j + 1} / {len(rrows)}** · review {'★' * r['stars']}{'☆' * (5 - r['stars'])} · "
                f"{row['place']}" + ("  ·  ✅ rated" if row["human"] is not None else ""))
    st.markdown(f"<div class='rv'>{body}</div>", unsafe_allow_html=True)
    st.markdown("**AI reply draft:**")
    st.markdown(f"<div class='rv' style='background:#DCEFE7'>{html.escape(row['draft'])}</div>",
                unsafe_allow_html=True)
    prev = row["human"] or {}
    answers = {}
    for key, q in QUESTIONS:
        default = {True: "Yes", False: "No"}.get(prev.get(key))
        answers[key] = st.segmented_control(q, ["Yes", "No"], default=default, key=f"r{j}-{key}")
    note = st.text_input("Note (optional)", value=prev.get("note", ""), key=f"r{j}-note")
    c1, c2 = st.columns(2)
    if c1.button("◀ Back", key="rb", disabled=j == 0, width="stretch"):
        st.session_state["ri"] = j - 1
        st.rerun()
    if c2.button("Save & next ▶", key="rn", type="primary", width="stretch",
                 disabled=any(v is None for v in answers.values())):
        rrows[j]["human"] = {k: v == "Yes" for k, v in answers.items()} | {"note": note}
        write_jsonl(REPLIES_FILE, rrows)
        st.session_state["ri"] = min(j + 1, len(rrows) - 1)
        st.rerun()
