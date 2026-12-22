"""Live A-share market quote probe script (Stage 2 verification).

Usage:
    python engine/probe_quotes.py
    python engine/probe_quotes.py --source sina --no-cross-check
    python engine/probe_quotes.py --save-snapshot
"""

from __future__ import annotations

import argparse
import json
import sys
from decimal import Decimal
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

from engine.config import DATA_DIR, get_all_symbols, get_universe_map, load_config  # noqa: E402
from engine.market_data import (  # noqa: E402
    cross_check_sources,
    fetch_quotes_by_source,
    fetch_quotes_with_failover,
    now_bjt_iso,
)

BUCKET_LABELS = {
    "index": "大盘指数",
    "aggressive": "激进进攻仓",
    "core": "稳健中军仓",
    "defensive": "安全压舱仓",
    "repo": "逆回购利率",
}


def _fmt_price(val: Decimal, asset_type: str) -> str:
    if asset_type == "index":
        return f"{val:.2f}"
    if asset_type == "repo":
        return f"{val:.3f}%"
    return f"{val:.3f}"


def _fmt_opt(val: Decimal | None, asset_type: str) -> str:
    if val is None:
        return "-"
    return _fmt_price(val, asset_type)


def main() -> int:
    parser = argparse.ArgumentParser(description="Probe real-time A-share market quotes.")
    parser.add_argument(
        "--source",
        choices=["auto", "tencent", "eastmoney", "sina"],
        default="auto",
        help="Quote source (default: auto failover starting with Tencent).",
    )
    parser.add_argument(
        "--no-cross-check",
        action="store_true",
        help="Disable primary vs secondary source cross-check.",
    )
    parser.add_argument(
        "--save-snapshot",
        action="store_true",
        help="Save probe result to data/market_snapshot.json.",
    )
    args = parser.parse_args()

    cfg = load_config()
    symbols = get_all_symbols(cfg)
    universe_map = get_universe_map(cfg)
    max_diff_pct = Decimal(str(cfg.get("data_sources", {}).get("cross_check_max_diff_pct", 0.005)))

    checks = {}
    audit_log = []

    if args.source == "auto" and not args.no_cross_check:
        report = cross_check_sources(
            symbols,
            primary_source="tencent",
            secondary_source="eastmoney",
            max_diff_pct=max_diff_pct,
            config=cfg,
        )
        quotes = report["primary"]
        source_used = "tencent"
        checks = report["checks"]
        all_ok = report["all_ok"]
        audit_log = [
            {"source": "tencent", "status": "ok", "count": len(quotes)},
            {"source": "eastmoney", "status": "ok", "count": len(report["secondary"])},
        ]
    elif args.source == "auto":
        quotes, source_used, audit_log = fetch_quotes_with_failover(symbols, config=cfg)
        all_ok = True
    else:
        quotes = fetch_quotes_by_source(symbols, args.source, universe_map=universe_map)
        source_used = args.source
        all_ok = True
        audit_log = [{"source": args.source, "status": "ok", "count": len(quotes)}]

    print("=" * 126)
    print(f"A股实时行情探针 | 抓取时间(北京时间): {now_bjt_iso()} | 主源: {source_used} | 交叉校验: {'启用(tencent vs eastmoney)' if checks else '关闭'}")
    print("=" * 126)
    header = (
        f"{'代码':<10} {'名称':<14} {'分组':<10} {'最新价':>10} {'昨收':>10} "
        f"{'涨跌幅':>8} {'1手成本':>9} {'涨停/跌停':>17} {'行情时间戳':<20} {'状态/校验':<14}"
    )
    print(header)
    print("-" * 126)

    snapshot_quotes = {}
    for sym in symbols:
        q = quotes[sym]
        meta = universe_map.get(sym, {})
        asset_type = meta.get("asset_type", "etf")
        bucket = BUCKET_LABELS.get(meta.get("bucket", ""), meta.get("bucket", "-"))

        price_str = _fmt_price(q.price, asset_type)
        prev_str = _fmt_price(q.prev_close, asset_type)
        pct_str = f"{q.change_pct:+.2f}%"
        lot_cost = f"¥{(q.price * Decimal('100')):.2f}" if asset_type == "etf" else "-"
        if q.limit_up is not None and q.limit_down is not None:
            limits = f"{_fmt_opt(q.limit_up, asset_type)}/{_fmt_opt(q.limit_down, asset_type)}"
        else:
            limits = "-"

        if q.is_suspended:
            status = "停牌/无价"
        elif sym in checks:
            chk = checks[sym]
            if chk["status"] == "OK":
                status = f"OK(Δ{chk['abs_diff']})"
            else:
                status = f"DIFF({chk['rel_diff_pct']}%)"
        else:
            status = "LIVE"

        print(
            f"{sym:<10} {q.name:<14} {bucket:<10} {price_str:>10} {prev_str:>10} "
            f"{pct_str:>8} {lot_cost:>9} {limits:>17} {q.quote_time:<20} {status:<14}"
        )

        snapshot_quotes[sym] = {
            **q.to_dict(),
            "asset_type": asset_type,
            "bucket": meta.get("bucket", ""),
            "lot_cost_cny": str((q.price * Decimal("100")).quantize(Decimal("0.01"))) if asset_type == "etf" else None,
            "cross_check": checks.get(sym),
        }

    print("=" * 126)
    print(f"数据源审计: {json.dumps(audit_log, ensure_ascii=False)}")
    if checks:
        print(f"交叉校验总结: {'全部通过 ✅' if all_ok else '存在偏差 ⚠️'}")

    if args.save_snapshot:
        out_path = DATA_DIR / "market_snapshot.json"
        payload = {
            "fetched_at": now_bjt_iso(),
            "source_used": source_used,
            "cross_check_enabled": bool(checks),
            "cross_check_all_ok": all_ok,
            "audit_log": audit_log,
            "quotes": snapshot_quotes,
        }
        out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"已保存实时快照到: {out_path}")

    return 0 if all_ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
