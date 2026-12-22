"""3-bucket dynamic strategy & explainable AI commentary module."""

from __future__ import annotations

import json
import os
import urllib.request
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from engine.accounting import (
    LOT_SIZE,
    calculate_fees,
    check_order_tradable,
    round_cent,
    to_dec,
)
from engine.config import get_universe_map
from engine.market_data import Quote


def _lot_cost_with_fee(price: Decimal, asset_type: str, fee_cfg: dict[str, Any]) -> Decimal:
    gross = round_cent(price * Decimal(LOT_SIZE))
    fee = calculate_fees(asset_type, "BUY", gross, fee_cfg)["total_fee"]
    return gross + fee


def _allocate_bucket_lots(
    symbols: list[str],
    budget: Decimal,
    quotes: dict[str, Quote],
    universe_map: dict[str, dict[str, Any]],
    fee_cfg: dict[str, Any],
) -> dict[str, int]:
    """Allocate integer lots across symbols in a bucket staying within budget."""
    tradable: list[str] = []
    unit_cost: dict[str, Decimal] = {}
    for sym in symbols:
        q = quotes.get(sym)
        meta = universe_map.get(sym, {})
        if q is None or q.price <= 0:
            continue
        ok, _ = check_order_tradable(q, "BUY", meta)
        if not ok:
            continue
        asset_type = meta.get("asset_type", "etf")
        tradable.append(sym)
        unit_cost[sym] = _lot_cost_with_fee(q.price, asset_type, fee_cfg)

    if not tradable:
        return {}

    lots_map = {sym: 0 for sym in tradable}
    spent = Decimal("0.00")
    sub_target = budget / Decimal(len(tradable))

    # First pass: floor-allocate equal sub-target per ETF
    for sym in tradable:
        cost = unit_cost[sym]
        if cost <= 0:
            continue
        n = int(sub_target // cost)
        if n > 0 and spent + cost * n <= budget:
            lots_map[sym] = n
            spent += cost * n

    # Second pass: greedily top up the most underweight affordable ETF
    while True:
        remaining = budget - spent
        candidates = [s for s in tradable if unit_cost[s] <= remaining]
        if not candidates:
            break
        candidates.sort(key=lambda s: (lots_map[s] * unit_cost[s], unit_cost[s]))
        pick = candidates[0]
        lots_map[pick] += 1
        spent += unit_cost[pick]

    return {s: n for s, n in lots_map.items() if n > 0}


def build_initial_orders(
    cash: Decimal,
    quotes: dict[str, Quote],
    config: dict[str, Any],
) -> list[dict[str, Any]]:
    """Build deterministic initial 3-bucket (40/35/25) integer-lot BUY orders."""
    buckets_cfg = config.get("buckets", {})
    universe_map = get_universe_map(config)
    fee_cfg = config.get("fees", {})

    agg_target = round_cent(cash * to_dec(buckets_cfg["aggressive"]["target_weight"]))
    core_target = round_cent(cash * to_dec(buckets_cfg["core"]["target_weight"]))
    def_target = round_cent(cash * to_dec(buckets_cfg["defensive"]["target_weight"]))
    min_cash = to_dec(buckets_cfg["defensive"].get("min_cash_cushion", "1000.00"))
    # Keep a small extra buffer so fee rounding never dips cash below ¥1,000 GC001 threshold
    cash_reserve = min_cash + Decimal("50.00")
    def_etf_budget = max(Decimal("0.00"), def_target - cash_reserve)

    orders: list[dict[str, Any]] = []
    plan = [
        ("aggressive", agg_target, "激进进攻仓(目标40%)初始等权建仓"),
        ("core", core_target, "稳健中军仓(目标35%)初始均衡建仓"),
        ("defensive", def_etf_budget, f"安全压舱仓(目标25%，预留现金垫≥¥{min_cash:.0f})初始建仓"),
    ]

    for bkey, budget, prefix in plan:
        symbols = [s.lower() for s in buckets_cfg[bkey]["symbols"]]
        lots_map = _allocate_bucket_lots(symbols, budget, quotes, universe_map, fee_cfg)
        for sym in symbols:
            lots = lots_map.get(sym, 0)
            if lots <= 0:
                continue
            q = quotes[sym]
            meta = universe_map.get(sym, {})
            est_gross = round_cent(q.price * Decimal(lots * LOT_SIZE))
            orders.append(
                {
                    "symbol": sym,
                    "side": "BUY",
                    "lots": lots,
                    "rule_code": "RULE_INIT_ALLOCATION",
                    "reason": (
                        f"{prefix}：按实时价 ¥{q.price:.3f}（当日 {q.change_pct:+.2f}%）"
                        f" 买入 {meta.get('name', q.name)} {lots}手({lots * LOT_SIZE}股)，约 ¥{est_gross:.2f}"
                    ),
                }
            )
    return orders


def evaluate_trading_signals(
    portfolio: dict[str, Any],
    quotes: dict[str, Quote],
    config: dict[str, Any],
) -> tuple[list[dict[str, Any]], str]:
    """Evaluate stop-loss, take-profit, and rebalance rules on live marked portfolio.

    Returns (order_intents, status_summary).
    """
    rules = config.get("rules", {})
    stop_loss_pct = to_dec(rules.get("stop_loss_aggressive_pct", "-0.05")) * Decimal("100")
    tp_low_pct = to_dec(rules.get("take_profit_low_pct", "0.085")) * Decimal("100")
    tp_high_pct = to_dec(rules.get("take_profit_high_pct", "0.10")) * Decimal("100")
    rebalance_drift_pp = to_dec(rules.get("rebalance_drift_pct", "0.05")) * Decimal("100")

    universe_map = get_universe_map(config)
    buckets_cfg = config.get("buckets", {})
    fee_cfg = config.get("fees", {})
    min_cash = to_dec(buckets_cfg.get("defensive", {}).get("min_cash_cushion", "1000.00"))

    orders: list[dict[str, Any]] = []
    positions = portfolio.get("positions", {})

    # 1. Hard stop-loss on aggressive bucket holdings
    for sym, pos in positions.items():
        if pos.get("bucket") != "aggressive":
            continue
        avail = int(pos.get("available_lots", 0))
        net_pnl_pct = to_dec(pos.get("net_pnl_pct", "0"))
        q = quotes.get(sym)
        if q is None or avail <= 0:
            continue
        if net_pnl_pct <= stop_loss_pct:
            ok, _ = check_order_tradable(q, "SELL", universe_map.get(sym, {}))
            if not ok:
                continue
            orders.append(
                {
                    "symbol": sym,
                    "side": "SELL",
                    "lots": avail,
                    "rule_code": "RULE_STOP_LOSS",
                    "reason": (
                        f"触发激进仓硬止损纪律（阈值 {stop_loss_pct:.1f}%）："
                        f"{pos['name']} 当前净浮亏 {net_pnl_pct:.2f}%，现价 ¥{q.price:.3f}，"
                        f"卖出全部可卖仓位 {avail}手 转入现金垫避险"
                    ),
                }
            )

    # 2. Phased take-profit on aggressive & core holdings
    sold_symbols = {o["symbol"] for o in orders}
    for sym, pos in positions.items():
        if sym in sold_symbols or pos.get("bucket") not in ("aggressive", "core"):
            continue
        avail = int(pos.get("available_lots", 0))
        net_pnl_pct = to_dec(pos.get("net_pnl_pct", "0"))
        q = quotes.get(sym)
        if q is None or avail <= 0:
            continue
        sell_lots = 0
        tier = ""
        if net_pnl_pct >= tp_high_pct:
            sell_lots = max(1, avail // 2)
            tier = f"≥+{tp_high_pct:.1f}%，减持1/2锁定利润"
        elif net_pnl_pct >= tp_low_pct and avail >= 2:
            sell_lots = max(1, avail // 3)
            tier = f"+{tp_low_pct:.1f}%~+{tp_high_pct:.1f}%，减持1/3分批落袋"
        if sell_lots > 0:
            ok, _ = check_order_tradable(q, "SELL", universe_map.get(sym, {}))
            if not ok:
                continue
            orders.append(
                {
                    "symbol": sym,
                    "side": "SELL",
                    "lots": sell_lots,
                    "rule_code": "RULE_TAKE_PROFIT",
                    "reason": (
                        f"触发分批止盈纪律（{tier}）："
                        f"{pos['name']} 当前净浮盈 +{net_pnl_pct:.2f}%，现价 ¥{q.price:.3f}，"
                        f"卖出 {sell_lots}手（共可卖 {avail}手）"
                    ),
                }
            )

    if orders:
        return orders, f"触发风控/止盈纪律，拟执行 {len(orders)} 笔调仓指令"

    # 3. Bucket drift rebalancing (> 5 percentage points)
    total_assets = to_dec(portfolio.get("total_assets", "0"))
    buckets_state = portfolio.get("buckets", {})
    rebal_orders: list[dict[str, Any]] = []
    if total_assets > 0:
        for bkey in ("aggressive", "core"):
            bstate = buckets_state.get(bkey, {})
            drift = to_dec(bstate.get("drift_pp", "0"))
            label = bstate.get("label", bkey)
            target_pct = bstate.get("target_pct", "0")
            actual_pct = bstate.get("actual_pct", "0")

            if drift > rebalance_drift_pp:
                # Overweight -> trim largest / highest-gain available holding
                excess_rmb = total_assets * drift / Decimal("100")
                candidates = [
                    pos for pos in positions.values()
                    if pos.get("bucket") == bkey and int(pos.get("available_lots", 0)) > 0
                ]
                candidates.sort(
                    key=lambda p: (to_dec(p.get("net_pnl_pct", "0")), to_dec(p.get("market_value", "0"))),
                    reverse=True,
                )
                for pos in candidates:
                    if excess_rmb <= Decimal("0"):
                        break
                    sym = pos["symbol"]
                    q = quotes.get(sym)
                    if q is None or q.price <= 0:
                        continue
                    ok, _ = check_order_tradable(q, "SELL", universe_map.get(sym, {}))
                    if not ok:
                        continue
                    lot_val = q.price * Decimal(LOT_SIZE)
                    need_lots = int((excess_rmb / lot_val).to_integral_value(rounding=ROUND_HALF_UP))
                    sell_lots = min(int(pos["available_lots"]), max(1, need_lots))
                    rebal_orders.append(
                        {
                            "symbol": sym,
                            "side": "SELL",
                            "lots": sell_lots,
                            "rule_code": "RULE_REBALANCE",
                            "reason": (
                                f"触发再平衡纪律：{label}占比 {actual_pct}% 高于目标 {target_pct}% 达 +{drift:.2f}pp，"
                                f"高抛 {pos['name']} {sell_lots}手（现价 ¥{q.price:.3f}）回归目标配比"
                            ),
                        }
                    )
                    excess_rmb -= lot_val * sell_lots
            elif drift < -rebalance_drift_pp:
                # Underweight -> buy most pulled-back ETF using free cash above cushion
                free_cash = max(Decimal("0.00"), to_dec(portfolio.get("cash", "0")) - min_cash)
                deficit_rmb = min(free_cash, total_assets * abs(drift) / Decimal("100"))
                if deficit_rmb <= Decimal("0"):
                    continue
                b_symbols = [s.lower() for s in buckets_cfg.get(bkey, {}).get("symbols", [])]
                cands = []
                for sym in b_symbols:
                    q = quotes.get(sym)
                    meta = universe_map.get(sym, {})
                    if q is None or q.price <= 0:
                        continue
                    ok, _ = check_order_tradable(q, "BUY", meta)
                    if not ok:
                        continue
                    cost = _lot_cost_with_fee(q.price, meta.get("asset_type", "etf"), fee_cfg)
                    if cost <= deficit_rmb:
                        cands.append((q.change_pct, cost, sym, q, meta))
                cands.sort(key=lambda item: (item[0], item[1]))
                if cands:
                    _, cost, sym, q, meta = cands[0]
                    buy_lots = int(deficit_rmb // cost)
                    if buy_lots > 0:
                        rebal_orders.append(
                            {
                                "symbol": sym,
                                "side": "BUY",
                                "lots": buy_lots,
                                "rule_code": "RULE_REBALANCE",
                                "reason": (
                                    f"触发再平衡纪律：{label}占比 {actual_pct}% 低于目标 {target_pct}% 达 {drift:.2f}pp，"
                                    f"低吸 {meta.get('name', q.name)} {buy_lots}手（现价 ¥{q.price:.3f}）补齐配置"
                                ),
                            }
                        )

    if rebal_orders:
        return rebal_orders, f"触发三仓偏离再平衡纪律，拟执行 {len(rebal_orders)} 笔调仓指令"

    # 4. Quiet market -> zero-churn hold
    return [], "AI 巡检完毕：锁仓待涨"


def _optional_llm_brief(prompt: str) -> str | None:
    """Optional OpenAI-compatible commentary hook; strictly falls back if unconfigured."""
    api_key = os.getenv("AI_API_KEY", "").strip()
    base_url = os.getenv("AI_BASE_URL", "").strip().rstrip("/")
    model = os.getenv("AI_MODEL", "gpt-4o-mini").strip()
    if not api_key or not base_url:
        return None
    try:
        payload = json.dumps(
            {
                "model": model,
                "messages": [
                    {
                        "role": "system",
                        "content": "你是严谨的中国A股ETF模拟盘量化助手。只能引用提供的数据，严禁编造价格，输出不超过140字中文简评。",
                    },
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.2,
                "max_tokens": 220,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            f"{base_url}/chat/completions",
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            content = data["choices"][0]["message"]["content"].strip()
            return content or None
    except Exception:  # noqa: BLE001
        return None


def generate_market_commentary(
    quotes: dict[str, Quote],
    portfolio: dict[str, Any],
    executed_trades: list[dict[str, Any]],
    patrol_status: str,
    repo_event: dict[str, Any] | None,
) -> str:
    """Generate a grounded, exact-number Chinese patrol brief."""
    idx_parts = []
    for sym, label in (
        ("sh000001", "上证"),
        ("sz399006", "创业板"),
        ("sh000688", "科创50"),
        ("sh000300", "沪深300"),
    ):
        q = quotes.get(sym)
        if q is not None:
            idx_parts.append(f"{label} {q.price:.2f}（{q.change_pct:+.2f}%）")
    idx_text = "，".join(idx_parts) if idx_parts else "指数暂无快照"

    buckets = portfolio.get("buckets", {})
    b_text = " / ".join(
        f"{buckets[k]['label']}{buckets[k]['actual_pct']}%"
        for k in ("aggressive", "core", "defensive")
        if k in buckets
    )

    real_trades = [t for t in executed_trades if t.get("side") in ("BUY", "SELL")]
    if real_trades:
        action_text = f"本轮共成交 {len(real_trades)} 笔调仓，实扣税费 ¥{sum((to_dec(t['total_fee']) for t in real_trades), Decimal('0.00')):.2f}。"
    else:
        action_text = "未触发止损/止盈或超 5pp 偏离阈值，保持零换手以节省交易成本。"

    repo_text = ""
    if repo_event is not None:
        repo_text = f" 收盘已自动计提 GC001 隔夜利息 ¥{repo_event['net_cash_delta']}（{repo_event['interest_days']}天）。"

    det = (
        f"【盘面】{idx_text}。"
        f"【账户】总资产 ¥{portfolio['total_assets']}（净值 {portfolio['nav']}，累计净盈亏 ¥{portfolio['cumulative_net_pnl']}），"
        f"现金垫 ¥{portfolio['cash']}，当前配比 {b_text}。"
        f"【结论】{patrol_status}。{action_text}{repo_text}"
    )

    llm = _optional_llm_brief(det)
    return llm if llm else det
