"""Metric tests on a small hand-made database, so every number is checkable by hand."""

from datetime import date, timedelta

import pytest

from src import db, metrics

AS_OF = date(2026, 11, 25)


def add(conn, rid, days_ago, stars, neg=(), pos=(), text=True):
    when = (AS_OF - timedelta(days=days_ago)).isoformat() + "T12:00:00.000Z"
    conn.execute("INSERT INTO reviews (review_id, place_id, stars, text, published_at, has_text) "
                 "VALUES (?, 'P', ?, ?, ?, ?)", (rid, stars, "x" if text else None, when, int(text)))
    for a in neg:
        conn.execute("INSERT INTO aspects VALUES (?, ?, 'neg', 'q')", (rid, a))
    for a in pos:
        conn.execute("INSERT INTO aspects VALUES (?, ?, 'pos', 'q')", (rid, a))


@pytest.fixture
def conn(tmp_path):
    c = db.connect(tmp_path / "m.db")
    c.execute("INSERT INTO places (place_id, name, total_score, reviews_count) VALUES ('P', 'Test', 4.2, 999)")
    # Last 30 days: 6 reviews, avg (5+5+4+2+1+3)/6 = 3.33, 3 bad (1–3★)
    add(c, "a1", 1, 5, pos=["food_taste"])
    add(c, "a2", 2, 5, pos=["food_taste", "staff"])
    add(c, "a3", 3, 4, neg=["wait_time"], pos=["food_taste"])
    add(c, "a4", 5, 2, neg=["wait_time", "staff"])
    add(c, "a5", 8, 1, neg=["wait_time"])
    add(c, "a6", 10, 3, neg=["portion_value"])
    # Previous 30 days: 2 reviews, avg 4.5
    add(c, "b1", 35, 5)
    add(c, "b2", 40, 4, neg=["staff"])
    # Baseline 90 days before the window (days 30–119): b1, b2 + 2 more
    add(c, "c1", 80, 5)
    add(c, "c2", 110, 2, neg=["wait_time"])
    c.commit()
    return c


def test_summary_numbers(conn):
    s = metrics.summary(conn, "P", AS_OF)
    assert s.last["n"] == 6 and s.last["avg"] == 3.33 and s.last["bad"] == 3
    assert s.prev["n"] == 2 and s.prev["avg"] == 4.5
    assert s.change == pytest.approx(-1.17)
    assert s.bad_share == 0.5
    assert s.normal_n == 4 and s.normal_bad_share == 0.25   # 1 bad of 4 (c2)


def test_window_widens_when_few_complaints(conn):
    w = metrics.choose_window(conn, "P", AS_OF)
    # only 5 complaints in 30 days (< 10), 7 in 90 days, 7 in 12 months -> falls back to 12 months
    assert w.days == 365 and w.widened and "fewer than 10" in w.reason


def test_window_stays_30_days_when_enough(conn, monkeypatch):
    monkeypatch.setattr(metrics, "MIN_COMPLAINTS", 5)
    w = metrics.choose_window(conn, "P", AS_OF)
    assert w.days == 30 and not w.widened
    # window starts 29 days ago (today included); data starts 110 days ago: 81 days of baseline
    assert w.baseline_start == AS_OF - timedelta(days=110)
    assert w.baseline_periods == pytest.approx(81 / 30)


def test_complaints_and_normal_month(conn, monkeypatch):
    monkeypatch.setattr(metrics, "MIN_COMPLAINTS", 5)
    w = metrics.choose_window(conn, "P", AS_OF)
    c = {x["aspect"]: x for x in metrics.complaints(conn, "P", w)}
    assert c["wait_time"]["n"] == 3 and c["wait_time"]["n_bad_reviews"] == 2
    assert c["wait_time"]["normal"] == round(1 / (81 / 30), 1)   # 1 complaint over 81 days
    assert c["staff"]["n"] == 1


