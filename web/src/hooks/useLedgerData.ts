import { useCallback, useEffect, useRef, useState } from 'react';
import type {
  AchievementsData,
  AppConfig,
  DailyBrief,
  LedgerBundle,
  MarketSnapshot,
  NavPoint,
  PortfolioData,
  TradeRecord,
} from '../types';
import {
  fetchLiveQuotes,
  isCnTradingHoursNow,
  type LiveSource,
} from '../utils/liveQuotes';
import { applyLiveQuotes } from '../utils/revalueLedger';

export interface LiveQuoteState {
  status: 'connecting' | 'live_trading' | 'live_closed' | 'error';
  source: LiveSource | null;
  fetchedAt: string | null;
  error: string | null;
}

const POLL_INTERVAL_MS = 15_000;

async function fetchJson<T>(path: string, bust: number): Promise<T> {
  const res = await fetch(`${path}?t=${bust}`, { cache: 'no-store' });
  if (!res.ok) {
    throw new Error(`加载 ${path} 失败 (HTTP ${res.status})`);
  }
  return res.json() as Promise<T>;
}

function collectTrackedSymbols(bundle: LedgerBundle): string[] {
  const set = new Set<string>([
    'sh000001',
    'sz399006',
    'sh000688',
    'sh000300',
    'sh204001',
    ...Object.keys(bundle.snapshot.quotes || {}),
    ...Object.keys(bundle.portfolio.positions || {}),
  ]);
  return Array.from(set).filter(Boolean);
}

export function useLedgerData() {
  const baseRef = useRef<LedgerBundle | null>(null);
  const [data, setData] = useState<LedgerBundle | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [liveState, setLiveState] = useState<LiveQuoteState>({
    status: 'connecting',
    source: null,
    fetchedAt: null,
    error: null,
  });

  const refreshLiveOnly = useCallback(async (baseBundle?: LedgerBundle) => {
    const target = baseBundle ?? baseRef.current;
    if (!target) return;
    setLiveState((prev) => ({
      ...prev,
      status: prev.fetchedAt ? prev.status : 'connecting',
      error: null,
    }));
    try {
      const symbols = collectTrackedSymbols(target);
      const batch = await fetchLiveQuotes(symbols);
      const updated = applyLiveQuotes(target, batch.quotes, batch.source, batch.fetchedAt);
      setData(updated);
      setLiveState({
        status: isCnTradingHoursNow() ? 'live_trading' : 'live_closed',
        source: batch.source,
        fetchedAt: batch.fetchedAt,
        error: null,
      });
    } catch (err) {
      setLiveState({
        status: 'error',
        source: null,
        fetchedAt: null,
        error: err instanceof Error ? err.message : '实时行情直连失败',
      });
    }
  }, []);

  const loadAll = useCallback(
    async (isRefresh = false) => {
      if (isRefresh) setRefreshing(true);
      else setLoading(true);
      setError(null);
      const bust = Date.now();
      try {
        const [portfolio, trades, navHistory, briefs, achievements, snapshot, config] =
          await Promise.all([
            fetchJson<PortfolioData>('./data/portfolio.json', bust),
            fetchJson<TradeRecord[]>('./data/trades.json', bust),
            fetchJson<NavPoint[]>('./data/nav_history.json', bust),
            fetchJson<DailyBrief[]>('./data/daily_briefs.json', bust),
            fetchJson<AchievementsData>('./data/achievements.json', bust),
            fetchJson<MarketSnapshot>('./data/market_snapshot.json', bust),
            fetchJson<AppConfig>('./data/config.json', bust),
          ]);
        const bundle: LedgerBundle = {
          portfolio,
          trades,
          navHistory,
          briefs,
          achievements,
          snapshot,
          config,
        };
        baseRef.current = bundle;
        setData(bundle);
        setLoading(false);
        await refreshLiveOnly(bundle);
      } catch (err) {
        setError(err instanceof Error ? err.message : '读取真实账本数据失败，请稍后重试');
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [refreshLiveOnly],
  );

  useEffect(() => {
    void loadAll(false);
  }, [loadAll]);

  // 15-second real-time auto-poll during A-share trading hours when tab is visible
  useEffect(() => {
    const timer = window.setInterval(() => {
      if (document.visibilityState === 'visible' && isCnTradingHoursNow() && baseRef.current) {
        void refreshLiveOnly();
      }
    }, POLL_INTERVAL_MS);

    const onVisibility = () => {
      if (document.visibilityState === 'visible' && isCnTradingHoursNow() && baseRef.current) {
        void refreshLiveOnly();
      }
    };
    document.addEventListener('visibilitychange', onVisibility);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener('visibilitychange', onVisibility);
    };
  }, [refreshLiveOnly]);

  return {
    data,
    loading,
    refreshing,
    error,
    liveState,
    reload: () => loadAll(true),
  };
}
