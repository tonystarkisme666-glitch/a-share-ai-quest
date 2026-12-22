"""Gamification (RPG leveling, HP/shield, boss challenges & badges) driven by real ledger data."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from engine.accounting import round_cent, to_dec
from engine.market_data import Quote, now_bjt_iso

ENDLESS_TITLES = [
    "波段大师",
    "趋势行者",
    "量化先锋",
    "复利宗师",
    "策略传奇",
]


def _compute_level(
    initial_capital: Decimal,
    net_assets: Decimal,
    config: dict[str, Any],
) -> dict[str, Any]:
    profit = round_cent(net_assets - initial_capital)
    levels_cfg = config.get("levels", [])

    # Sort descending to find highest reached level among Lv.1-Lv.5
    sorted_levels = sorted(levels_cfg, key=lambda x: int(x["level"]))
    cur_level = 1
    cur_title = "新手起航"
    cur_target = initial_capital

    for lv in sorted_levels:
        lv_target = to_dec(lv["target_nav"])
        if net_assets >= lv_target:
            cur_level = int(lv["level"])
            cur_title = lv["title"]
            cur_target = lv_target

    # Endless progression above Lv.5 (+¥500 / +5% per level)
    lv5_target = initial_capital + Decimal("1500.00")
    step = Decimal("500.00")
    if net_assets >= lv5_target + step:
        extra_levels = int((net_assets - lv5_target) // step)
        cur_level = 5 + extra_levels
        title_idx = min(extra_levels - 1, len(ENDLESS_TITLES) - 1)
        cur_title = ENDLESS_TITLES[title_idx] if extra_levels <= len(ENDLESS_TITLES) else f"传奇宗师·{extra_levels}阶"
        cur_target = lv5_target + step * extra_levels

    # Determine next level target
    next_cfg = next((lv for lv in sorted_levels if int(lv["level"]) == cur_level + 1), None)
    if next_cfg is not None:
        next_level = int(next_cfg["level"])
        next_title = next_cfg["title"]
        next_target = to_dec(next_cfg["target_nav"])
    else:
        next_level = cur_level + 1
        extra_idx = max(0, next_level - 6)
        next_title = ENDLESS_TITLES[extra_idx] if extra_idx < len(ENDLESS_TITLES) else f"传奇宗师·{extra_idx + 1}阶"
        next_target = lv5_target + step * max(1, next_level - 5)

    span = next_target - cur_target
    if span > 0:
        progress = max(Decimal("0"), min(Decimal("100"), round_cent((net_assets - cur_target) / span * Decimal("100"))))
    else:
        progress = Decimal("100.00")

    gap_rmb = max(Decimal("0.00"), round_cent(next_target - net_assets))
    return {
        "level": cur_level,
        "title": cur_title,
        "current_profit_rmb": f"{profit:.2f}",
        "current_level_target_nav": f"{cur_target:.2f}",
        "next_level": next_level,
        "next_title": next_title,
        "next_level_target_nav": f"{next_target:.2f}",
        "gap_rmb_to_next": f"{gap_rmb:.2f}",
        "level_progress_pct": f"{progress:.2f}",
    }


def evaluate_gamification(
    portfolio: dict[str, Any],
    trades: list[dict[str, Any]],
    nav_history: list[dict[str, Any]],
    quotes: dict[str, Quote],
    config: dict[str, Any],
    prev_achievements: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute RPG level, HP/shield metrics, and badge unlock states from real data."""
    init_cap = to_dec(portfolio.get("initial_capital", config.get("initial_capital", "10000.00")))
    total_assets = to_dec(portfolio.get("total_assets", str(init_cap)))
    net_assets = to_dec(portfolio.get("net_assets_after_exit_fee", str(total_assets)))

    level_info = _compute_level(init_cap, net_assets, config)

    # HP represents principal preservation (100% >= ¥10,000, linear down to 0% at -10%)
    drawdown = max(Decimal("0.00"), init_cap - total_assets)
    hp_pct = max(Decimal("0.00"), min(Decimal("100.00"), round_cent((Decimal("1") - drawdown / (init_cap * Decimal("0.10"))) * Decimal("100"))))
    # Shield represents profit cushion above ¥10,000 toward Lv.5 (+¥1,500)
    shield_rmb = max(Decimal("0.00"), round_cent(net_assets - init_cap))
    shield_pct = max(Decimal("0.00"), min(Decimal("100.00"), round_cent(shield_rmb / Decimal("1500.00") * Decimal("100"))))

    prev_map = {
        b["id"]: b.get("unlocked_at")
        for b in (prev_achievements or {}).get("badges", [])
        if b.get("unlocked") and b.get("unlocked_at")
    }
    now_str = now_bjt_iso()

    buy_count = sum(1 for t in trades if t.get("side") == "BUY")
    stop_loss_count = sum(1 for t in trades if t.get("side") == "SELL" and t.get("rule_code") == "RULE_STOP_LOSS")
    big_win_count = sum(
        1 for t in trades
        if t.get("side") == "SELL" and to_dec(t.get("realized_pnl_pct", "0")) >= Decimal("10.00")
    )
    bear_shield_ok = any(
        (to_dec(row.get("hs300_day_pct", "0")) <= Decimal("-1.50") or to_dec(row.get("sse_day_pct", "0")) <= Decimal("-1.50"))
        and to_dec(row.get("daily_return_pct", "0")) >= Decimal("-0.50")
        for row in nav_history
    )
    days_count = len(nav_history)
    hold_streak = int(portfolio.get("consecutive_hold_patrols", 0))
    repo_total = to_dec(portfolio.get("cumulative_repo_interest", "0.00"))
    excess_ret = to_dec(nav_history[-1].get("excess_return_pct", "0.00")) if nav_history else Decimal("0.00")

    badge_defs = [
        {
            "id": "first_voyage",
            "name": "新手起航",
            "icon": "rocket",
            "desc": "完成首笔真实行情模拟买入建仓",
            "unlocked": buy_count >= 1,
            "progress": f"{min(buy_count, 1)}/1",
        },
        {
            "id": "iron_risk_control",
            "name": "铁血风控",
            "icon": "shield-alert",
            "desc": "触发并严格执行一次激进仓硬止损（-5%）",
            "unlocked": stop_loss_count >= 1,
            "progress": f"{min(stop_loss_count, 1)}/1",
        },
        {
            "id": "precision_harvest",
            "name": "精准落袋",
            "icon": "target",
            "desc": "单笔真实卖出止盈收益率达到 +10% 及以上",
            "unlocked": big_win_count >= 1,
            "progress": f"{min(big_win_count, 1)}/1",
        },
        {
            "id": "bear_shield",
            "name": "逆市盾牌",
            "icon": "shield-check",
            "desc": "沪深300或上证单日跌超1.5%，当日账户回撤小于0.5%或翻红",
            "unlocked": bear_shield_ok,
            "progress": "1/1" if bear_shield_ok else "0/1",
        },
        {
            "id": "compound_streak_20",
            "name": "复利打卡",
            "icon": "calendar-check",
            "desc": "真实行情连续自动运行满 20 个交易日",
            "unlocked": days_count >= 20,
            "progress": f"{min(days_count, 20)}/20",
        },
        {
            "id": "zen_holder",
            "name": "定力大师",
            "icon": "anchor",
            "desc": "连续 5 次 AI 巡检保持零换手锁仓待涨",
            "unlocked": hold_streak >= 5,
            "progress": f"{min(hold_streak, 5)}/5",
        },
        {
            "id": "repo_harvester",
            "name": "逆回购羊毛党",
            "icon": "coins",
            "desc": "GC001 国债逆回购累计净利息达到 ¥1.00",
            "unlocked": repo_total >= Decimal("1.00"),
            "progress": f"¥{repo_total:.2f}/¥1.00",
        },
        {
            "id": "alpha_hunter",
            "name": "跑赢沪深300",
            "icon": "trophy",
            "desc": "运行满 5 个交易日且累计跑赢沪深300超 +2.0%",
            "unlocked": days_count >= 5 and excess_ret >= Decimal("2.00"),
            "progress": f"{excess_ret:+.2f}%/+2.00% ({days_count}/5日)",
        },
    ]

    badges = []
    for b in badge_defs:
        unlocked_at = prev_map.get(b["id"]) or (now_str if b["unlocked"] else None)
        badges.append({**b, "unlocked_at": unlocked_at})

    unlocked_count = sum(1 for b in badges if b["unlocked"])

    return {
        "updated_at": now_str,
        "initial_capital": f"{init_cap:.2f}",
        "total_assets": f"{total_assets:.2f}",
        "net_assets_after_exit_fee": f"{net_assets:.2f}",
        "hp_pct": f"{hp_pct:.2f}",
        "shield_rmb": f"{shield_rmb:.2f}",
        "shield_pct": f"{shield_pct:.2f}",
        "unlocked_count": unlocked_count,
        "total_badges": len(badges),
        **level_info,
        "levels_roadmap": config.get("levels", []),
        "badges": badges,
    }
