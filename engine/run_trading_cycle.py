"""Main CLI orchestrator for the A-share AI Quest trading engine.

Usage:
    python engine/run_trading_cycle.py --mode init
    python engine/run_trading_cycle.py --mode auto
    python engine/run_trading_cycle.py --mode close --force-trading-day
    python engine/run_trading_cycle.py --mode patrol --dry-run
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

from engine.accounting import (  # noqa: E402
    OrderRejectedError,
    accrue_repo_interest,
    create_empty_portfolio,
    execute_buy,
    execute_sell,
    mark_to_market,
    round_cent,
    to_dec,
    unlock_t_plus_1,
)
from engine.calendar_cn import is_trading_day, parse_quote_date  # noqa: E402
from engine.config import DATA_DIR, get_all_symbols, get_universe_map, load_config  # noqa: E402
from engine.gamification import evaluate_gamification  # noqa: E402
from engine.market_data import (  # noqa: E402
    MarketDataError,
    Quote,
    cross_check_sources,
    fetch_quotes_with_failover,
    now_bjt,
    now_bjt_iso,
)
from engine.strategy import (  # noqa: E402
    build_initial_orders,
    evaluate_trading_signals,
    generate_market_commentary,
)

PORTFOLIO_PATH = DATA_DIR / "portfolio.json"
TRADES_PATH = DATA_DIR / "trades.json"
NAV_PATH = DATA_DIR / "nav_history.json"
BRIEFS_PATH = DATA_DIR / "daily_briefs.json"
ACHIEVEMENTS_PATH = DATA_DIR / "achievements.json"
SNAPSHOT_PATH = DATA_DIR / "market_snapshot.json"
WEB_DATA_DIR = ROOT_DIR / "web" / "public" / "data"


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def _save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def sync_data_to_web() -> None:
    """Mirror data/*.json into web/public/data/ using safe file copies."""
    WEB_DATA_DIR.mkdir(parents=True, exist_ok=True)
    for src in DATA_DIR.glob("*.json"):
        shutil.copy2(src, WEB_DATA_DIR / src.name)


def _save_market_snapshot(
    quotes: dict[str, Quote],
    source_used: str,
    audit_log: list[dict[str, Any]],
    universe_map: dict[str, dict[str, Any]],
    checks: dict[str, Any] | None = None,
) -> dict[str, Any]:
    snap_quotes = {}
    for sym, q in quotes.items():
        meta = universe_map.get(sym, {})
        asset_type = meta.get("asset_type", "etf")
        snap_quotes[sym] = {
            **q.to_dict(),
            "asset_type": asset_type,
            "bucket": meta.get("bucket", ""),
            "lot_cost_cny": str(round_cent(q.price * Decimal("100"))) if asset_type == "etf" else None,
            "cross_check": checks.get(sym) if checks else None,
        }
    snapshot = {
        "fetched_at": now_bjt_iso(),
        "source_used": source_used,
        "cross_check_enabled": bool(checks),
        "cross_check_all_ok": all(c.get("status") == "OK" for c in checks.values()) if checks else None,
        "audit_log": audit_log,
        "quotes": snap_quotes,
    }
    _save_json(SNAPSHOT_PATH, snapshot)
    return snapshot


def _resolve_session(mode: str) -> str:
    if mode in ("init", "midday", "close", "patrol"):
        return mode
    now = now_bjt()
    hhmm = now.hour * 100 + now.minute
    if hhmm < 1300:
        return "midday"
    if hhmm >= 1455:
        return "close"
    return "patrol"


def _upsert_nav_row(
    nav_history: list[dict[str, Any]],
    portfolio: dict[str, Any],
    quotes: dict[str, Quote],
    trade_date_str: str,
    session: str,
) -> None:
    hs300_q = quotes.get("sh000300")
    sse_q = quotes.get("sh000001")
    hs300_close = hs300_q.price if hs300_q else Decimal("0")
    sse_close = sse_q.price if sse_q else Decimal("0")

    base_hs300 = (
        to_dec(nav_history[0]["hs300_close"])
        if nav_history and nav_history[0]["trade_date"] != trade_date_str
        else hs300_close
    )
    hs300_nav = (
        (hs300_close / base_hs300).quantize(Decimal("0.0001"))
        if base_hs300 > 0 and hs300_close > 0
        else Decimal("1.0000")
    )
    port_nav = to_dec(portfolio["nav"])
    excess_pct = round_cent((port_nav - hs300_nav) * Decimal("100"))

    row = {
        "trade_date": trade_date_str,
        "session": session,
        "updated_at": now_bjt_iso(),
        "total_assets": portfolio["total_assets"],
        "net_assets_after_exit_fee": portfolio["net_assets_after_exit_fee"],
        "cash": portfolio["cash"],
        "nav": portfolio["nav"],
        "net_nav": portfolio["net_nav"],
        "daily_pnl": portfolio["today_pnl"],
        "daily_return_pct": portfolio["today_return_pct"],
        "cumulative_return_pct": portfolio["cumulative_return_pct"],
        "hs300_close": f"{hs300_close:.2f}",
        "hs300_day_pct": f"{hs300_q.change_pct:.2f}" if hs300_q else "0.00",
        "hs300_nav": f"{hs300_nav:.4f}",
        "sse_close": f"{sse_close:.2f}",
        "sse_day_pct": f"{sse_q.change_pct:.2f}" if sse_q else "0.00",
        "excess_return_pct": f"{excess_pct:.2f}",
    }

    for i, existing in enumerate(nav_history):
        if existing.get("trade_date") == trade_date_str:
            nav_history[i] = row
            return
    nav_history.append(row)
    nav_history.sort(key=lambda r: r["trade_date"])


def _append_error_brief(error_msg: str, session: str) -> None:
    briefs: list[dict[str, Any]] = _load_json(BRIEFS_PATH, [])
    brief = {
        "id": f"B{now_bjt().strftime('%Y%m%d%H%M%S')}-ERR",
        "trade_date": now_bjt().date().isoformat(),
        "created_at": now_bjt_iso(),
        "session": session,
        "status": "ERROR",
        "title": "行情接口异常 · 本轮拒绝交易",
        "summary": f"严格遵守真实行情红线，未编造任何价格。错误详情：{error_msg}",
        "trades_count": 0,
        "trade_ids": [],
        "total_fees": "0.00",
        "repo_interest": "0.00",
        "data_source": "error",
        "indices": {},
    }
    briefs.insert(0, brief)
    _save_json(BRIEFS_PATH, briefs[:200])
    sync_data_to_web()


def _build_indices_summary(quotes: dict[str, Quote]) -> dict[str, Any]:
    out = {}
    for sym in ("sh000001", "sz399006", "sh000688", "sh000300"):
        q = quotes.get(sym)
        if q is not None:
            out[sym] = {
                "name": q.name,
                "price": f"{q.price:.2f}",
                "change_pct": f"{q.change_pct:.2f}",
                "change_amount": f"{q.change_amount:.2f}",
                "quote_time": q.quote_time,
            }
    return out


def _execute_orders(
    orders: list[dict[str, Any]],
    portfolio: dict[str, Any],
    trades: list[dict[str, Any]],
    quotes: dict[str, Quote],
    universe_map: dict[str, dict[str, Any]],
    config: dict[str, Any],
    trade_date_str: str,
    session: str,
) -> tuple[list[dict[str, Any]], list[str]]:
    executed: list[dict[str, Any]] = []
    rejected: list[str] = []
    # Execute SELLs before BUYs so freed cash is immediately usable
    ordered = sorted(orders, key=lambda o: 0 if o["side"] == "SELL" else 1)
    for intent in ordered:
        sym = intent["symbol"]
        q = quotes.get(sym)
        meta = universe_map.get(sym, {})
        if q is None:
            rejected.append(f"{sym}: missing live quote")
            continue
        try:
            if intent["side"] == "BUY":
                rec = execute_buy(
                    portfolio,
                    trades,
                    q,
                    int(intent["lots"]),
                    meta,
                    config,
                    trade_date_str,
                    session,
                    intent["rule_code"],
                    intent["reason"],
                )
            else:
                rec = execute_sell(
                    portfolio,
                    trades,
                    q,
                    int(intent["lots"]),
                    meta,
                    config,
                    trade_date_str,
                    session,
                    intent["rule_code"],
                    intent["reason"],
                )
            executed.append(rec)
        except OrderRejectedError as exc:
            rejected.append(str(exc))
    return executed, rejected


def run_init(config: dict[str, Any], reset_confirm: bool, dry_run: bool) -> int:
    if PORTFOLIO_PATH.exists() and not reset_confirm and not dry_run:
        print("portfolio.json 已存在。为防止误覆盖真实账本，如需重开请显式传入 --reset-confirm。")
        return 2

    symbols = get_all_symbols(config)
    universe_map = get_universe_map(config)
    max_diff_pct = to_dec(config.get("data_sources", {}).get("cross_check_max_diff_pct", "0.005"))

    print("正在拉取真实 A 股行情并执行腾讯 vs 东方财富交叉校验...")
    report = cross_check_sources(
        symbols,
        primary_source="tencent",
        secondary_source="eastmoney",
        max_diff_pct=max_diff_pct,
        config=config,
    )
    if not report["all_ok"]:
        raise MarketDataError(f"Primary/secondary price mismatch detected: {report['checks']}")

    quotes: dict[str, Quote] = report["primary"]
    checks = report["checks"]
    audit_log = [
        {"source": "tencent", "status": "ok", "count": len(quotes)},
        {"source": "eastmoney", "status": "ok", "count": len(report["secondary"])},
    ]

    trade_date = parse_quote_date(quotes)
    trade_date_str = trade_date.isoformat()

    portfolio = create_empty_portfolio(config, start_date=trade_date_str)
    portfolio["data_source"] = "tencent"
    trades: list[dict[str, Any]] = []
    nav_history: list[dict[str, Any]] = []
    briefs: list[dict[str, Any]] = []

    orders = build_initial_orders(to_dec(portfolio["cash"]), quotes, config)
    executed, rejected = _execute_orders(
        orders, portfolio, trades, quotes, universe_map, config, trade_date_str, "init"
    )
    if rejected:
        print(f"建仓部分被拦截: {rejected}")

    portfolio["trading_days_count"] = 1
    portfolio["last_trade_date"] = trade_date_str
    mark_to_market(portfolio, quotes, config, prev_close_assets=to_dec(portfolio["initial_capital"]))
    _upsert_nav_row(nav_history, portfolio, quotes, trade_date_str, "init")

    achievements = evaluate_gamification(portfolio, trades, nav_history, quotes, config)
    commentary = generate_market_commentary(
        quotes, portfolio, executed, "首日 ¥10,000.00 三仓真实行情建仓完成", None
    )

    briefs.append(
        {
            "id": f"B{trade_date_str.replace('-', '')}-INIT",
            "trade_date": trade_date_str,
            "created_at": now_bjt_iso(),
            "session": "init",
            "status": "TRADED",
            "title": "Lv.1 新手起航 · ¥10,000 真实行情初始建仓",
            "summary": commentary,
            "trades_count": len(executed),
            "trade_ids": [t["id"] for t in executed],
            "total_fees": portfolio["cumulative_fees"],
            "repo_interest": "0.00",
            "data_source": "tencent",
            "indices": _build_indices_summary(quotes),
        }
    )

    if dry_run:
        print("[DRY-RUN] 未写入账本文件。模拟建仓结果：")
        print(json.dumps(portfolio, ensure_ascii=False, indent=2))
        return 0

    _save_market_snapshot(quotes, "tencent", audit_log, universe_map, checks=checks)
    _save_json(PORTFOLIO_PATH, portfolio)
    _save_json(TRADES_PATH, trades)
    _save_json(NAV_PATH, nav_history)
    _save_json(BRIEFS_PATH, briefs)
    _save_json(ACHIEVEMENTS_PATH, achievements)
    sync_data_to_web()

    print(f"✅ 首日真实建仓完成（行情日期：{trade_date_str}，主源：tencent，交叉校验全部通过）")
    print(f"   成交笔数：{len(executed)} | 累计实扣税费：¥{portfolio['cumulative_fees']}")
    print(f"   总资产：¥{portfolio['total_assets']} | 扣预估卖出费净值：¥{portfolio['net_assets_after_exit_fee']} | 剩余现金垫：¥{portfolio['cash']}")
    print(f"   当前等级：Lv.{achievements['level']} {achievements['title']} | 已解锁徽章：{achievements['unlocked_count']}/{achievements['total_badges']}")
    return 0


def run_cycle(config: dict[str, Any], mode: str, force_trading_day: bool, dry_run: bool) -> int:
    session = _resolve_session(mode)
    today = now_bjt().date()
    if not force_trading_day and not is_trading_day(today):
        print(f"📅 今日 {today.isoformat()} 非 A 股交易日（周末或法定节假日），跳过本次自动交易循环。")
        return 0

    if not PORTFOLIO_PATH.exists():
        print("尚未初始化账本，请先运行: python engine/run_trading_cycle.py --mode init")
        return 2

    symbols = get_all_symbols(config)
    universe_map = get_universe_map(config)

    try:
        quotes, source_used, audit_log = fetch_quotes_with_failover(symbols, config=config)
    except MarketDataError as exc:
        print(f"❌ 真实行情拉取失败: {exc}", file=sys.stderr)
        if not dry_run:
            _append_error_brief(str(exc), session)
        return 1

    trade_date = parse_quote_date(quotes)
    trade_date_str = trade_date.isoformat()

    portfolio = _load_json(PORTFOLIO_PATH, {})
    trades: list[dict[str, Any]] = _load_json(TRADES_PATH, [])
    nav_history: list[dict[str, Any]] = _load_json(NAV_PATH, [])
    briefs: list[dict[str, Any]] = _load_json(BRIEFS_PATH, [])
    prev_achievements: dict[str, Any] = _load_json(ACHIEVEMENTS_PATH, {})

    # Determine previous trading day's total assets for accurate today P&L
    prev_rows = [r for r in nav_history if r.get("trade_date", "") < trade_date_str]
    prev_close_assets = to_dec(prev_rows[-1]["total_assets"]) if prev_rows else to_dec(portfolio["initial_capital"])

    # Step 1: T+1 unlock if entering a new trading date
    unlocked = unlock_t_plus_1(portfolio, trade_date_str)
    if unlocked:
        print(f"🔓 T+1 自动解锁 {len(unlocked)} 只持仓份额。")

    # Step 2: Pre-trade mark-to-market
    mark_to_market(portfolio, quotes, config, prev_close_assets=prev_close_assets)

    # Step 3: Strategy decision
    orders, patrol_status = evaluate_trading_signals(portfolio, quotes, config)

    # Step 4: Execute valid orders
    executed, rejected = _execute_orders(
        orders, portfolio, trades, quotes, universe_map, config, trade_date_str, session
    )
    if rejected:
        print(f"⚠️ 部分委托被规则拦截: {rejected}")

    if executed:
        portfolio["consecutive_hold_patrols"] = 0
    else:
        portfolio["consecutive_hold_patrols"] = int(portfolio.get("consecutive_hold_patrols", 0)) + 1

    # Step 5: Close session GC001 reverse repo overnight interest
    repo_event = None
    if session == "close" and "sh204001" in quotes:
        repo_event = accrue_repo_interest(portfolio, trades, quotes["sh204001"], trade_date, config, session=session)

    # Step 6: Post-trade mark-to-market & NAV history update
    portfolio["last_trade_date"] = trade_date_str
    mark_to_market(portfolio, quotes, config, prev_close_assets=prev_close_assets)
    _upsert_nav_row(nav_history, portfolio, quotes, trade_date_str, session)
    portfolio["trading_days_count"] = len(nav_history)

    # Step 7: Gamification evaluation
    achievements = evaluate_gamification(
        portfolio, trades, nav_history, quotes, config, prev_achievements=prev_achievements
    )

    # Step 8: Daily brief
    all_events = executed + ([repo_event] if repo_event else [])
    commentary = generate_market_commentary(quotes, portfolio, executed, patrol_status, repo_event)
    status_tag = "TRADED" if executed else ("REPO" if repo_event else "HOLD")
    session_label = {"midday": "11:35 午盘巡检", "close": "15:35 收盘结算", "patrol": "盘中巡检"}.get(session, session)

    brief = {
        "id": f"B{trade_date_str.replace('-', '')}-{now_bjt().strftime('%H%M%S')}",
        "trade_date": trade_date_str,
        "created_at": now_bjt_iso(),
        "session": session,
        "status": status_tag,
        "title": f"{session_label} · {patrol_status}" if not repo_event else f"{session_label} · 含 GC001 逆回购生息",
        "summary": commentary,
        "trades_count": len(executed),
        "trade_ids": [t["id"] for t in all_events],
        "total_fees": f"{sum((to_dec(t['total_fee']) for t in executed), Decimal('0.00')):.2f}",
        "repo_interest": repo_event["net_cash_delta"] if repo_event else "0.00",
        "data_source": source_used,
        "rejected": rejected,
        "indices": _build_indices_summary(quotes),
    }
    briefs.insert(0, brief)

    if dry_run:
        print(f"[DRY-RUN] 巡检完成 ({session_label}, source={source_used}):")
        print(commentary)
        return 0

    _save_market_snapshot(quotes, source_used, audit_log, universe_map)
    _save_json(PORTFOLIO_PATH, portfolio)
    _save_json(TRADES_PATH, trades)
    _save_json(NAV_PATH, nav_history)
    _save_json(BRIEFS_PATH, briefs[:200])
    _save_json(ACHIEVEMENTS_PATH, achievements)
    sync_data_to_web()

    print(f"✅ {session_label} 完成 | 数据源: {source_used} | 总资产: ¥{portfolio['total_assets']} | 当日盈亏: ¥{portfolio['today_pnl']} ({portfolio['today_return_pct']}%)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Run A-share AI Quest trading cycle.")
    parser.add_argument(
        "--mode",
        choices=["auto", "init", "midday", "close", "patrol"],
        default="auto",
        help="Cycle mode (default: auto).",
    )
    parser.add_argument(
        "--force-trading-day",
        action="store_true",
        help="Run even if today is a weekend or statutory holiday.",
    )
    parser.add_argument(
        "--reset-confirm",
        action="store_true",
        help="Allow --mode init to overwrite an existing portfolio.json.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simulate cycle without writing data/*.json.",
    )
    args = parser.parse_args()

    config = load_config()
    if args.mode == "init":
        return run_init(config, reset_confirm=args.reset_confirm, dry_run=args.dry_run)
    return run_cycle(config, mode=args.mode, force_trading_day=args.force_trading_day, dry_run=args.dry_run)


if __name__ == "__main__":
    raise SystemExit(main())
