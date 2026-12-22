import type {
  AchievementsData,
  BucketKey,
  BucketSummary,
  LedgerBundle,
  NavPoint,
  PositionItem,
  SnapshotQuote,
} from '../types';
import { parseNum } from './format';
import type { LiveQuote, LiveSource } from './liveQuotes';

const ENDLESS_TITLES = ['波段大师', '趋势行者', '量化先锋', '复利宗师', '策略传奇'];

function round2(n: number): number {
  return Math.round((n + Number.EPSILON) * 100) / 100;
}

function round4(n: number): number {
  return Math.round((n + Number.EPSILON) * 10000) / 10000;
}

function calcEstimatedSellFee(assetType: 'etf' | 'stock', mv: number): number {
  if (mv <= 0) return 0;
  if (assetType === 'stock') {
    const comm = Math.max(5.0, round2(mv * 0.00015));
    const stamp = round2(mv * 0.0005);
    const transfer = round2(mv * 0.00001);
    return round2(comm + stamp + transfer);
  }
  return Math.max(0.1, round2(mv * 0.00005));
}

function recomputeLevel(
  base: AchievementsData,
  initCap: number,
  netAssets: number,
): Partial<AchievementsData> {
  const sorted = [...base.levels_roadmap].sort((a, b) => a.level - b.level);
  let curLevel = 1;
  let curTitle = '新手起航';
  let curTarget = initCap;

  for (const lv of sorted) {
    if (netAssets >= lv.target_nav) {
      curLevel = lv.level;
      curTitle = lv.title;
      curTarget = lv.target_nav;
    }
  }

  const lv5Target = initCap + 1500;
  const step = 500;
  if (netAssets >= lv5Target + step) {
    const extra = Math.floor((netAssets - lv5Target) / step);
    curLevel = 5 + extra;
    curTitle =
      extra <= ENDLESS_TITLES.length
        ? ENDLESS_TITLES[extra - 1]
        : `传奇宗师·${extra}阶`;
    curTarget = lv5Target + step * extra;
  }

  const nextCfg = sorted.find((lv) => lv.level === curLevel + 1);
  let nextLevel = curLevel + 1;
  let nextTitle = '';
  let nextTarget = lv5Target + step;
  if (nextCfg) {
    nextLevel = nextCfg.level;
    nextTitle = nextCfg.title;
    nextTarget = nextCfg.target_nav;
  } else {
    const extraIdx = Math.max(0, nextLevel - 6);
    nextTitle =
      extraIdx < ENDLESS_TITLES.length
        ? ENDLESS_TITLES[extraIdx]
        : `传奇宗师·${extraIdx + 1}阶`;
    nextTarget = lv5Target + step * Math.max(1, nextLevel - 5);
  }

  const span = nextTarget - curTarget;
  const progress =
    span > 0 ? Math.max(0, Math.min(100, round2(((netAssets - curTarget) / span) * 100))) : 100;
  const gap = Math.max(0, round2(nextTarget - netAssets));

  return {
    level: curLevel,
    title: curTitle,
    current_profit_rmb: round2(netAssets - initCap).toFixed(2),
    current_level_target_nav: curTarget.toFixed(2),
    next_level: nextLevel,
    next_title: nextTitle,
    next_level_target_nav: nextTarget.toFixed(2),
    gap_rmb_to_next: gap.toFixed(2),
    level_progress_pct: progress.toFixed(2),
  };
}

