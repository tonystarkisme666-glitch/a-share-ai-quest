"""Real-time A-share market quote fetcher with multi-source failover.

STRICT RED LINE:
- 100% real market quotes only (Tencent Finance, Eastmoney, Sina Finance).
- Zero random numbers, mock prices, or static fallbacks.
- Raises MarketDataError if live data cannot be fetched or is invalid.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

from engine.config import get_universe_map, load_config

BJT = timezone(timedelta(hours=8))

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


class MarketDataError(RuntimeError):
    """Raised when live A-share quote retrieval fails or returns invalid data."""


@dataclass
class Quote:
    symbol: str
    code: str
    name: str
    source: str
    price: Decimal
    prev_close: Decimal
    open_price: Decimal
    high: Decimal
    low: Decimal
    change_amount: Decimal
    change_pct: Decimal
    volume: int
    turnover: Decimal
    bid1_price: Decimal | None
    bid1_vol: int | None
    ask1_price: Decimal | None
    ask1_vol: int | None
    limit_up: Decimal | None
    limit_down: Decimal | None
    quote_time: str
    fetched_at: str
    is_suspended: bool

    def to_dict(self) -> dict[str, Any]:
        """Serialize Quote with Decimal values formatted cleanly as strings/floats."""
        raw = asdict(self)
        decimal_fields = (
            "price",
            "prev_close",
            "open_price",
            "high",
            "low",
            "change_amount",
            "change_pct",
            "turnover",
            "bid1_price",
            "ask1_price",
            "limit_up",
            "limit_down",
        )
        for field in decimal_fields:
            val = raw.get(field)
            raw[field] = str(val) if isinstance(val, Decimal) else val
        return raw


def now_bjt() -> datetime:
    """Return current Beijing Time (UTC+8)."""
    return datetime.now(tz=BJT)


def now_bjt_iso() -> str:
    """Return current Beijing Time as ISO-8601 string."""
    return now_bjt().isoformat(timespec="seconds")


def _to_decimal(val: Any, default: Decimal | None = Decimal("0")) -> Decimal | None:
    if val is None:
        return default
    text = str(val).strip()
    if text in ("", "-", "--", "null", "None"):
        return default
    try:
        return Decimal(text)
    except InvalidOperation:
        return default


def _to_int(val: Any, default: int | None = 0) -> int | None:
    dec = _to_decimal(val, None)
    if dec is None:
        return default
    try:
        return int(dec)
    except (ValueError, OverflowError):
        return default


def _round_dec(val: Decimal, places: int) -> Decimal:
    quant = Decimal("1").scaleb(-places)
    return val.quantize(quant, rounding=ROUND_HALF_UP)


def _format_tencent_time(raw_ts: str) -> str:
    """Convert 'YYYYMMDDHHMMSS' into 'YYYY-MM-DD HH:MM:SS'."""
    digits = "".join(ch for ch in raw_ts.strip() if ch.isdigit())
    if len(digits) >= 14:
        dt = datetime.strptime(digits[:14], "%Y%m%d%H%M%S")
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    if len(digits) == 8:
        dt = datetime.strptime(digits, "%Y%m%d")
        return dt.strftime("%Y-%m-%d 00:00:00")
    return raw_ts.strip()


def _http_get(
    url: str,
    headers: dict[str, str] | None = None,
    timeout: int = 8,
    max_retries: int = 2,
) -> bytes:
    """Perform HTTP GET with retries and short exponential backoff."""
    req_headers = {"User-Agent": DEFAULT_USER_AGENT}
    if headers:
        req_headers.update(headers)

    last_err: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            req = urllib.request.Request(url, headers=req_headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if resp.status != 200:
                    raise MarketDataError(f"HTTP {resp.status} from {url}")
                return resp.read()
        except (urllib.error.URLError, TimeoutError, OSError, MarketDataError) as exc:
            last_err = exc
            if attempt < max_retries:
                time.sleep(0.5 * (attempt + 1))
    raise MarketDataError(f"Request failed after {max_retries + 1} attempts ({url}): {last_err}")


def _normalize_symbols(symbols: list[str]) -> list[str]:
    return [s.strip().lower() for s in symbols if s.strip()]


def _is_suspended_quote(
    asset_type: str,
    price: Decimal,
    open_price: Decimal,
    volume: int,
) -> bool:
    if price <= 0:
        return True
    if asset_type in ("index", "repo"):
        return False
    return open_price <= 0 and volume <= 0


def fetch_tencent_quotes(
    symbols: list[str],
    universe_map: dict[str, dict[str, Any]] | None = None,
    timeout: int = 8,
    max_retries: int = 2,
) -> dict[str, Quote]:
    """Primary source: Tencent Finance (qt.gtimg.cn)."""
    norm_symbols = _normalize_symbols(symbols)
    if not norm_symbols:
        return {}

    meta_map = universe_map if universe_map is not None else get_universe_map()
    url = f"https://qt.gtimg.cn/q={','.join(norm_symbols)}"
    raw = _http_get(
        url,
        headers={"Referer": "https://gu.qq.com/"},
        timeout=timeout,
        max_retries=max_retries,
    )
    text = raw.decode("gbk", errors="replace")
    fetched_at = now_bjt_iso()
    results: dict[str, Quote] = {}

    for line in text.strip().splitlines():
        line = line.strip()
        if not line.startswith("v_") or "=" not in line:
            continue
        key, rest = line.split("=", 1)
        symbol = key[2:].strip().lower()
        payload = rest.strip().rstrip(";").strip('"')
        if not payload:
            continue
        fields = payload.split("~")
        if len(fields) < 38:
            continue

        asset_type = meta_map.get(symbol, {}).get("asset_type", "etf")
        name = fields[1].strip() or meta_map.get(symbol, {}).get("name", symbol)
        code = fields[2].strip() or symbol[2:]
        price = _to_decimal(fields[3], Decimal("0")) or Decimal("0")
        prev_close = _to_decimal(fields[4], Decimal("0")) or Decimal("0")
        open_price = _to_decimal(fields[5], Decimal("0")) or Decimal("0")
        volume = _to_int(fields[6], 0) or 0
        bid1_price = _to_decimal(fields[9], None)
        bid1_vol = _to_int(fields[10], None)
        ask1_price = _to_decimal(fields[19], None)
        ask1_vol = _to_int(fields[20], None)
        quote_time = _format_tencent_time(fields[30])
        change_amount = _to_decimal(fields[31], None)
        change_pct = _to_decimal(fields[32], None)
        high = _to_decimal(fields[33], Decimal("0")) or Decimal("0")
        low = _to_decimal(fields[34], Decimal("0")) or Decimal("0")
        # Field 37 is turnover in 10,000 CNY (万元)
        turnover_wan = _to_decimal(fields[37], Decimal("0")) or Decimal("0")
        turnover = turnover_wan * Decimal("10000")
        limit_up = _to_decimal(fields[47], None) if len(fields) > 47 else None
        limit_down = _to_decimal(fields[48], None) if len(fields) > 48 else None

        if change_amount is None:
            change_amount = price - prev_close if prev_close > 0 else Decimal("0")
        if change_pct is None:
            change_pct = (
                _round_dec((price - prev_close) / prev_close * Decimal("100"), 2)
                if prev_close > 0
                else Decimal("0")
            )

        if bid1_price is not None and bid1_price <= 0:
            bid1_price = None
            bid1_vol = None
        if ask1_price is not None and ask1_price <= 0:
            ask1_price = None
            ask1_vol = None
        if limit_up is not None and limit_up <= 0:
            limit_up = None
        if limit_down is not None and limit_down <= 0:
            limit_down = None

        is_suspended = _is_suspended_quote(asset_type, price, open_price, volume)

        results[symbol] = Quote(
            symbol=symbol,
            code=code,
            name=name,
            source="tencent",
            price=price,
            prev_close=prev_close,
            open_price=open_price,
            high=high,
            low=low,
            change_amount=change_amount,
            change_pct=change_pct,
            volume=volume,
            turnover=turnover,
            bid1_price=bid1_price,
            bid1_vol=bid1_vol,
            ask1_price=ask1_price,
            ask1_vol=ask1_vol,
            limit_up=limit_up,
            limit_down=limit_down,
            quote_time=quote_time,
            fetched_at=fetched_at,
            is_suspended=is_suspended,
        )

    missing = [s for s in norm_symbols if s not in results]
    if missing:
        raise MarketDataError(f"Tencent missing symbols: {', '.join(missing)}")
    return results


def _symbol_to_eastmoney_secid(symbol: str) -> str:
    if symbol.startswith("sh"):
        return f"1.{symbol[2:]}"
    if symbol.startswith("sz"):
        return f"0.{symbol[2:]}"
    raise MarketDataError(f"Unsupported symbol market prefix for Eastmoney: {symbol}")


def fetch_eastmoney_quotes(
    symbols: list[str],
    universe_map: dict[str, dict[str, Any]] | None = None,
    timeout: int = 8,
    max_retries: int = 2,
) -> dict[str, Quote]:
    """Secondary source: Eastmoney (push2.eastmoney.com)."""
    norm_symbols = _normalize_symbols(symbols)
    if not norm_symbols:
        return {}

    meta_map = universe_map if universe_map is not None else get_universe_map()
    secids = ",".join(_symbol_to_eastmoney_secid(s) for s in norm_symbols)
    url = (
        "https://push2.eastmoney.com/api/qt/ulist.np/get"
        "?fltt=2&invt=2"
        "&fields=f2,f3,f4,f5,f6,f12,f13,f14,f15,f16,f17,f18,f124,f292"
        f"&secids={secids}"
    )
    raw = _http_get(
        url,
        headers={"Referer": "https://quote.eastmoney.com/"},
        timeout=timeout,
        max_retries=max_retries,
    )
    data = json.loads(raw.decode("utf-8"))
    diff = (data.get("data") or {}).get("diff")
    if not diff:
        raise MarketDataError("Eastmoney returned empty data.diff")

    items = diff.values() if isinstance(diff, dict) else diff
    fetched_at = now_bjt_iso()
    results: dict[str, Quote] = {}

    for item in items:
        code = str(item.get("f12", "")).strip()
        market_flag = item.get("f13")
        prefix = "sh" if str(market_flag) == "1" else "sz"
        symbol = f"{prefix}{code}".lower()
        asset_type = meta_map.get(symbol, {}).get("asset_type", "etf")
        name = str(item.get("f14", "")).strip() or meta_map.get(symbol, {}).get("name", symbol)

        price = _to_decimal(item.get("f2"), Decimal("0")) or Decimal("0")
        change_pct = _to_decimal(item.get("f3"), Decimal("0")) or Decimal("0")
        change_amount = _to_decimal(item.get("f4"), Decimal("0")) or Decimal("0")
        volume = _to_int(item.get("f5"), 0) or 0
        turnover = _to_decimal(item.get("f6"), Decimal("0")) or Decimal("0")
        high = _to_decimal(item.get("f15"), Decimal("0")) or Decimal("0")
        low = _to_decimal(item.get("f16"), Decimal("0")) or Decimal("0")
        open_price = _to_decimal(item.get("f17"), Decimal("0")) or Decimal("0")
        prev_close = _to_decimal(item.get("f18"), Decimal("0")) or Decimal("0")

        epoch_val = _to_int(item.get("f124"), None)
        if epoch_val and epoch_val > 0:
            quote_time = datetime.fromtimestamp(epoch_val, tz=BJT).strftime("%Y-%m-%d %H:%M:%S")
        else:
            quote_time = now_bjt().strftime("%Y-%m-%d %H:%M:%S")

        is_suspended = _is_suspended_quote(asset_type, price, open_price, volume)

        results[symbol] = Quote(
            symbol=symbol,
            code=code,
            name=name,
            source="eastmoney",
            price=price,
            prev_close=prev_close,
            open_price=open_price,
            high=high,
            low=low,
            change_amount=change_amount,
            change_pct=change_pct,
            volume=volume,
            turnover=turnover,
            bid1_price=None,
            bid1_vol=None,
            ask1_price=None,
            ask1_vol=None,
            limit_up=None,
            limit_down=None,
            quote_time=quote_time,
            fetched_at=fetched_at,
            is_suspended=is_suspended,
        )

    missing = [s for s in norm_symbols if s not in results]
    if missing:
        raise MarketDataError(f"Eastmoney missing symbols: {', '.join(missing)}")
    return results


def fetch_sina_quotes(
    symbols: list[str],
    universe_map: dict[str, dict[str, Any]] | None = None,
    timeout: int = 8,
    max_retries: int = 2,
) -> dict[str, Quote]:
    """Tertiary source: Sina Finance (hq.sinajs.cn)."""
    norm_symbols = _normalize_symbols(symbols)
    if not norm_symbols:
        return {}

    meta_map = universe_map if universe_map is not None else get_universe_map()
    url = f"https://hq.sinajs.cn/list={','.join(norm_symbols)}"
    raw = _http_get(
        url,
        headers={"Referer": "https://finance.sina.com.cn"},
        timeout=timeout,
        max_retries=max_retries,
    )
    text = raw.decode("gbk", errors="replace")
    fetched_at = now_bjt_iso()
    results: dict[str, Quote] = {}

    for line in text.strip().splitlines():
        line = line.strip()
        if not line.startswith("var hq_str_") or "=" not in line:
            continue
        key, rest = line.split("=", 1)
        symbol = key[len("var hq_str_") :].strip().lower()
        payload = rest.strip().rstrip(";").strip('"')
        if not payload:
            continue
        fields = payload.split(",")
        if len(fields) < 32:
            continue

        asset_type = meta_map.get(symbol, {}).get("asset_type", "etf")
        name = fields[0].strip() or meta_map.get(symbol, {}).get("name", symbol)
        code = symbol[2:]
        open_price = _to_decimal(fields[1], Decimal("0")) or Decimal("0")
        prev_close = _to_decimal(fields[2], Decimal("0")) or Decimal("0")
        price = _to_decimal(fields[3], Decimal("0")) or Decimal("0")
        high = _to_decimal(fields[4], Decimal("0")) or Decimal("0")
        low = _to_decimal(fields[5], Decimal("0")) or Decimal("0")
        # Sina volume is in shares for ETFs/stocks; convert to hands (// 100) only for display consistency? Keep raw shares or normalize:
        # We preserve raw integer volume; bid1/ask1 vol also from fields[10]/fields[20].
        volume = _to_int(fields[8], 0) or 0
        turnover = _to_decimal(fields[9], Decimal("0")) or Decimal("0")
        bid1_vol = _to_int(fields[10], None)
        bid1_price = _to_decimal(fields[11], None)
        ask1_vol = _to_int(fields[20], None)
        ask1_price = _to_decimal(fields[21], None)
        date_str = fields[30].strip()
        time_str = fields[31].strip()
        quote_time = f"{date_str} {time_str}".strip()

        change_amount = price - prev_close if prev_close > 0 else Decimal("0")
        change_pct = (
            _round_dec(change_amount / prev_close * Decimal("100"), 2)
            if prev_close > 0
            else Decimal("0")
        )

        if bid1_price is not None and bid1_price <= 0:
            bid1_price = None
            bid1_vol = None
        if ask1_price is not None and ask1_price <= 0:
            ask1_price = None
            ask1_vol = None

        is_suspended = _is_suspended_quote(asset_type, price, open_price, volume)

        results[symbol] = Quote(
            symbol=symbol,
            code=code,
            name=name,
            source="sina",
            price=price,
            prev_close=prev_close,
            open_price=open_price,
            high=high,
            low=low,
            change_amount=change_amount,
            change_pct=change_pct,
            volume=volume,
            turnover=turnover,
            bid1_price=bid1_price,
            bid1_vol=bid1_vol,
            ask1_price=ask1_price,
            ask1_vol=ask1_vol,
            limit_up=None,
            limit_down=None,
            quote_time=quote_time,
            fetched_at=fetched_at,
            is_suspended=is_suspended,
        )

    missing = [s for s in norm_symbols if s not in results]
    if missing:
        raise MarketDataError(f"Sina missing symbols: {', '.join(missing)}")
    return results


SOURCE_FETCHERS = {
    "tencent": fetch_tencent_quotes,
    "eastmoney": fetch_eastmoney_quotes,
    "sina": fetch_sina_quotes,
}


def fetch_quotes_by_source(
    symbols: list[str],
    source: str,
    universe_map: dict[str, dict[str, Any]] | None = None,
    timeout: int = 8,
    max_retries: int = 2,
) -> dict[str, Quote]:
    """Fetch quotes from a single explicitly named live source."""
    key = source.strip().lower()
    if key not in SOURCE_FETCHERS:
        raise MarketDataError(f"Unknown quote source: {source}")
    return SOURCE_FETCHERS[key](
        symbols,
        universe_map=universe_map,
        timeout=timeout,
        max_retries=max_retries,
    )


def fetch_quotes_with_failover(
    symbols: list[str],
    preferred_sources: tuple[str, ...] | list[str] | None = None,
    config: dict[str, Any] | None = None,
) -> tuple[dict[str, Quote], str, list[dict[str, Any]]]:
    """Fetch quotes using ordered live sources with audit logging."""
    cfg = config or load_config()
    ds_cfg = cfg.get("data_sources", {})
    sources = tuple(preferred_sources or ds_cfg.get("preferred_order", ("tencent", "eastmoney", "sina")))
    timeout = int(ds_cfg.get("timeout_sec", 8))
    max_retries = int(ds_cfg.get("max_retries", 2))
    universe_map = get_universe_map(cfg)

    audit_log: list[dict[str, Any]] = []
    for src in sources:
        started = time.monotonic()
        try:
            quotes = fetch_quotes_by_source(
                symbols,
                source=src,
                universe_map=universe_map,
                timeout=timeout,
                max_retries=max_retries,
            )
            elapsed_ms = round((time.monotonic() - started) * 1000, 1)
            audit_log.append(
                {
                    "source": src,
                    "status": "ok",
                    "count": len(quotes),
                    "elapsed_ms": elapsed_ms,
                }
            )
            return quotes, src, audit_log
        except Exception as exc:  # noqa: BLE001
            elapsed_ms = round((time.monotonic() - started) * 1000, 1)
            audit_log.append(
                {
                    "source": src,
                    "status": "error",
                    "error": str(exc),
                    "elapsed_ms": elapsed_ms,
                }
            )

    raise MarketDataError(
        f"All live market data sources failed: {json.dumps(audit_log, ensure_ascii=False)}"
    )


def cross_check_sources(
    symbols: list[str],
    primary_source: str = "tencent",
    secondary_source: str = "eastmoney",
    max_diff_pct: Decimal = Decimal("0.005"),
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compare live quotes from two independent real sources."""
    cfg = config or load_config()
    universe_map = get_universe_map(cfg)
    ds_cfg = cfg.get("data_sources", {})
    timeout = int(ds_cfg.get("timeout_sec", 8))
    max_retries = int(ds_cfg.get("max_retries", 2))

    primary = fetch_quotes_by_source(symbols, primary_source, universe_map, timeout, max_retries)
    secondary = fetch_quotes_by_source(symbols, secondary_source, universe_map, timeout, max_retries)

    checks: dict[str, dict[str, Any]] = {}
    has_mismatch = False
    for sym in _normalize_symbols(symbols):
        q1 = primary[sym]
        q2 = secondary[sym]
        abs_diff = abs(q1.price - q2.price)
        rel_diff = (abs_diff / q1.price) if q1.price > 0 else Decimal("0")
        ok = rel_diff <= max_diff_pct
        if not ok:
            has_mismatch = True
        checks[sym] = {
            "symbol": sym,
            "primary_source": primary_source,
            "primary_price": str(q1.price),
            "secondary_source": secondary_source,
            "secondary_price": str(q2.price),
            "abs_diff": str(abs_diff),
            "rel_diff_pct": str(_round_dec(rel_diff * Decimal("100"), 4)),
            "status": "OK" if ok else "DIFF",
        }

    return {
        "primary": primary,
        "secondary": secondary,
        "checks": checks,
        "all_ok": not has_mismatch,
        "max_diff_pct": str(max_diff_pct * Decimal("100")),
    }
