"""Deterministic A-share accounting, fee, T+1, limit, and GC001 repo engine.

All monetary calculations use decimal.Decimal with ROUND_HALF_UP.
Zero LLM math is ever allowed in the ledger.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from engine.calendar_cn import repo_interest_days
from engine.config import get_universe_map
from engine.market_data import Quote, now_bjt_iso

CENT = Decimal("0.01")
TICK_ETF = Decimal("0.001")
LOT_SIZE = 100


class OrderRejectedError(ValueError):
    """Raised when an order violates A-share trading rules or cash/T+1 limits."""


def to_dec(val: Any, default: str = "0") -> Decimal:
    if isinstance(val, Decimal):
        return val
    if val is None or str(val).strip() == "":
        return Decimal(default)
    return Decimal(str(val))


def round_cent(val: Decimal) -> Decimal:
    return val.quantize(CENT, rounding=ROUND_HALF_UP)


def round_price(val: Decimal, asset_type: str) -> Decimal:
    places = Decimal("0.001") if asset_type == "etf" else CENT
    return val.quantize(places, rounding=ROUND_HALF_UP)


def calculate_fees(
    asset_type: str,
    side: str,
    gross_amount: Decimal,
    fee_config: dict[str, Any],
) -> dict[str, Decimal]:
    """Calculate exact A-share trading fees (commission, stamp duty, transfer fee)."""
    side_u = side.upper()
    if side_u not in ("BUY", "SELL"):
        raise OrderRejectedError(f"Invalid order side: {side}")
    if gross_amount < 0:
        raise OrderRejectedError("gross_amount must be non-negative")

    atype = "stock" if asset_type == "stock" else "etf"
    cfg = fee_config.get(atype, {})
    comm_rate = to_dec(cfg.get("commission_rate", "0.00005"))
    comm_min = to_dec(cfg.get("commission_min", "0.10"))
    stamp_rate = to_dec(cfg.get("stamp_duty_sell_rate", "0.0"))
    transfer_rate = to_dec(cfg.get("transfer_fee_rate", "0.0"))

    commission = max(comm_min, round_cent(gross_amount * comm_rate)) if gross_amount > 0 else Decimal("0.00")
    stamp_duty = round_cent(gross_amount * stamp_rate) if (side_u == "SELL" and stamp_rate > 0) else Decimal("0.00")
    transfer_fee = round_cent(gross_amount * transfer_rate) if transfer_rate > 0 else Decimal("0.00")
    total_fee = round_cent(commission + stamp_duty + transfer_fee)

    return {
        "commission": commission,
        "stamp_duty": stamp_duty,
        "transfer_fee": transfer_fee,
        "total_fee": total_fee,
    }


def _derive_limits(quote: Quote, meta: dict[str, Any]) -> tuple[Decimal | None, Decimal | None]:
    asset_type = meta.get("asset_type", "etf")
    limit_up = quote.limit_up
    limit_down = quote.limit_down
    limit_pct_raw = meta.get("limit_pct")

    if limit_up is None and limit_pct_raw is not None and quote.prev_close > 0:
        limit_up = round_price(quote.prev_close * (Decimal("1") + to_dec(limit_pct_raw)), asset_type)
    if limit_down is None and limit_pct_raw is not None and quote.prev_close > 0:
        limit_down = round_price(quote.prev_close * (Decimal("1") - to_dec(limit_pct_raw)), asset_type)
    return limit_up, limit_down


def check_order_tradable(quote: Quote, side: str, meta: dict[str, Any]) -> tuple[bool, str]:
    """Validate suspension and price limit rules before allowing a simulated fill."""
    side_u = side.upper()
    if quote.is_suspended or quote.price <= 0:
        return False, f"{quote.symbol} 停牌或无有效价格，禁止{'买入' if side_u == 'BUY' else '卖出'}"

    limit_up, limit_down = _derive_limits(quote, meta)
    if side_u == "BUY" and limit_up is not None and quote.price >= limit_up:
        if quote.ask1_vol is None or quote.ask1_vol == 0:
            return False, f"{quote.symbol} 封死涨停({limit_up})，无卖盘，禁止买入"
    if side_u == "SELL" and limit_down is not None and quote.price <= limit_down:
        if quote.bid1_vol is None or quote.bid1_vol == 0:
            return False, f"{quote.symbol} 封死跌停({limit_down})，无买盘，禁止卖出"
    return True, "OK"


def create_empty_portfolio(config: dict[str, Any], start_date: str) -> dict[str, Any]:
    """Initialize a fresh ¥10,000.00 portfolio ledger."""
    init_cap = round_cent(to_dec(config.get("initial_capital", "10000.00")))
    return {
        "currency": config.get("currency", "CNY"),
        "start_date": start_date,
        "last_updated": now_bjt_iso(),
        "last_trade_date": start_date,
        "last_unlock_date": start_date,
        "last_repo_date": None,
        "data_source": None,
        "initial_capital": f"{init_cap:.2f}",
        "cash": f"{init_cap:.2f}",
        "total_market_value": "0.00",
        "total_assets": f"{init_cap:.2f}",
        "total_estimated_sell_fees": "0.00",
        "net_assets_after_exit_fee": f"{init_cap:.2f}",
        "cumulative_pnl": "0.00",
        "cumulative_net_pnl": "0.00",
        "cumulative_return_pct": "0.00",
        "cumulative_net_return_pct": "0.00",
        "today_pnl": "0.00",
        "today_return_pct": "0.00",
        "realized_pnl_total": "0.00",
        "cumulative_fees": "0.00",
        "cumulative_repo_interest": "0.00",
        "nav": "1.0000",
        "net_nav": "1.0000",
        "trading_days_count": 0,
        "consecutive_hold_patrols": 0,
        "positions": {},
        "buckets": {},
    }


def unlock_t_plus_1(portfolio: dict[str, Any], trade_date: str) -> list[dict[str, Any]]:
    """Unlock shares bought on any previous trading day (< trade_date)."""
    unlocked_events: list[dict[str, Any]] = []
    for sym, pos in portfolio.get("positions", {}).items():
        locked = int(pos.get("locked_lots", 0))
        last_buy = pos.get("last_buy_date", "")
        if locked > 0 and last_buy and last_buy < trade_date:
            pos["available_lots"] = int(pos.get("available_lots", 0)) + locked
            pos["locked_lots"] = 0
            unlocked_events.append({"symbol": sym, "unlocked_lots": locked, "trade_date": trade_date})
    portfolio["last_unlock_date"] = trade_date
    return unlocked_events


def _next_trade_id(trades: list[dict[str, Any]], trade_date: str) -> str:
    compact = trade_date.replace("-", "")
    return f"T{compact}-{len(trades) + 1:04d}"


def execute_buy(
    portfolio: dict[str, Any],
    trades: list[dict[str, Any]],
    quote: Quote,
    lots: int,
    meta: dict[str, Any],
    config: dict[str, Any],
    trade_date: str,
    session: str,
    rule_code: str,
    reason: str,
) -> dict[str, Any]:
    """Execute a deterministic simulated BUY order (lot-sized, T+1 locked, real fees)."""
    if not isinstance(lots, int) or isinstance(lots, bool) or lots <= 0:
        raise OrderRejectedError(f"Invalid BUY lots (must be positive int): {lots}")

    ok, msg = check_order_tradable(quote, "BUY", meta)
    if not ok:
        raise OrderRejectedError(msg)

    asset_type = meta.get("asset_type", "etf")
    shares = lots * LOT_SIZE
    gross = round_cent(quote.price * Decimal(shares))
    fees = calculate_fees(asset_type, "BUY", gross, config.get("fees", {}))
    total_cost = round_cent(gross + fees["total_fee"])

    cash = to_dec(portfolio["cash"])
    if cash < total_cost:
        raise OrderRejectedError(
            f"Insufficient cash for BUY {quote.symbol} {lots} lots: need ¥{total_cost:.2f}, have ¥{cash:.2f}"
        )

    portfolio["cash"] = f"{round_cent(cash - total_cost):.2f}"
    portfolio["cumulative_fees"] = f"{round_cent(to_dec(portfolio.get('cumulative_fees', '0')) + fees['total_fee']):.2f}"

    positions = portfolio.setdefault("positions", {})
    pos = positions.get(quote.symbol)
    if pos is None:
        total_lots = lots
        avail_lots = 0
        locked_lots = lots
        cost_basis = total_cost
    else:
        total_lots = int(pos["total_lots"]) + lots
        avail_lots = int(pos["available_lots"])
        locked_lots = int(pos["locked_lots"]) + lots
        cost_basis = round_cent(to_dec(pos["cost_basis"]) + total_cost)

    avg_cost = (cost_basis / Decimal(total_lots * LOT_SIZE)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)

    positions[quote.symbol] = {
        "symbol": quote.symbol,
        "code": quote.code,
        "name": meta.get("name", quote.name),
        "quote_name": quote.name,
        "asset_type": asset_type,
        "bucket": meta.get("bucket", "core"),
        "total_lots": total_lots,
        "total_shares": total_lots * LOT_SIZE,
        "available_lots": avail_lots,
        "locked_lots": locked_lots,
        "cost_basis": f"{cost_basis:.2f}",
        "avg_cost": f"{avg_cost:.4f}",
        "last_price": str(quote.price),
        "prev_close": str(quote.prev_close),
        "day_change_pct": f"{quote.change_pct:.2f}",
        "market_value": f"{round_cent(quote.price * Decimal(total_lots * LOT_SIZE)):.2f}",
        "estimated_sell_fee": "0.00",
        "gross_pnl": "0.00",
        "net_pnl": "0.00",
        "net_pnl_pct": "0.00",
        "last_buy_date": trade_date,
        "quote_time": quote.quote_time,
    }

    record = {
        "id": _next_trade_id(trades, trade_date),
        "trade_date": trade_date,
        "executed_at": now_bjt_iso(),
        "session": session,
        "side": "BUY",
        "symbol": quote.symbol,
        "code": quote.code,
        "name": meta.get("name", quote.name),
        "bucket": meta.get("bucket", "core"),
        "asset_type": asset_type,
        "lots": lots,
        "shares": shares,
        "price": str(quote.price),
        "gross_amount": f"{gross:.2f}",
        "commission": f"{fees['commission']:.2f}",
        "stamp_duty": f"{fees['stamp_duty']:.2f}",
        "transfer_fee": f"{fees['transfer_fee']:.2f}",
        "total_fee": f"{fees['total_fee']:.2f}",
        "net_cash_delta": f"{-total_cost:.2f}",
        "realized_pnl": None,
        "realized_pnl_pct": None,
        "rule_code": rule_code,
        "reason": reason,
        "source": quote.source,
        "quote_time": quote.quote_time,
    }
    trades.append(record)
    return record


def execute_sell(
    portfolio: dict[str, Any],
    trades: list[dict[str, Any]],
    quote: Quote,
    lots: int,
    meta: dict[str, Any],
    config: dict[str, Any],
    trade_date: str,
    session: str,
    rule_code: str,
    reason: str,
) -> dict[str, Any]:
    """Execute a deterministic simulated SELL order enforcing T+1, lots, limits, and fees."""
    if not isinstance(lots, int) or isinstance(lots, bool) or lots <= 0:
        raise OrderRejectedError(f"Invalid SELL lots (must be positive int): {lots}")

    positions = portfolio.get("positions", {})
    pos = positions.get(quote.symbol)
    if pos is None:
        raise OrderRejectedError(f"No holding found for SELL {quote.symbol}")

    avail_lots = int(pos.get("available_lots", 0))
    if avail_lots < lots:
        raise OrderRejectedError(
            f"T+1 lock violation for SELL {quote.symbol}: requested {lots} lots, available {avail_lots} lots"
        )

    ok, msg = check_order_tradable(quote, "SELL", meta)
    if not ok:
        raise OrderRejectedError(msg)

    asset_type = meta.get("asset_type", pos.get("asset_type", "etf"))
    shares = lots * LOT_SIZE
    gross = round_cent(quote.price * Decimal(shares))
    fees = calculate_fees(asset_type, "SELL", gross, config.get("fees", {}))
    net_proceeds = round_cent(gross - fees["total_fee"])

    old_total_lots = int(pos["total_lots"])
    old_cost_basis = to_dec(pos["cost_basis"])
    if lots == old_total_lots:
        cost_removed = old_cost_basis
    else:
        cost_removed = round_cent(old_cost_basis * Decimal(lots) / Decimal(old_total_lots))

    realized_pnl = round_cent(net_proceeds - cost_removed)
    realized_pnl_pct = (
        round_cent(realized_pnl / cost_removed * Decimal("100"))
        if cost_removed > 0
        else Decimal("0.00")
    )

    cash = to_dec(portfolio["cash"])
    portfolio["cash"] = f"{round_cent(cash + net_proceeds):.2f}"
    portfolio["cumulative_fees"] = f"{round_cent(to_dec(portfolio.get('cumulative_fees', '0')) + fees['total_fee']):.2f}"
    portfolio["realized_pnl_total"] = f"{round_cent(to_dec(portfolio.get('realized_pnl_total', '0')) + realized_pnl):.2f}"

    new_total_lots = old_total_lots - lots
    if new_total_lots == 0:
        del positions[quote.symbol]
    else:
        new_cost_basis = round_cent(old_cost_basis - cost_removed)
        pos["total_lots"] = new_total_lots
        pos["total_shares"] = new_total_lots * LOT_SIZE
        pos["available_lots"] = avail_lots - lots
        pos["cost_basis"] = f"{new_cost_basis:.2f}"
        pos["avg_cost"] = f"{(new_cost_basis / Decimal(new_total_lots * LOT_SIZE)).quantize(Decimal('0.0001'), rounding=ROUND_HALF_UP):.4f}"

    record = {
        "id": _next_trade_id(trades, trade_date),
        "trade_date": trade_date,
        "executed_at": now_bjt_iso(),
        "session": session,
        "side": "SELL",
        "symbol": quote.symbol,
        "code": quote.code,
        "name": meta.get("name", quote.name),
        "bucket": meta.get("bucket", pos.get("bucket", "core")),
        "asset_type": asset_type,
        "lots": lots,
        "shares": shares,
        "price": str(quote.price),
        "gross_amount": f"{gross:.2f}",
        "commission": f"{fees['commission']:.2f}",
        "stamp_duty": f"{fees['stamp_duty']:.2f}",
        "transfer_fee": f"{fees['transfer_fee']:.2f}",
        "total_fee": f"{fees['total_fee']:.2f}",
        "net_cash_delta": f"{net_proceeds:.2f}",
        "realized_pnl": f"{realized_pnl:.2f}",
        "realized_pnl_pct": f"{realized_pnl_pct:.2f}",
        "rule_code": rule_code,
        "reason": reason,
        "source": quote.source,
        "quote_time": quote.quote_time,
    }
    trades.append(record)
    return record


def accrue_repo_interest(
    portfolio: dict[str, Any],
    trades: list[dict[str, Any]],
    gc001_quote: Quote,
    trade_date: date,
    config: dict[str, Any],
    session: str = "close",
) -> dict[str, Any] | None:
    """Accrue overnight GC001 reverse repo interest on idle cash at market close."""
    repo_cfg = config.get("fees", {}).get("repo", {})
    if not repo_cfg.get("enabled", False):
        return None

    trade_date_str = trade_date.isoformat()
    if portfolio.get("last_repo_date") == trade_date_str:
        return None

    min_cash = to_dec(repo_cfg.get("min_cash", "1000.00"))
    cash = to_dec(portfolio["cash"])
    if cash < min_cash:
        return None

    if gc001_quote.price <= 0:
        return None

    principal = (cash // Decimal("1000")) * Decimal("1000")
    if principal < Decimal("1000"):
        return None

    days = repo_interest_days(trade_date)
    annual_rate = gc001_quote.price / Decimal("100")
    gross_interest = round_cent(principal * annual_rate * Decimal(days) / Decimal("365"))
    comm_rate = to_dec(repo_cfg.get("commission_rate", "0.00001"))
    comm_min = to_dec(repo_cfg.get("commission_min", "0.0"))
    repo_fee = max(comm_min, round_cent(principal * comm_rate))
    net_interest = max(Decimal("0.00"), round_cent(gross_interest - repo_fee))

    portfolio["cash"] = f"{round_cent(cash + net_interest):.2f}"
    portfolio["cumulative_repo_interest"] = f"{round_cent(to_dec(portfolio.get('cumulative_repo_interest', '0')) + net_interest):.2f}"
    portfolio["cumulative_fees"] = f"{round_cent(to_dec(portfolio.get('cumulative_fees', '0')) + repo_fee):.2f}"
    portfolio["last_repo_date"] = trade_date_str

    record = {
        "id": _next_trade_id(trades, trade_date_str),
        "trade_date": trade_date_str,
        "executed_at": now_bjt_iso(),
        "session": session,
        "side": "REPO_INTEREST",
        "symbol": gc001_quote.symbol,
        "code": gc001_quote.code,
        "name": "GC001国债逆回购",
        "bucket": "defensive",
        "asset_type": "repo",
        "lots": int(principal // Decimal("1000")),
        "shares": int(principal),
        "price": str(gc001_quote.price),
        "gross_amount": f"{principal:.2f}",
        "commission": f"{repo_fee:.2f}",
        "stamp_duty": "0.00",
        "transfer_fee": "0.00",
        "total_fee": f"{repo_fee:.2f}",
        "net_cash_delta": f"{net_interest:.2f}",
        "realized_pnl": f"{net_interest:.2f}",
        "realized_pnl_pct": f"{(net_interest / principal * Decimal('100')).quantize(Decimal('0.0001'), rounding=ROUND_HALF_UP):.4f}",
        "interest_days": days,
        "rule_code": "RULE_REPO_OVERNIGHT",
        "reason": f"收盘闲置现金 ¥{principal:.2f} 自动计提 GC001 年化 {gc001_quote.price:.3f}% × {days}天（毛息 ¥{gross_interest:.2f}，手续费 ¥{repo_fee:.2f}，实得 ¥{net_interest:.2f}）",
        "source": gc001_quote.source,
        "quote_time": gc001_quote.quote_time,
    }
    trades.append(record)
    return record


def mark_to_market(
    portfolio: dict[str, Any],
    quotes: dict[str, Quote],
    config: dict[str, Any],
    prev_close_assets: Decimal | None = None,
) -> dict[str, Any]:
    """Revalue all positions at latest live quotes and compute bucket weights & P&L."""
    fee_cfg = config.get("fees", {})
    universe_map = get_universe_map(config)
    cash = to_dec(portfolio["cash"])
    init_cap = to_dec(portfolio.get("initial_capital", config.get("initial_capital", "10000.00")))

    total_mv = Decimal("0.00")
    total_exit_fees = Decimal("0.00")
    bucket_mv = {"aggressive": Decimal("0.00"), "core": Decimal("0.00"), "defensive": Decimal("0.00")}
    data_source = portfolio.get("data_source")

    for sym, pos in portfolio.get("positions", {}).items():
        q = quotes.get(sym)
        if q is not None and q.price > 0:
            price = q.price
            prev_close = q.prev_close
            day_chg = q.change_pct
            quote_time = q.quote_time
            data_source = q.source
        else:
            price = to_dec(pos.get("last_price", "0"))
            prev_close = to_dec(pos.get("prev_close", str(price)))
            day_chg = to_dec(pos.get("day_change_pct", "0"))
            quote_time = pos.get("quote_time", "")

        total_shares = int(pos["total_lots"]) * LOT_SIZE
        mv = round_cent(price * Decimal(total_shares))
        asset_type = pos.get("asset_type", universe_map.get(sym, {}).get("asset_type", "etf"))
        est_fee = calculate_fees(asset_type, "SELL", mv, fee_cfg)["total_fee"]
        cost_basis = to_dec(pos["cost_basis"])
        gross_pnl = round_cent(mv - cost_basis)
        net_pnl = round_cent(mv - est_fee - cost_basis)
        net_pnl_pct = round_cent(net_pnl / cost_basis * Decimal("100")) if cost_basis > 0 else Decimal("0.00")

        pos["total_shares"] = total_shares
        pos["last_price"] = str(price)
        pos["prev_close"] = str(prev_close)
        pos["day_change_pct"] = f"{day_chg:.2f}"
        pos["market_value"] = f"{mv:.2f}"
        pos["estimated_sell_fee"] = f"{est_fee:.2f}"
        pos["gross_pnl"] = f"{gross_pnl:.2f}"
        pos["net_pnl"] = f"{net_pnl:.2f}"
        pos["net_pnl_pct"] = f"{net_pnl_pct:.2f}"
        pos["quote_time"] = quote_time

        total_mv += mv
        total_exit_fees += est_fee
        bkey = pos.get("bucket", "core")
        if bkey in bucket_mv:
            bucket_mv[bkey] += mv

    total_mv = round_cent(total_mv)
    total_exit_fees = round_cent(total_exit_fees)
    total_assets = round_cent(cash + total_mv)
    net_assets = round_cent(total_assets - total_exit_fees)

    cum_pnl = round_cent(total_assets - init_cap)
    cum_net_pnl = round_cent(net_assets - init_cap)
    cum_ret_pct = round_cent(cum_pnl / init_cap * Decimal("100")) if init_cap > 0 else Decimal("0.00")
    cum_net_ret_pct = round_cent(cum_net_pnl / init_cap * Decimal("100")) if init_cap > 0 else Decimal("0.00")

    base_today = prev_close_assets if (prev_close_assets is not None and prev_close_assets > 0) else init_cap
    today_pnl = round_cent(total_assets - base_today)
    today_ret_pct = round_cent(today_pnl / base_today * Decimal("100")) if base_today > 0 else Decimal("0.00")

    nav = (total_assets / init_cap).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP) if init_cap > 0 else Decimal("1.0000")
    net_nav = (net_assets / init_cap).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP) if init_cap > 0 else Decimal("1.0000")

    # Bucket actual vs target weights (defensive includes defensive ETFs + cash cushion)
    buckets_cfg = config.get("buckets", {})
    buckets_summary: dict[str, Any] = {}
    for bkey, default_label in (("aggressive", "激进进攻仓"), ("core", "稳健中军仓"), ("defensive", "安全压舱仓")):
        bcfg = buckets_cfg.get(bkey, {})
        target_w = to_dec(bcfg.get("target_weight", "0"))
        etf_val = bucket_mv[bkey]
        actual_val = etf_val + cash if bkey == "defensive" else etf_val
        actual_w = (actual_val / total_assets).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP) if total_assets > 0 else Decimal("0")
        drift_pp = round_cent((actual_w - target_w) * Decimal("100"))
        entry: dict[str, Any] = {
            "label": bcfg.get("label", default_label),
            "target_weight": f"{target_w:.4f}",
            "actual_weight": f"{actual_w:.4f}",
            "target_pct": f"{round_cent(target_w * Decimal('100')):.2f}",
            "actual_pct": f"{round_cent(actual_w * Decimal('100')):.2f}",
            "drift_pp": f"{drift_pp:.2f}",
            "market_value": f"{round_cent(actual_val):.2f}",
            "etf_value": f"{round_cent(etf_val):.2f}",
        }
        if bkey == "defensive":
            entry["cash_value"] = f"{round_cent(cash):.2f}"
        buckets_summary[bkey] = entry

    portfolio.update(
        {
            "last_updated": now_bjt_iso(),
            "data_source": data_source,
            "total_market_value": f"{total_mv:.2f}",
            "total_assets": f"{total_assets:.2f}",
            "total_estimated_sell_fees": f"{total_exit_fees:.2f}",
            "net_assets_after_exit_fee": f"{net_assets:.2f}",
            "cumulative_pnl": f"{cum_pnl:.2f}",
            "cumulative_net_pnl": f"{cum_net_pnl:.2f}",
            "cumulative_return_pct": f"{cum_ret_pct:.2f}",
            "cumulative_net_return_pct": f"{cum_net_ret_pct:.2f}",
            "today_pnl": f"{today_pnl:.2f}",
            "today_return_pct": f"{today_ret_pct:.2f}",
            "nav": f"{nav:.4f}",
            "net_nav": f"{net_nav:.4f}",
            "buckets": buckets_summary,
        }
    )
    return portfolio