export function applyLiveQuotes(
  base: LedgerBundle,
  liveQuotes: Record<string, LiveQuote>,
  source: LiveSource,
  fetchedAt: string,
): LedgerBundle {
  // 1. Update snapshot quotes
  const nextQuotes: Record<string, SnapshotQuote> = { ...base.snapshot.quotes };
  for (const [sym, lq] of Object.entries(liveQuotes)) {
    const prev = nextQuotes[sym];
    const isIndex = prev?.asset_type === 'index';
    const priceDigits = isIndex ? 2 : 3;
    nextQuotes[sym] = {
      ...(prev ?? {
        symbol: sym,
        code: lq.code,
        name: lq.name,
        asset_type: 'etf',
        bucket: '',
        lot_cost_cny: null,
      }),
      source: lq.source,
      price: lq.price.toFixed(priceDigits),
      prev_close: lq.prev_close.toFixed(priceDigits),
      change_amount: lq.change_amount.toFixed(priceDigits),
      change_pct: lq.change_pct.toFixed(2),
      quote_time: lq.quote_time,
      fetched_at: lq.fetched_at,
      is_suspended: lq.price <= 0,
      lot_cost_cny: prev?.asset_type === 'etf' ? round2(lq.price * 100).toFixed(2) : null,
      cross_check: null,
    };
  }

  // 2. Determine live market date
  const sseLive = liveQuotes['sh000001'];
  const hs300Live = liveQuotes['sh000300'];
  const anyLive = sseLive ?? Object.values(liveQuotes)[0];
  const liveDate = anyLive?.quote_time ? anyLive.quote_time.slice(0, 10) : base.portfolio.last_trade_date;

  // 3. Revalue positions with exact fee rules
  const cash = parseNum(base.portfolio.cash);
  const initCap = parseNum(base.portfolio.initial_capital, 10000);
  const bucketMv: Record<BucketKey, number> = { aggressive: 0, core: 0, defensive: 0 };
  let totalMv = 0;
  let totalExitFees = 0;

  const nextPositions: Record<string, PositionItem> = {};
  for (const [sym, pos] of Object.entries(base.portfolio.positions)) {
    const lq = liveQuotes[sym];
    const price = lq && lq.price > 0 ? lq.price : parseNum(pos.last_price);
    const prevClose = lq && lq.prev_close > 0 ? lq.prev_close : parseNum(pos.prev_close, price);
    const dayPct = lq ? lq.change_pct : parseNum(pos.day_change_pct);
    const qTime = lq ? lq.quote_time : pos.quote_time;

    const shares = pos.total_lots * 100;
    const mv = round2(price * shares);
    const estFee = calcEstimatedSellFee(pos.asset_type, mv);
    const costBasis = parseNum(pos.cost_basis);
    const grossPnl = round2(mv - costBasis);
    const netPnl = round2(mv - estFee - costBasis);
    const netPnlPct = costBasis > 0 ? round2((netPnl / costBasis) * 100) : 0;

    nextPositions[sym] = {
      ...pos,
      total_shares: shares,
      last_price: price.toFixed(pos.asset_type === 'etf' ? 3 : 2),
      prev_close: prevClose.toFixed(pos.asset_type === 'etf' ? 3 : 2),
      day_change_pct: dayPct.toFixed(2),
      market_value: mv.toFixed(2),
      estimated_sell_fee: estFee.toFixed(2),
      gross_pnl: grossPnl.toFixed(2),
      net_pnl: netPnl.toFixed(2),
      net_pnl_pct: netPnlPct.toFixed(2),
      quote_time: qTime,
    };

    totalMv += mv;
    totalExitFees += estFee;
    if (pos.bucket in bucketMv) {
      bucketMv[pos.bucket] += mv;
    }
  }

  totalMv = round2(totalMv);
  totalExitFees = round2(totalExitFees);
  const totalAssets = round2(cash + totalMv);
  const netAssets = round2(totalAssets - totalExitFees);

  const cumPnl = round2(totalAssets - initCap);
  const cumNetPnl = round2(netAssets - initCap);
  const cumRetPct = initCap > 0 ? round2((cumPnl / initCap) * 100) : 0;
  const cumNetRetPct = initCap > 0 ? round2((cumNetPnl / initCap) * 100) : 0;
  const nav = initCap > 0 ? round4(totalAssets / initCap) : 1;
  const netNav = initCap > 0 ? round4(netAssets / initCap) : 1;

  // Baseline for today's P&L: last nav_history row strictly before liveDate
  const prevRows = base.navHistory.filter((r) => r.trade_date < liveDate);
  const baseToday =
    prevRows.length > 0 ? parseNum(prevRows[prevRows.length - 1].total_assets, initCap) : initCap;
  const todayPnl = round2(totalAssets - baseToday);
  const todayRetPct = baseToday > 0 ? round2((todayPnl / baseToday) * 100) : 0;

  // 4. Recompute bucket actual vs target weights
  const nextBuckets = { ...base.portfolio.buckets } as Record<BucketKey, BucketSummary>;
  for (const bkey of ['aggressive', 'core', 'defensive'] as BucketKey[]) {
    const oldB = base.portfolio.buckets[bkey];
    if (!oldB) continue;
    const etfVal = round2(bucketMv[bkey]);
    const actualVal = bkey === 'defensive' ? round2(etfVal + cash) : etfVal;
    const actualW = totalAssets > 0 ? round4(actualVal / totalAssets) : 0;
    const targetW = parseNum(oldB.target_weight);
    const driftPp = round2((actualW - targetW) * 100);
    nextBuckets[bkey] = {
      ...oldB,
      actual_weight: actualW.toFixed(4),
      actual_pct: round2(actualW * 100).toFixed(2),
      drift_pp: driftPp.toFixed(2),
      market_value: actualVal.toFixed(2),
      etf_value: etfVal.toFixed(2),
      ...(bkey === 'defensive' ? { cash_value: cash.toFixed(2) } : {}),
    };
  }

  // 5. Update/append live intraday point in navHistory
  const nextNavHistory: NavPoint[] = [...base.navHistory];
  if (nextNavHistory.length > 0) {
    const baseHs300 = parseNum(nextNavHistory[0].hs300_close, hs300Live?.price ?? 0);
    const hs300Price = hs300Live?.price ?? parseNum(nextNavHistory[nextNavHistory.length - 1].hs300_close);
    const hs300Nav = baseHs300 > 0 && hs300Price > 0 ? round4(hs300Price / baseHs300) : 1;
    const excessPct = round2((nav - hs300Nav) * 100);
    const liveRow: NavPoint = {
      trade_date: liveDate,
      session: 'live',
      updated_at: fetchedAt,
      total_assets: totalAssets.toFixed(2),
      net_assets_after_exit_fee: netAssets.toFixed(2),
      cash: cash.toFixed(2),
      nav: nav.toFixed(4),
      net_nav: netNav.toFixed(4),
      daily_pnl: todayPnl.toFixed(2),
      daily_return_pct: todayRetPct.toFixed(2),
      cumulative_return_pct: cumRetPct.toFixed(2),
      hs300_close: hs300Price.toFixed(2),
      hs300_day_pct: (hs300Live?.change_pct ?? 0).toFixed(2),
      hs300_nav: hs300Nav.toFixed(4),
      sse_close: (sseLive?.price ?? parseNum(nextNavHistory[nextNavHistory.length - 1].sse_close)).toFixed(2),
      sse_day_pct: (sseLive?.change_pct ?? 0).toFixed(2),
      excess_return_pct: excessPct.toFixed(2),
    };
    const lastIdx = nextNavHistory.length - 1;
    if (nextNavHistory[lastIdx].trade_date === liveDate) {
      nextNavHistory[lastIdx] = liveRow;
    } else if (liveDate > nextNavHistory[lastIdx].trade_date) {
      nextNavHistory.push(liveRow);
    }
  }

  // 6. Recompute RPG level, HP & shield
  const drawdown = Math.max(0, initCap - totalAssets);
  const hpPct = Math.max(0, Math.min(100, round2((1 - drawdown / (initCap * 0.1)) * 100)));
  const shieldRmb = Math.max(0, round2(netAssets - initCap));
  const shieldPct = Math.max(0, Math.min(100, round2((shieldRmb / 1500) * 100)));

  return {
    ...base,
    snapshot: {
      ...base.snapshot,
      fetched_at: fetchedAt,
      source_used: source,
      quotes: nextQuotes,
    },
    portfolio: {
      ...base.portfolio,
      last_updated: fetchedAt,
      data_source: source,
      total_market_value: totalMv.toFixed(2),
      total_assets: totalAssets.toFixed(2),
      total_estimated_sell_fees: totalExitFees.toFixed(2),
      net_assets_after_exit_fee: netAssets.toFixed(2),
      cumulative_pnl: cumPnl.toFixed(2),
      cumulative_net_pnl: cumNetPnl.toFixed(2),
      cumulative_return_pct: cumRetPct.toFixed(2),
      cumulative_net_return_pct: cumNetRetPct.toFixed(2),
      today_pnl: todayPnl.toFixed(2),
      today_return_pct: todayRetPct.toFixed(2),
      nav: nav.toFixed(4),
      net_nav: netNav.toFixed(4),
      positions: nextPositions,
      buckets: nextBuckets,
    },
    navHistory: nextNavHistory,
    achievements: {
      ...base.achievements,
      updated_at: fetchedAt,
      total_assets: totalAssets.toFixed(2),
      net_assets_after_exit_fee: netAssets.toFixed(2),
      hp_pct: hpPct.toFixed(2),
      shield_rmb: shieldRmb.toFixed(2),
      shield_pct: shieldPct.toFixed(2),
      ...recomputeLevel(base.achievements, initCap, netAssets),
    },
  };
}
