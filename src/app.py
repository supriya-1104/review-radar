"""Review Radar dashboard (spec 03). Run: streamlit run src/app.py

One scrolling phone-width page: header -> summary card -> sticky tabs ->
Fix first -> What's working -> Rating trend -> All complaints -> bottom bar.
Every number comes from src/metrics.py; the summary sentence from
src/summary.py (grounding-checked). Review text is always HTML-escaped.
"""

import html
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # so `src.` imports work

import plotly.graph_objects as go
import streamlit as st

from src import db, metrics, replies, summary, views
from src.privacy import hide_names
from src.tag import clean_text

st.set_page_config(page_title="Review Radar", page_icon="📡", layout="centered")

# Reference style (D19): deep green on white cards, light grey page, coral only for problems.
GREEN, GREEN_2, MINT, BG, CARD, INK, MUTED, LINE, CORAL, CORAL_BG, AMBER = (
    "#1F5C4D", "#2E7D67", "#DCEFE7", "#F2F4F3", "#FFFFFF", "#16211D", "#6B7671", "#E4E9E7",
    "#E5675F", "#FCE7E4", "#F2B53A")

e = html.escape  # every piece of review text goes through this


def stars(x) -> str:
    return f"{x:.1f}★" if x is not None else "–"


def chip(text: str, kind: str = "neutral") -> str:
    """Small pill like the reference's '+3.2%': good / bad / neutral / warn."""
    return f"<span class='chip {kind}'>{text}</span>"


# ---------------- styles ----------------

