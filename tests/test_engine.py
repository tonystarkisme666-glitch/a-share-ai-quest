"""Comprehensive unit tests for calendar, accounting, T+1, fees, limits, repo, strategy, and gamification."""

from __future__ import annotations

import sys
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from engine.accounting import (  # noqa: E402
    OrderRejectedError,
    accrue_repo_interest,
    calculate_fees,
    check_order_tradable,
    create_empty_portfolio,
    execute_buy,
    execute_sell,
    mark_to_market,
    unlock_t_plus_1,
)
from engine.calendar_cn import is_trading_day, repo_interest_days  # noqa: E402
from engine.config import get_universe_map, load_config  # noqa: E402
from engine.gamification import evaluate_gamification  # noqa: E402
from engine.market_data import Quote  # noqa: E402
from engine.strategy import build_initial_orders, evaluate_trading_signals  # noqa: E402


def make_quote(
    symbol: str,
    price: str,
    prev_close: str | None = None,
    change_pct: str = "0.00",
    limit_up: str | None = None,
    limit_down: str | None = None,
    bid1_vol: int | None = 1000,
    ask1_vol: int | None = 1000,
    is_suspended: bool = False,
    quote_time: str = "2026-12-21 15:00:00",
    name: str | None = None,
) -> Quote:
    p = Decimal(price)
    pc = Decimal(prev_close) if prev_close is not None else p
    return Quote(
        symbol=symbol,
        code=symbol[2:],
        name=name or symbol,
        source="test",
        price=p,
        prev_close=pc,
        open_price=pc,
        high=max(p, pc),
        low=min(p, pc),
        change_amount=p - pc,
        change_pct=Decimal(change_pct),
        volume=100000 if not is_suspended else 0,
        turnover=Decimal("1000000"),
        bid1_price=p,
        bid1_vol=bid1_vol,
        ask1_price=p,
        ask1_vol=ask1_vol,
        limit_up=Decimal(limit_up) if limit_up else None,
        limit_down=Decimal(limit_down) if limit_down else None,
        quote_time=quote_time,
        fetched_at="2026-12-21T15:00:00+08:00",
        is_suspended=is_suspended,
    )


class TestCalendarCN(unittest.TestCase):
    def test_weekends_and_holidays(self) -> None:
        self.assertTrue(is_trading_day(date(2026, 12, 21)))   # Monday
        self.assertFalse(is_trading_day(date(2026, 12, 19)))  # Saturday
        self.assertFalse(is_trading_day(date(2026, 12, 20)))  # Sunday
        self.assertFalse(is_trading_day(date(2026, 1, 1)))    # New Year
        self.assertFalse(is_trading_day(date(2026, 2, 17)))   # Spring Festival
        self.assertFalse(is_trading_day(date(2026, 10, 1)))   # National Day
        self.assertFalse(is_trading_day(date(2027, 1, 1)))    # 2027 New Year

    def test_gc001_interest_days(self) -> None:
        self.assertEqual(repo_interest_days(date(2026, 12, 21)), 1)  # Mon
        self.assertEqual(repo_interest_days(date(2026, 12, 22)), 1)  # Tue
        self.assertEqual(repo_interest_days(date(2026, 12, 23)), 1)  # Wed
        self.assertEqual(repo_interest_days(date(2026, 12, 24)), 3)  # Thu -> Fri+Sat+Sun
        self.assertEqual(repo_interest_days(date(2026, 12, 25)), 1)  # Fri -> Mon
        # Wed Dec 30, 2026 -> funds settle Thu Dec 31, return Mon Jan 4, 2027 (4 days)
        self.assertEqual(repo_interest_days(date(2026, 12, 30)), 4)


