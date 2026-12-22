import { useCallback, useEffect, useState } from 'react';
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

async function fetchJson<T>(path: string, bust: number): Promise<T> {
  const res = await fetch(`${path}?t=${bust}`, { cache: 'no-store' });
  if (!res.ok) {
    throw new Error(`加载 ${path} 失败 (HTTP ${res.status})`);
  }
  return res.json() as Promise<T>;
}

export function useLedgerData() {
  const [data, setData] = useState<LedgerBundle | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async (isRefresh = false) => {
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
      setData({ portfolio, trades, navHistory, briefs, achievements, snapshot, config });
    } catch (err) {
      setError(err instanceof Error ? err.message : '读取真实账本数据失败，请稍后重试');
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    void load(false);
  }, [load]);

  return { data, loading, refreshing, error, reload: () => load(true) };
}