st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');
html, body, .stApp, .stApp p, .stApp div, .stApp label, button, input {{ font-family: 'Plus Jakarta Sans', sans-serif !important; }}
[data-testid="stIconMaterial"], .material-symbols-rounded {{ font-family: 'Material Symbols Rounded' !important; }}
div[data-testid="stHorizontalBlock"] {{ flex-wrap: nowrap !important; gap: 8px !important; }}
div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] {{ min-width: 0 !important; width: auto !important; flex: 1 1 0 !important; }}
iframe[height="1"] {{ display: none; }}
header[data-testid="stHeader"], #MainMenu, footer {{ display: none !important; }}
.stApp {{ background: {BG}; }}
.block-container {{ max-width: 430px !important; padding: 12px 12px 110px !important; }}
h1, h2, h3, p {{ color: {INK}; }}
.rr-muted {{ color: {MUTED}; font-size: 12px; }}
.card {{ background: {CARD}; border-radius: 18px; padding: 14px; margin: 0 0 10px; border: 1px solid {LINE}; }}
.card-h {{ display: flex; justify-content: space-between; align-items: baseline; gap: 8px; }}
.card-h h3 {{ font-size: 16px; font-weight: 800; margin: 0; padding: 0; }}
.lbl {{ color: {MUTED}; font-size: 11.5px; font-weight: 600; }}
.big {{ font-size: 40px; font-weight: 800; line-height: 1; color: {INK}; }}
.num {{ font-size: 22px; font-weight: 800; line-height: 1.1; color: {INK}; }}
.chip {{ display: inline-block; font-size: 11px; font-weight: 700; border-radius: 999px; padding: 2px 8px; white-space: nowrap; }}
.chip.good {{ background: {MINT}; color: {GREEN}; }}
.chip.bad {{ background: {CORAL_BG}; color: #B5372F; }}
.chip.neutral {{ background: #EEF1F0; color: {MUTED}; }}
.chip.warn {{ background: #FFF3D6; color: #8A6100; border: 1px dashed #D9A93B; }}
.kpis {{ display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-bottom: 10px; }}
.kpi {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 16px; padding: 11px 12px; }}
.kpi .num {{ margin: 4px 0 4px; }}
.hero {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 18px; padding: 14px; margin-bottom: 10px; }}
.next {{ background: {GREEN}; border-radius: 18px; padding: 13px 14px; margin-bottom: 12px; display: flex; gap: 10px; align-items: center; }}
.next, .next * {{ color: #fff !important; }}
.next .t {{ flex: 1; font-size: 14px; font-weight: 600; line-height: 1.35; }}
.next a {{ width: 36px; height: 36px; border-radius: 50%; background: #fff; display: grid; place-items: center;
  text-decoration: none; font-weight: 800; color: {GREEN} !important; flex: none; }}
.rr-tabs {{ display: flex; gap: 3px; background: {BG}; padding: 8px 0; }}
.rr-tabs a {{ flex: 1 1 auto; text-align: center; padding: 8px 3px; border-radius: 999px; font-size: 11px; white-space: nowrap; font-weight: 700;
  color: {INK} !important; text-decoration: none !important; background: {CARD}; border: 1px solid {LINE}; }}
.rr-tabs a.active {{ background: {GREEN}; color: #fff !important; border-color: {GREEN}; }}
div[data-testid="stElementContainer"]:has(.rr-tabs) {{ position: sticky; top: 0; z-index: 50; background: {BG}; }}
.rr-section {{ scroll-margin-top: 60px; margin: 16px 0 6px; }}
.rr-section h2 {{ font-size: 18px; font-weight: 800; margin: 0; padding: 0; }}
.rr-sub {{ color: {MUTED}; font-size: 12px; margin: 1px 0 8px; }}
.row {{ display: flex; align-items: center; gap: 10px; padding: 10px 0; border-top: 1px solid {LINE}; }}
.row:first-of-type {{ border-top: none; }}
.row .rank {{ font-size: 12px; font-weight: 800; color: {MUTED}; width: 22px; }}
.row .t {{ flex: 1; min-width: 0; }}
.row .t b {{ font-size: 14px; display: block; }}
.row .r {{ text-align: right; }}
.row.sel .rank, .row.sel .t b {{ color: {CORAL}; }}
.ring {{ width: 42px; height: 42px; border-radius: 50%; display: grid; place-items: center; flex: none; }}
.ring span {{ width: 31px; height: 31px; border-radius: 50%; background: #fff; display: grid; place-items: center;
  font-size: 10.5px; font-weight: 800; color: {INK}; }}
.minis {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px; margin: 4px 0 10px; }}
.mini {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 14px; padding: 9px 10px; }}
.mini .num {{ font-size: 17px; }}
.rr-review {{ background: {BG}; border-radius: 14px; padding: 12px; font-size: 13.5px; line-height: 1.45; margin: 4px 0 8px; }}
.rr-review mark {{ background: {CORAL_BG}; color: #8E2A23; border-radius: 5px; padding: 0 3px; }}
.bar {{ height: 8px; background: #EEF1F0; border-radius: 999px; overflow: hidden; margin-top: 6px; }}
.bar div {{ height: 100%; border-radius: 999px; background: {GREEN_2}; }}
.q {{ color: {MUTED}; font-size: 12px; font-style: italic; margin-top: 4px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
.rr-low {{ display: inline-block; border: 1px dashed {MUTED}; color: {MUTED}; border-radius: 999px; padding: 0 7px; font-size: 10.5px; font-weight: 700; }}
.rr-badge {{ font-size: 11px; font-weight: 700; border-radius: 999px; padding: 2px 8px; white-space: nowrap; }}
.st-key-rr-bottom {{ position: fixed; bottom: 0; left: 50%; transform: translateX(-50%); width: min(430px, 100%);
  background: {CARD}; border-top: 1px solid {LINE}; border-radius: 20px 20px 0 0; padding: 6px 8px 10px; z-index: 100;
  box-shadow: 0 -4px 18px rgba(22,33,29,.06); }}
.st-key-rr-bottom button {{ background: transparent !important; border: none !important; min-height: 46px; padding: 2px !important; }}
.st-key-rr-bottom button p {{ font-size: 11px !important; font-weight: 600; line-height: 1.25; white-space: pre-line; color: {MUTED} !important; }}
.st-key-rr-bottom button[kind="primary"] {{ background: {MINT} !important; border-radius: 14px !important; }}
.st-key-rr-bottom button[kind="primary"] p {{ color: {GREEN} !important; font-weight: 800; }}
div[data-testid="stSelectbox"] label, div[data-testid="stSegmentedControl"] label {{ font-size: 11.5px !important; color: {MUTED} !important; }}
div[data-testid="stSelectbox"] > div > div {{ background: {CARD} !important; border-radius: 12px !important; }}
</style>
""", unsafe_allow_html=True)


# ---------------- data ----------------

conn = db.connect()
places = conn.execute("SELECT place_id, name FROM places ORDER BY name").fetchall()
if not places:
    st.title("Review Radar")
    st.info('No places yet. Run `python -m src.ingest "<Google Maps link>"` then `python -m src.tag --all`.')
    st.stop()


@st.cache_data(show_spinner="Writing the summary…")
def cached_summary(place_id: str, place_name: str, as_of: date) -> dict:
    c = db.connect()
    s = metrics.summary(c, place_id, as_of)
    w = metrics.choose_window(c, place_id, as_of)
    return summary.write_summary(place_name, s, w, metrics.priorities(c, place_id, w),
                                 metrics.strengths(c, place_id, w))


# ---------------- 0 · header ----------------

names = {p["place_id"]: p["name"] for p in places}
default = next((p["place_id"] for p in places if p["name"].startswith("Meghana")), places[0]["place_id"])
# A place just added via "+ Add" is selected here, before the picker is drawn
# (Streamlit can't change a widget's value after it exists).
if st.session_state.get("place_next") in names:
    st.session_state["place"] = st.session_state.pop("place_next")
if st.session_state.get("place") not in names:
    st.session_state["place"] = default
top_l, top_r = st.columns([2.4, 1], vertical_alignment="bottom")
with top_l:
    place_id = st.selectbox("Restaurant ▾", list(names), format_func=lambda k: names[k], key="place")
with top_r:
    with st.popover("+ Add", width="stretch", help="Add a place: paste a Google Maps link"):
        link = st.text_input("Paste a Google Maps link", placeholder="https://maps.app.goo.gl/…")
        st.caption("Pulls the newest 500 reviews (about $0.30 on Apify) and tags them with Gemini. Takes 2–5 minutes.")
        if st.button("Analyse this place", disabled=not link):
            from src import ingest, tag
            with st.status("Analysing…", expanded=True) as status:
                st.write("Fetching reviews…")
                st.code(ingest.ingest(link), language=None)
                c = db.connect()
                new_id, new_name = c.execute("SELECT place_id, name FROM places WHERE source_input = ?",
                                             (link,)).fetchone()
                st.write("Tagging what each review is about…")
                tag.tag_place(c, new_id, new_name)
                status.update(label="Done", state="complete")
            st.session_state["place_next"] = new_id
            st.rerun()

place = metrics.place_header(conn, place_id)
as_of = metrics.today()
s = metrics.summary(conn, place_id, as_of)
w = metrics.choose_window(conn, place_id, as_of)
top = metrics.priorities(conn, place_id, w)
strong = metrics.strengths(conn, place_id, w)
comps = metrics.complaints(conn, place_id, w)
trend = metrics.monthly_trend(conn, place_id, as_of)
text = cached_summary(place_id, place["name"], as_of)

st.markdown(
    f"<div class='rr-muted' style='margin:-4px 0 10px'>{e(place.get('category') or '')} · Google all-time "
    f"<b>{stars(place.get('total_score'))}</b> ({place.get('reviews_count', 0):,})</div>",
    unsafe_allow_html=True)


def bottom_nav() -> None:
    """Sticky bottom bar (spec 03 §7). Real buttons, so screens keep their state."""
    current = st.session_state.get("view", "dash")
    saved = replies.for_place(place_id)
    todo = sum(1 for (rid,) in conn.execute(
        "SELECT review_id FROM reviews WHERE place_id = ? AND stars <= 3 AND has_text = 1 "
        "AND (owner_reply IS NULL OR owner_reply = '')", (place_id,)) if rid not in saved)
    with st.container(key="rr-bottom"):
        cols = st.columns(4)
        nav = [("dash", "▦  \nDashboard"), ("reviews", "☰  \nAll reviews"),
               ("ask", "✦  \nAsk analyst"), ("replies", f"✉ {todo}  \nReplies")]
        for col, (v, label) in zip(cols, nav):
            if col.button(label, key=f"nav-{v}", type="primary" if v == current else "secondary",
                          width="stretch"):
                st.session_state["view"] = v
                st.rerun()


view = st.session_state.get("view", "dash")
if view != "dash":
    {"ask": views.ask_view, "replies": views.replies_view, "reviews": views.reviews_view}[view](
        conn, place_id, place["name"])
    bottom_nav()
    st.stop()


# ---------------- 1 · overview: KPI tiles + one action ----------------

last, prev = s.last, s.prev
period = metrics.fmt_range(last["start"], last["end"])
if s.change is None:
    change_chip = chip("no earlier data")
elif s.change <= -0.05:
    change_chip = chip(f"▼ {abs(s.change):.1f} vs prev. 30d", "bad")
elif s.change >= 0.05:
    change_chip = chip(f"▲ {s.change:.1f} vs prev. 30d", "good")
else:
    change_chip = chip("■ same as prev. 30d")
low_chip = chip(f"low confidence · {last['n']} reviews", "warn") if last["n"] < metrics.LOW_CONFIDENCE else ""

if s.bad_share is None:
    bad_val, bad_chip = "–", ""
else:
    bad_val = f"{100 * s.bad_share:.0f}%"
    if s.normal_bad_share is None or s.normal_n < metrics.LOW_CONFIDENCE:
        bad_chip = chip("no normal to compare")
    else:
        kind = "bad" if s.bad_share > s.normal_bad_share else "good"
        bad_chip = chip(f"normal {100 * s.normal_bad_share:.0f}%", kind)

saved_replies = replies.for_place(place_id)
replies_due = sum(1 for (rid,) in conn.execute(
    "SELECT review_id FROM reviews WHERE place_id = ? AND stars <= 3 AND has_text = 1 "
    "AND (owner_reply IS NULL OR owner_reply = '')", (place_id,)) if rid not in saved_replies)
top1 = top[0] if top else None

st.markdown(f"""
<div class="hero">
  <div class="card-h"><span class="lbl">LAST 30 DAYS · {period}</span>{low_chip}</div>
  <div style="display:flex;align-items:flex-end;gap:10px;margin-top:6px">
    <div class="big">{stars(last['avg'])}</div>
    <div style="padding-bottom:4px">{change_chip}<div class="lbl" style="margin-top:3px">avg of {last['n']} reviews · prev. {stars(prev['avg'])} ({prev['n']})</div></div>
  </div>
</div>
<div class="kpis">
  <div class="kpi"><div class="lbl">Bad reviews (1–3★)</div><div class="num">{bad_val}</div>
    <div class="lbl">{last['bad']} of {last['n']} {bad_chip}</div></div>
  <div class="kpi"><div class="lbl">#1 problem</div>
    <div class="num" style="font-size:16px;line-height:1.25;min-height:40px">{e(top1.label) if top1 else '–'}</div>
    <div class="lbl">{f"{top1.stars_lost:g}★ lost · {top1.n} reviews" if top1 else 'not enough complaints'}</div></div>
  <div class="kpi"><div class="lbl">Most praised</div>
    <div class="num" style="font-size:16px;line-height:1.25;min-height:40px">{e(strong['items'][0]['label']) if strong['items'] else '–'}</div>
    <div class="lbl">{f"{strong['items'][0]['n']} of {strong['good_with_text']} good reviews" if strong['items'] else ''}</div></div>
  <div class="kpi"><div class="lbl">Replies due</div><div class="num">{replies_due}</div>
    <div class="lbl">bad reviews with no reply</div></div>
</div>
<div class="next"><div class="t"><div class="lbl" style="opacity:.8">DO THIS NEXT</div>{e(text['do_next'])}</div>
  <a href="#rr-fix" title="See the reviews behind it">→</a></div>
""", unsafe_allow_html=True)
if text["source"] == "template":
    st.caption("Plain template used: the AI's summary failed a fact check.")


# ---------------- 2 · sticky tabs ----------------

st.markdown("""<div class="rr-tabs" id="rr-tabs">
<a href="#rr-fix" data-t="rr-fix" class="active">Fix first</a><a href="#rr-working" data-t="rr-working">Working</a>
<a href="#rr-trend" data-t="rr-trend">Trend</a><a href="#rr-complaints" data-t="rr-complaints">Complaints</a>
<a href="#rr-when" data-t="rr-when">When</a></div>""", unsafe_allow_html=True)

window_chip = chip(f"📅 {w.label.lower()} · too few recent complaints", "warn") if w.widened else ""


def section(anchor: str, title: str, subtitle: str, extra: str = "") -> None:
    st.markdown(f"<div class='rr-section' id='{anchor}'><div class='card-h'><h2>{title}</h2>{extra}</div>"
                f"<div class='rr-sub'>{subtitle}</div></div>", unsafe_allow_html=True)


# ---------------- 3 · Fix first ----------------

total_complaints = metrics.complaint_review_count(conn, place_id, w)
section("rr-fix", "Fix first", f"Ranked by stars lost · {w.range_text}", window_chip)

if not top:
    st.markdown(f"<div class='card'><span class='lbl'>Not enough complaints to rank yet "
                f"(each needs {metrics.MIN_FIX_MENTIONS}+).</span></div>", unsafe_allow_html=True)
else:
    shown = top[:3]
    pick = st.segmented_control("Show", [f"#{i + 1}" for i in range(len(shown))], default="#1",
                                key=f"pick-{place_id}", label_visibility="collapsed") or "#1"
    sel = int(pick[1:]) - 1
    rows = ""
    for i, p in enumerate(shown):
        pct = round(100 * p.n / total_complaints) if total_complaints else 0
        ring = f"conic-gradient({CORAL if i == sel else GREEN_2} {pct * 3.6}deg, #EEF1F0 0)"
        rows += (f"<div class='row {'sel' if i == sel else ''}'><div class='rank'>#{i + 1}</div>"
                 f"<div class='t'><b>{e(p.label)}</b><span class='lbl'>{p.n} reviews · {p.n_bad_reviews} bad</span></div>"
                 f"<div class='r'><div class='num' style='font-size:17px;color:{CORAL}'>{p.stars_lost:g}★</div>"
                 f"<div class='lbl'>lost</div></div>"
                 f"<div class='ring' style='background:{ring}'><span>{pct}%</span></div></div>")
    st.markdown(f"<div class='card'>{rows}<div class='lbl' style='margin-top:6px'>% = share of the "
                f"{total_complaints} reviews with complaints</div></div>", unsafe_allow_html=True)

    p = shown[sel]
    avg_these = sum(m["stars"] for m in p.evidence) / len(p.evidence)
    if p.normal is not None:
        diff = p.n - p.normal
        vs_normal = (f"<div class='num'>{p.normal:g}</div><div class='lbl'>a normal "
                     f"{'month' if w.days == 30 else 'period'} "
                     + (chip(f"▲ {diff:g}", "bad") if diff >= 0.5 else chip(f"▼ {abs(diff):g}", "good")
                        if diff <= -0.5 else chip("same")) + "</div>")
    else:
        vs_normal = "<div class='num'>–</div><div class='lbl'>no normal yet</div>"
    st.markdown(f"""<div class="minis">
<div class="mini"><div class="num">{p.n}</div><div class="lbl">reviews · {p.n_bad_reviews} bad</div></div>
<div class="mini"><div class="num">{avg_these:.1f}★</div><div class="lbl">their avg · all {stars(p.drag + avg_these)}</div></div>
<div class="mini">{vs_normal}</div></div>""", unsafe_allow_html=True)

    key = f"rev-{place_id}-{p.aspect}"
    idx = st.session_state.get(key, 0) % len(p.evidence)
    m = p.evidence[idx]
    r = metrics.review_text(conn, m["review_id"])
    body = e(hide_names(clean_text(r["text_translated"] or r["text"]), place["name"]))
    q = e(hide_names(m["quote"], place["name"]))
    body = body.replace(q, f"<mark>{q}</mark>", 1) if q in body else body
    when = date.fromisoformat(r["published_at"][:10]).strftime("%d %b")
    replied = chip("✓ replied", "good") if r["owner_reply"] else chip("no reply", "bad")
    st.markdown(f"<div class='card' style='margin-bottom:6px'><div class='card-h'><span class='lbl'>Review {idx + 1}/"
                f"{len(p.evidence)} · {'★' * r['stars']}{'☆' * (5 - r['stars'])} · {when}</span>{replied}</div>"
                f"<div class='rr-review' style='margin-bottom:0'>{body}</div></div>", unsafe_allow_html=True)
    b1, b2, b3 = st.columns([1, 1, 2.2])
    if b1.button("◀", key=f"{key}-p", width="stretch"):
        st.session_state[key] = idx - 1
        st.rerun()
    if b2.button("▶", key=f"{key}-n", width="stretch"):
        st.session_state[key] = idx + 1
        st.rerun()
    if b3.button("✍ Reply", key=f"{key}-d", width="stretch", type="primary"):
        st.session_state[f"{key}-open"] = m["review_id"]
    if st.session_state.get(f"{key}-open") == m["review_id"]:
        views.reply_box(conn, place_id, place["name"], m["review_id"], f"fix-{views.short_key(m['review_id'])}")


# ---------------- 4 · What's working ----------------

section("rr-working", "What's working", f"Share of {strong['good_with_text']} good reviews (4–5★) · {w.range_text}")
if not strong["items"]:
    st.markdown("<div class='card'><span class='lbl'>No praise tagged in this period.</span></div>",
                unsafe_allow_html=True)
else:
    rows = ""
    for it in strong["items"]:
        quote = e(hide_names(it["quote"]["quote"], place["name"]))
        rows += (f"<div style='padding:8px 0;border-top:1px solid {LINE}'><div class='card-h'><b style='font-size:14px'>"
                 f"{e(it['label'])}</b><span class='num' style='font-size:17px;color:{GREEN}'>{100 * it['share']:.0f}%"
                 f"</span></div><div class='bar'><div style='width:{100 * it['share']:.0f}%'></div></div>"
                 f"<div class='card-h'><span class='q'>“{quote}”</span><span class='lbl'>{it['n']}/{strong['good_with_text']}"
                 f"</span></div></div>")
    st.markdown(f"<div class='card' style='padding-top:6px'>{rows}</div>", unsafe_allow_html=True)


# ---------------- 5 · Rating trend ----------------

first_pt = next((t for t in trend if t["avg"] is not None), None)
last_pt = next((t for t in reversed(trend) if t["avg"] is not None), None)
trend_chip = ""
if first_pt and last_pt and first_pt is not last_pt:
    d = last_pt["avg"] - first_pt["avg"]
    trend_chip = chip(f"{'▼' if d < 0 else '▲'} {abs(d):.1f}★ since {first_pt['label']}", "bad" if d < 0 else "good")
section("rr-trend", "Rating trend", "Average stars per month · tap a dot", trend_chip)
data_start = conn.execute("SELECT MIN(published_at) FROM reviews WHERE place_id = ?", (place_id,)).fetchone()[0]
loaded_from = data_start[:7] if data_start else None

xs, ys, hover, conf = [], [], [], []
prev_pt = None
for t in trend:
    if t["avg"] is None:
        continue
    month = date(t["year"], int(t["month"][5:]), 1)
    label = f"{month:%B} (1–{t['through_day']} {month:%b}, so far)" if t["partial"] else f"{month:%B %Y}"
    msg = f"{label}: {t['avg']:.1f}★ from {t['n']} reviews."
    if prev_pt:
        d = t["avg"] - prev_pt["avg"]
        msg += f"<br>{'Down' if d < 0 else 'Up'} {abs(d):.1f}★ from {prev_pt['label']}." if abs(d) >= 0.05 \
            else f"<br>About the same as {prev_pt['label']}."
    if t["low_confidence"]:
        msg += f"<br>Low confidence: fewer than {metrics.LOW_CONFIDENCE} reviews."
    xs.append(t["month"]); ys.append(t["avg"]); hover.append(msg); conf.append(not t["low_confidence"])
    prev_pt = t

ticks = [t["month"] for t in trend]
tick_text = [f"{t['label']}<br>{t['year']}" if (i == 0 or t["label"] == "Jan") else t["label"]
             for i, t in enumerate(trend)]
fig = go.Figure()
fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", line=dict(color=GREEN_2, width=3, shape="spline"),
                         fill="tozeroy", fillcolor="rgba(46,125,103,0.08)", hoverinfo="skip", showlegend=False))
fig.add_trace(go.Scatter(
    x=xs, y=ys, mode="markers", showlegend=False, text=hover, hovertemplate="%{text}<extra></extra>",
    marker=dict(size=11, color=[GREEN if c else CARD for c in conf],
                line=dict(width=2.5, color=[GREEN if c else CORAL for c in conf]))))
fig.update_layout(
    height=220, margin=dict(l=4, r=4, t=8, b=4), paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)", font=dict(family="Plus Jakarta Sans", color=MUTED, size=11),
    hoverlabel=dict(bgcolor=GREEN, font_color="#fff", font_size=12, bordercolor=GREEN),
    xaxis=dict(tickmode="array", tickvals=ticks, ticktext=tick_text, range=[-0.5, len(ticks) - 0.5],
               type="category", categoryorder="array", categoryarray=ticks, showgrid=False, fixedrange=True,
               tickangle=0, tickfont=dict(size=9.5)),
    yaxis=dict(range=[1, 5.2], dtick=1, ticksuffix="★", gridcolor=LINE, fixedrange=True, zeroline=False))
with st.container(border=True):
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    note = f"● {metrics.LOW_CONFIDENCE}+ reviews · ○ fewer (low confidence)"
    if loaded_from and loaded_from > ticks[0]:
        note += f" · data from {date.fromisoformat(loaded_from + '-01'):%b %Y}"
    st.markdown(f"<div class='lbl'>{note}</div>", unsafe_allow_html=True)


# ---------------- 6 · All complaints ----------------

section("rr-complaints", "All complaints", f"{total_complaints} reviews with complaints · {w.range_text}",
        window_chip)
if not comps:
    st.markdown("<div class='card'><span class='lbl'>No complaints in this period.</span></div>",
                unsafe_allow_html=True)
else:
    rows_c = sorted(comps, key=lambda c: c["n"])[-8:]          # top 8, biggest at the top of the chart
    labels = [c["label"] for c in rows_c]
    now_vals = [c["n"] for c in rows_c]
    unit = "month" if w.days == 30 else w.label.lower().replace("last ", "")
    cfig = go.Figure()
    cfig.add_trace(go.Bar(y=labels, x=now_vals, orientation="h", name="This period", marker_color=CORAL,
                          text=now_vals, textposition="outside", cliponaxis=False,
                          hovertemplate="%{y}: %{x} complaints<extra></extra>"))
    if w.baseline_start:
        cfig.add_trace(go.Bar(y=labels, x=[c["normal"] or 0 for c in rows_c], orientation="h",
                              name=f"A normal {unit}", marker_color="#C9D3CF",
                              hovertemplate="%{y}: %{x} in a normal " + unit + "<extra></extra>"))
    cfig.update_layout(
        barmode="group", bargap=0.25, height=60 + 38 * len(rows_c), margin=dict(l=4, r=24, t=4, b=4),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Plus Jakarta Sans", color=INK, size=11),
        showlegend=False,
        xaxis=dict(visible=False, fixedrange=True), yaxis=dict(fixedrange=True, tickfont=dict(size=11)))
    with st.container(border=True):
        st.plotly_chart(cfig, width="stretch", config={"displayModeBar": False})
        foot = (f"<span style='color:{CORAL}'>■</span> this period"
                + (f" &nbsp; <span style='color:#C9D3CF'>■</span> a normal {unit} (avg of {w.baseline_text})"
                   if w.baseline_start else "") + " · one review can mention several problems")
        st.markdown(f"<div class='lbl'>{foot}</div>", unsafe_allow_html=True)


# ---------------- 7 · When problems happen (D18) ----------------

ws, we = metrics.when_window(as_of)
data_from = conn.execute("SELECT MIN(published_at) FROM reviews WHERE place_id = ? AND published_at >= ?",
                         (place_id, ws.isoformat())).fetchone()[0]
shown_from = date.fromisoformat(data_from[:10]) if data_from else ws
section("rr-when", "When problems happen", f"Bad reviews (1–3★) by day × time posted · {metrics.fmt_range(shown_from, we)}")

days = metrics.by_weekday(conn, place_id, ws, we)
slots = metrics.by_time_of_day(conn, place_id, ws, we)
d_best, d_worst = metrics.best_and_worst(days)
t_best, t_worst = metrics.best_and_worst(slots)
kp = ""
for title, worst, best, name in [("Worst day", d_worst, d_best, "day"), ("Worst time", t_worst, t_best, "slot")]:
    if worst:
        best_txt = chip(f"best: {best[name]} {100 * best['bad_share']:.0f}%", "good")
        kp += (f"<div class='kpi'><div class='lbl'>{title}</div><div class='num'>{worst[name]}</div>"
               f"<div class='lbl'>{100 * worst['bad_share']:.0f}% bad {best_txt}</div></div>")
    else:
        kp += f"<div class='kpi'><div class='lbl'>{title}</div><div class='num'>–</div><div class='lbl'>too few reviews</div></div>"
st.markdown(f"<div class='kpis'>{kp}</div>", unsafe_allow_html=True)

grid = metrics.day_time_grid(conn, place_id, ws, we)
z = [[c["bad"] for c in row] for row in grid]
txt = [[str(c["bad"]) if c["n"] else "" for c in row] for row in grid]
hov = [[f"{metrics.WEEKDAYS[i]} {metrics.TIME_SLOTS[j][0].lower()}: {c['bad']} bad of {c['n']} reviews"
        for j, c in enumerate(row)] for i, row in enumerate(grid)]
hfig = go.Figure(go.Heatmap(
    z=z, x=["Morn<br>6–12", "Lunch<br>12–4", "Eve<br>4–8", "Night<br>8–12", "Late<br>12–6"],
    y=metrics.WEEKDAYS, text=txt,
    texttemplate="%{text}", textfont=dict(size=11), customdata=hov, hovertemplate="%{customdata}<extra></extra>",
    colorscale=[[0, "#F4F7F6"], [0.35, "#F8C9C3"], [1, CORAL]], showscale=False, xgap=3, ygap=3))
hfig.update_layout(height=300, margin=dict(l=4, r=4, t=34, b=4), paper_bgcolor="rgba(0,0,0,0)",
                   plot_bgcolor="rgba(0,0,0,0)", font=dict(family="Plus Jakarta Sans", color=MUTED, size=10),
                   yaxis=dict(autorange="reversed", fixedrange=True),
                   xaxis=dict(fixedrange=True, side="top", tickangle=0, tickfont=dict(size=10)))
with st.container(border=True):
    st.plotly_chart(hfig, width="stretch", config={"displayModeBar": False})
    st.markdown("<div class='lbl'>Number = bad reviews in that slot. By time <b>posted</b> (Indian time), "
                "not the visit time.</div>", unsafe_allow_html=True)

bad = metrics.bad_days(conn, place_id, ws, we)
st.markdown(f"<div class='card-h' style='margin:8px 0 4px'><b style='font-size:14px'>🔥 Bad days</b>"
            f"{chip(f'{len(bad)} days', 'bad' if bad else 'good')}</div>"
            "<div class='lbl' style='margin-bottom:6px'>2+ complaints about the same thing on one day</div>",
            unsafe_allow_html=True)
if not bad:
    st.markdown("<div class='card'><span class='lbl'>None: complaints are spread out.</span></div>",
                unsafe_allow_html=True)
for b in bad[:6]:
    with st.expander(f"{b['weekday']} {b['date']:%d %b} · {b['label']} · {b['n']}"):
        for rid in dict.fromkeys(b["review_ids"]):
            views.review_card(conn, place["name"], rid)


# ---------------- 8 · bottom bar ----------------

bottom_nav()

# Scroll-spy: highlight the tab of the section on screen (runs in the parent page).
st.iframe("""<script>
const doc = window.parent.document;
function spy() {
  const tabs = doc.querySelectorAll('#rr-tabs a');
  if (!tabs.length) return;
  let current = tabs[0].dataset.t;
  for (const a of tabs) {
    const sec = doc.getElementById(a.dataset.t);
    if (sec && sec.getBoundingClientRect().top < 140) current = a.dataset.t;
  }
  tabs.forEach(a => a.classList.toggle('active', a.dataset.t === current));
}
if (!window.parent.__rrSpy) { doc.addEventListener('scroll', spy, true); window.parent.__rrSpy = true; }
spy();
</script>""", height=1)
