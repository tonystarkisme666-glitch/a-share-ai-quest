"""Chinese A-share (SSE/SZSE) trading calendar utilities.

Weekends are always closed for A-shares (even on statutory makeup workdays).
Statutory holiday closures cover 2025, 2026, and 2027.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Mapping

from engine.market_data import Quote

def _date_range(start: str, end: str) -> set[date]:
    d0 = date.fromisoformat(start)
    d1 = date.fromisoformat(end)
    out: set[date] = set()
    cur = d0
    while cur <= d1:
        out.add(cur)
        cur += timedelta(days=1)
    return out


# Official SSE/SZSE weekday holiday closures (weekends handled automatically).
CN_MARKET_HOLIDAYS: frozenset[date] = frozenset(
    # 2025
    {date(2025, 1, 1), date(2025, 4, 4), date(2025, 6, 2)}
    | _date_range("2025-01-28", "2025-02-04")
    | _date_range("2025-05-01", "2025-05-05")
    | _date_range("2025-10-01", "2025-10-08")
    # 2026
    | {date(2026, 4, 6), date(2026, 6, 19), date(2026, 9, 25)}
    | _date_range("2026-01-01", "2026-01-02")
    | _date_range("2026-02-16", "2026-02-23")
    | _date_range("2026-05-01", "2026-05-05")
    | _date_range("2026-10-01", "2026-10-07")
    # 2027
    | {date(2027, 1, 1), date(2027, 4, 5), date(2027, 6, 9), date(2027, 9, 15)}
    | _date_range("2027-02-05", "2027-02-12")
    | _date_range("2027-05-03", "2027-05-05")
    | _date_range("2027-10-01", "2027-10-07")
)


def is_trading_day(d: date) -> bool:
    """Return True if d is a valid SSE/SZSE trading day."""
    if d.weekday() >= 5:
        return False
    return d not in CN_MARKET_HOLIDAYS


def next_trading_day(d: date) -> date:
    """Return the first trading day strictly after d."""
    cur = d + timedelta(days=1)
    while not is_trading_day(cur):
        cur += timedelta(days=1)
    return cur


def prev_trading_day(d: date) -> date:
    """Return the last trading day strictly before d."""
    cur = d - timedelta(days=1)
    while not is_trading_day(cur):
        cur -= timedelta(days=1)
    return cur


def repo_interest_days(d: date) -> int:
    """Return exact SSE GC001 actual fund occupancy calendar days for trade date d.

    Formula: (next_trading_day(next_trading_day(d)) - next_trading_day(d)).days
    - Normal Mon/Tue/Wed/Fri -> 1 day
    - Normal Thursday -> 3 days (Fri + Sat + Sun)
    - Pre-holiday dates automatically count the full holiday span.
    """
    t1 = next_trading_day(d)
    t2 = next_trading_day(t1)
    return (t2 - t1).days


def parse_quote_date(quotes: Mapping[str, Quote]) -> date:
    """Extract the most common real market date (YYYY-MM-DD) from live quotes."""
    counts: dict[str, int] = {}
    for q in quotes.values():
        ts = (q.quote_time or "").strip()
        if len(ts) >= 10 and ts[4] == "-" and ts[7] == "-":
            day_str = ts[:10]
            counts[day_str] = counts.get(day_str, 0) + 1
    if not counts:
        raise ValueError("Cannot determine market quote date: no valid quote_time found.")
    best = max(counts.items(), key=lambda kv: (kv[1], kv[0]))[0]
    return date.fromisoformat(best)