def test_priorities_formula_a_and_b(conn, monkeypatch):
    monkeypatch.setattr(metrics, "MIN_COMPLAINTS", 5)
    w = metrics.choose_window(conn, "P", AS_OF)
    a = metrics.priorities(conn, "P", w, "A")
    assert [p.aspect for p in a] == ["wait_time"]          # only aspect with >= 2 complaints
    p = a[0]
    assert p.share == 3 / 4                                  # 3 of 4 complaining reviews
    assert p.drag == round(3.33 - (4 + 2 + 1) / 3, 2)
    # stars lost: a3 (5-4)/1 + a4 (5-2)/2 + a5 (5-1)/1 = 1 + 1.5 + 4
    assert p.stars_lost == 6.5
    assert p.evidence[0]["review_id"] == "a5"               # worst review first


def test_strengths_count_good_reviews_with_text(conn):
    w = metrics.choose_window(conn, "P", AS_OF)
    s = metrics.strengths(conn, "P", w)
    assert s["good_with_text"] == 6                         # a1 a2 a3 b1 b2 c1 (12-month window)
    assert s["items"][0]["aspect"] == "food_taste" and s["items"][0]["n"] == 3


def test_monthly_trend_flags_low_confidence(conn):
    t = metrics.monthly_trend(conn, "P", AS_OF)
    assert len(t) == 12 and t[-1]["month"] == "2026-11" and t[-1]["partial"]
    assert all(m["low_confidence"] for m in t)              # every month < 15 reviews
    assert t[-1]["label"] == "Nov"


def test_fmt_range():
    assert metrics.fmt_range(date(2026, 10, 27), date(2026, 11, 26)) == "27 Oct – 25 Nov"
    assert metrics.fmt_range(date(2025, 12, 1), date(2026, 1, 2)) == "1 Dec 2025 – 1 Jan 2026"


def test_by_weekday_uses_indian_time(conn):
    # a1 (24 Nov) and a5 (17 Nov) are both Tuesdays; 12:00 UTC = 17:30 IST, same day
    s, e = metrics.when_window(AS_OF)
    days = {d["day"]: d for d in metrics.by_weekday(conn, "P", s, e)}
    assert days["Tue"]["n"] == 2 and days["Tue"]["avg"] == 3   # 5★ and 1★
    assert sum(d["n"] for d in days.values()) == 10
    assert all(d["low_confidence"] for d in days.values())


def test_time_of_day_slots(conn):
    s, e = metrics.when_window(AS_OF)
    slots = {t["slot"]: t for t in metrics.by_time_of_day(conn, "P", s, e)}
    assert slots["Evening"]["n"] == 10          # every fake review is 12:00 UTC = 17:30 IST


def test_bad_days_need_two_complaints_same_topic(conn):
    s, e = metrics.when_window(AS_OF)
    assert metrics.bad_days(conn, "P", s, e) == []
    # a second wait-time complaint on the same day as a4 (5 days ago)
    conn.execute("INSERT INTO reviews (review_id, place_id, stars, text, published_at, has_text) "
                 "VALUES ('a4b', 'P', 1, 'x', ?, 1)", ((AS_OF - timedelta(days=5)).isoformat() + "T08:00:00.000Z",))
    conn.execute("INSERT INTO aspects VALUES ('a4b', 'wait_time', 'neg', 'q')")
    days = metrics.bad_days(conn, "P", s, e)
    assert len(days) == 1 and days[0]["aspect"] == "wait_time" and days[0]["n"] == 2
    assert set(days[0]["review_ids"]) == {"a4", "a4b"}


def test_best_and_worst_skip_small_buckets():
    rows = [{"day": "Mon", "bad_share": 0.1, "low_confidence": False},
            {"day": "Tue", "bad_share": 0.5, "low_confidence": True},
            {"day": "Wed", "bad_share": 0.3, "low_confidence": False}]
    best, worst = metrics.best_and_worst(rows)
    assert best["day"] == "Mon" and worst["day"] == "Wed"
    assert metrics.best_and_worst(rows[:2]) == (None, None)


def test_day_time_grid_counts(conn):
    s, e = metrics.when_window(AS_OF)
    grid = metrics.day_time_grid(conn, "P", s, e)
    assert len(grid) == 7 and len(grid[0]) == 5
    tue_evening = grid[1][2]                      # a1 (5★) and a5 (1★), both 17:30 IST
    assert tue_evening == {"n": 2, "bad": 1}
    assert sum(c["n"] for row in grid for c in row) == 10