class TestAccounting(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = load_config()
        self.umap = get_universe_map(self.cfg)

    def test_etf_fees(self) -> None:
        buy_small = calculate_fees("etf", "BUY", Decimal("1000.00"), self.cfg["fees"])
        self.assertEqual(buy_small["commission"], Decimal("0.10"))  # min ¥0.10
        self.assertEqual(buy_small["stamp_duty"], Decimal("0.00"))
        self.assertEqual(buy_small["transfer_fee"], Decimal("0.00"))
        self.assertEqual(buy_small["total_fee"], Decimal("0.10"))

        sell_large = calculate_fees("etf", "SELL", Decimal("10000.00"), self.cfg["fees"])
        self.assertEqual(sell_large["commission"], Decimal("0.50"))  # 0.005%
        self.assertEqual(sell_large["stamp_duty"], Decimal("0.00"))
        self.assertEqual(sell_large["transfer_fee"], Decimal("0.00"))

    def test_stock_fees(self) -> None:
        buy = calculate_fees("stock", "BUY", Decimal("10000.00"), self.cfg["fees"])
        self.assertEqual(buy["commission"], Decimal("5.00"))     # min ¥5.00
        self.assertEqual(buy["stamp_duty"], Decimal("0.00"))     # buy exempt
        self.assertEqual(buy["transfer_fee"], Decimal("0.10"))   # 0.001%
        self.assertEqual(buy["total_fee"], Decimal("5.10"))

        sell = calculate_fees("stock", "SELL", Decimal("10000.00"), self.cfg["fees"])
        self.assertEqual(sell["commission"], Decimal("5.00"))
        self.assertEqual(sell["stamp_duty"], Decimal("5.00"))    # 0.05% sell only
        self.assertEqual(sell["transfer_fee"], Decimal("0.10"))  # 0.001%
        self.assertEqual(sell["total_fee"], Decimal("10.10"))

    def test_lot_validation_and_t_plus_1_lock_unlock(self) -> None:
        portfolio = create_empty_portfolio(self.cfg, "2026-12-21")
        trades: list[dict] = []
        q_buy = make_quote("sh512480", "0.802", "0.804")

        with self.assertRaises(OrderRejectedError):
            execute_buy(portfolio, trades, q_buy, 0, self.umap["sh512480"], self.cfg, "2026-12-21", "midday", "T", "bad")
        with self.assertRaises(OrderRejectedError):
            execute_buy(portfolio, trades, q_buy, -1, self.umap["sh512480"], self.cfg, "2026-12-21", "midday", "T", "bad")

        execute_buy(portfolio, trades, q_buy, 10, self.umap["sh512480"], self.cfg, "2026-12-21", "midday", "INIT", "buy")
        pos = portfolio["positions"]["sh512480"]
        self.assertEqual(pos["locked_lots"], 10)
        self.assertEqual(pos["available_lots"], 0)
        self.assertEqual(portfolio["cash"], "9197.90")  # 10000 - 802.00 - 0.10

        # Same-day sell must be blocked by T+1
        with self.assertRaises(OrderRejectedError):
            execute_sell(portfolio, trades, q_buy, 1, self.umap["sh512480"], self.cfg, "2026-12-21", "close", "T", "sell")

        # Next trading day unlocks
        unlock_t_plus_1(portfolio, "2026-12-22")
        self.assertEqual(portfolio["positions"]["sh512480"]["available_lots"], 10)
        self.assertEqual(portfolio["positions"]["sh512480"]["locked_lots"], 0)

        q_sell = make_quote("sh512480", "0.850", "0.802")
        rec = execute_sell(portfolio, trades, q_sell, 5, self.umap["sh512480"], self.cfg, "2026-12-22", "midday", "TP", "sell")
        # 500 * 0.850 = 425.00, fee = 0.10, net = 424.90, cost_removed = 401.05, realized = 23.85
        self.assertEqual(rec["realized_pnl"], "23.85")
        self.assertEqual(portfolio["positions"]["sh512480"]["total_lots"], 5)

    def test_price_limit_and_suspension_blocks(self) -> None:
        # 10% ETF sealed limit-up blocks BUY
        q_up_10 = make_quote("sh512480", "0.884", "0.804", limit_up="0.884", ask1_vol=0)
        ok, _ = check_order_tradable(q_up_10, "BUY", self.umap["sh512480"])
        self.assertFalse(ok)
        ok_sell, _ = check_order_tradable(q_up_10, "SELL", self.umap["sh512480"])
        self.assertTrue(ok_sell)

        # 20% STAR50 ETF (sh588000) derived limit-up blocks BUY
        q_up_20 = make_quote("sh588000", "1.699", "1.416", ask1_vol=0)
        ok20, _ = check_order_tradable(q_up_20, "BUY", self.umap["sh588000"])
        self.assertFalse(ok20)

        # Sealed limit-down blocks SELL
        q_down = make_quote("sh510300", "3.670", "4.078", limit_down="3.670", bid1_vol=0)
        self.assertFalse(check_order_tradable(q_down, "SELL", self.umap["sh510300"])[0])
        self.assertTrue(check_order_tradable(q_down, "BUY", self.umap["sh510300"])[0])

        # Suspension blocks both
        q_susp = make_quote("sh512890", "0.000", "1.237", is_suspended=True)
        self.assertFalse(check_order_tradable(q_susp, "BUY", self.umap["sh512890"])[0])
        self.assertFalse(check_order_tradable(q_susp, "SELL", self.umap["sh512890"])[0])

    def test_gc001_repo_accrual(self) -> None:
        portfolio = create_empty_portfolio(self.cfg, "2026-12-21")
        trades: list[dict] = []
        gc001 = make_quote("sh204001", "1.825", "1.500", name="GC001")

        # Below ¥1,000 skipped
        portfolio["cash"] = "999.99"
        self.assertIsNone(accrue_repo_interest(portfolio, trades, gc001, date(2026, 12, 24), self.cfg))

        # ¥2,450 participates as ¥2,000 on Thursday (3 days)
        portfolio["cash"] = "2450.00"
        rec = accrue_repo_interest(portfolio, trades, gc001, date(2026, 12, 24), self.cfg)
        self.assertIsNotNone(rec)
        # gross = 2000 * 0.01825 * 3 / 365 = 0.30, fee = 0.02, net = 0.28
        self.assertEqual(rec["interest_days"], 3)
        self.assertEqual(rec["gross_amount"], "2000.00")
        self.assertEqual(rec["net_cash_delta"], "0.28")
        self.assertEqual(portfolio["cash"], "2450.28")

        # Idempotent on same trade date
        self.assertIsNone(accrue_repo_interest(portfolio, trades, gc001, date(2026, 12, 24), self.cfg))


class TestStrategyAndGamification(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = load_config()
        self.umap = get_universe_map(self.cfg)
        self.base_quotes = {
            "sh512480": make_quote("sh512480", "0.802", "0.804", "-0.25", name="半导体ETF"),
            "sz159819": make_quote("sz159819", "1.397", "1.380", "+1.23", name="人工智能ETF"),
            "sh588000": make_quote("sh588000", "1.408", "1.416", "-0.56", name="科创50ETF"),
            "sh510300": make_quote("sh510300", "4.065", "4.078", "-0.32", name="沪深300ETF"),
            "sh512050": make_quote("sh512050", "1.031", "1.028", "+0.29", name="中证A500ETF"),
            "sh512890": make_quote("sh512890", "1.226", "1.237", "-0.89", name="红利低波ETF"),
            "sh204001": make_quote("sh204001", "1.325", "1.425", "-7.02", name="GC001"),
        }

    def test_initial_3_bucket_allocation(self) -> None:
        orders = build_initial_orders(Decimal("10000.00"), self.base_quotes, self.cfg)
        portfolio = create_empty_portfolio(self.cfg, "2026-12-21")
        trades: list[dict] = []
        for o in orders:
            execute_buy(
                portfolio, trades, self.base_quotes[o["symbol"]], o["lots"],
                self.umap[o["symbol"]], self.cfg, "2026-12-21", "init", o["rule_code"], o["reason"]
            )
        mark_to_market(portfolio, self.base_quotes, self.cfg)
        self.assertGreaterEqual(Decimal(portfolio["cash"]), Decimal("1000.00"))
        for bkey in ("aggressive", "core", "defensive"):
            self.assertLessEqual(abs(Decimal(portfolio["buckets"][bkey]["drift_pp"])), Decimal("4.00"))

    def test_stop_loss_take_profit_and_hold(self) -> None:
        portfolio = create_empty_portfolio(self.cfg, "2026-12-21")
        trades: list[dict] = []
        execute_buy(portfolio, trades, self.base_quotes["sh512480"], 20, self.umap["sh512480"], self.cfg, "2026-12-21", "init", "INIT", "init")
        execute_buy(portfolio, trades, self.base_quotes["sh510300"], 6, self.umap["sh510300"], self.cfg, "2026-12-21", "init", "INIT", "init")
        unlock_t_plus_1(portfolio, "2026-12-22")

        # Quiet market + balanced enough -> check stop loss (-6% on 512480)
        q_sl = dict(self.base_quotes)
        q_sl["sh512480"] = make_quote("sh512480", "0.750", "0.802", "-6.48")
        mark_to_market(portfolio, q_sl, self.cfg)
        orders, _ = evaluate_trading_signals(portfolio, q_sl, self.cfg)
        self.assertTrue(any(o["symbol"] == "sh512480" and o["rule_code"] == "RULE_STOP_LOSS" and o["lots"] == 20 for o in orders))

        # +9% take-profit sells 1/3
        q_tp1 = dict(self.base_quotes)
        q_tp1["sh512480"] = make_quote("sh512480", "0.875", "0.802", "+9.10")
        mark_to_market(portfolio, q_tp1, self.cfg)
        orders_tp1, _ = evaluate_trading_signals(portfolio, q_tp1, self.cfg)
        self.assertTrue(any(o["symbol"] == "sh512480" and o["rule_code"] == "RULE_TAKE_PROFIT" and o["lots"] == 6 for o in orders_tp1))

        # +11% take-profit sells 1/2
        q_tp2 = dict(self.base_quotes)
        q_tp2["sh512480"] = make_quote("sh512480", "0.892", "0.802", "+11.22")
        mark_to_market(portfolio, q_tp2, self.cfg)
        orders_tp2, _ = evaluate_trading_signals(portfolio, q_tp2, self.cfg)
        self.assertTrue(any(o["symbol"] == "sh512480" and o["rule_code"] == "RULE_TAKE_PROFIT" and o["lots"] == 10 for o in orders_tp2))

    def test_gamification_levels_and_badges(self) -> None:
        portfolio = create_empty_portfolio(self.cfg, "2026-12-21")
        portfolio["total_assets"] = "12100.00"
        portfolio["net_assets_after_exit_fee"] = "12050.00"
        portfolio["cumulative_repo_interest"] = "1.25"
        portfolio["consecutive_hold_patrols"] = 5
        trades = [
            {"side": "BUY", "rule_code": "RULE_INIT_ALLOCATION"},
            {"side": "SELL", "rule_code": "RULE_STOP_LOSS", "realized_pnl_pct": "-5.20"},
            {"side": "SELL", "rule_code": "RULE_TAKE_PROFIT", "realized_pnl_pct": "11.50"},
        ]
        nav_history = [
            {"trade_date": "2026-12-21", "hs300_day_pct": "-1.80", "sse_day_pct": "-1.20", "daily_return_pct": "0.10", "excess_return_pct": "2.50"}
        ]
        ach = evaluate_gamification(portfolio, trades, nav_history, self.base_quotes, self.cfg)
        self.assertEqual(ach["level"], 6)
        self.assertEqual(ach["title"], "波段大师")
        unlocked_ids = {b["id"] for b in ach["badges"] if b["unlocked"]}
        self.assertTrue({"first_voyage", "iron_risk_control", "precision_harvest", "bear_shield", "zen_holder", "repo_harvester"}.issubset(unlocked_ids))


if __name__ == "__main__":
    unittest.main()
