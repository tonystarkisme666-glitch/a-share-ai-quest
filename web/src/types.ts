export type BucketKey = 'aggressive' | 'core' | 'defensive';

export interface PositionItem {
  symbol: string;
  code: string;
  name: string;
  quote_name: string;
  asset_type: 'etf' | 'stock';
  bucket: BucketKey;
  total_lots: number;
  total_shares: number;
  available_lots: number;
  locked_lots: number;
  cost_basis: string;
  avg_cost: string;
  last_price: string;
  prev_close: string;
  day_change_pct: string;
  market_value: string;
  estimated_sell_fee: string;
  gross_pnl: string;
  net_pnl: string;
  net_pnl_pct: string;
  last_buy_date: string;
  quote_time: string;
}

export interface BucketSummary {
  label: string;
  target_weight: string;
  actual_weight: string;
  target_pct: string;
  actual_pct: string;
  drift_pp: string;
  market_value: string;
  etf_value: string;
  cash_value?: string;
}

export interface PortfolioData {
  currency: string;
  start_date: string;
  last_updated: string;
  last_trade_date: string;
  last_unlock_date: string;
  last_repo_date: string | null;
  data_source: string | null;
  initial_capital: string;
  cash: string;
  total_market_value: string;
  total_assets: string;
  total_estimated_sell_fees: string;
  net_assets_after_exit_fee: string;
  cumulative_pnl: string;
  cumulative_net_pnl: string;
  cumulative_return_pct: string;
  cumulative_net_return_pct: string;
  today_pnl: string;
  today_return_pct: string;
  realized_pnl_total: string;
  cumulative_fees: string;
  cumulative_repo_interest: string;
  nav: string;
  net_nav: string;
  trading_days_count: number;
  consecutive_hold_patrols: number;
  positions: Record<string, PositionItem>;
  buckets: Record<BucketKey, BucketSummary>;
}

export interface TradeRecord {
  id: string;
  trade_date: string;
  executed_at: string;
  session: string;
  side: 'BUY' | 'SELL' | 'REPO_INTEREST';
  symbol: string;
  code: string;
  name: string;
  bucket: string;
  asset_type: string;
  lots: number;
  shares: number;
  price: string;
  gross_amount: string;
  commission: string;
  stamp_duty: string;
  transfer_fee: string;
  total_fee: string;
  net_cash_delta: string;
  realized_pnl: string | null;
  realized_pnl_pct: string | null;
  interest_days?: number;
  rule_code: string;
  reason: string;
  source: string;
  quote_time: string;
}

export interface NavPoint {
  trade_date: string;
  session: string;
  updated_at: string;
  total_assets: string;
  net_assets_after_exit_fee: string;
  cash: string;
  nav: string;
  net_nav: string;
  daily_pnl: string;
  daily_return_pct: string;
  cumulative_return_pct: string;
  hs300_close: string;
  hs300_day_pct: string;
  hs300_nav: string;
  sse_close: string;
  sse_day_pct: string;
  excess_return_pct: string;
}

export interface BriefIndexInfo {
  name: string;
  price: string;
  change_pct: string;
  change_amount: string;
  quote_time: string;
}

export interface DailyBrief {
  id: string;
  trade_date: string;
  created_at: string;
  session: string;
  status: 'TRADED' | 'HOLD' | 'REPO' | 'ERROR';
  title: string;
  summary: string;
  trades_count: number;
  trade_ids: string[];
  total_fees: string;
  repo_interest: string;
  data_source: string;
  indices: Record<string, BriefIndexInfo>;
}

export interface LevelRoadmapItem {
  level: number;
  title: string;
  min_profit: number;
  min_return_pct: number;
  target_nav: number;
}

export interface BadgeItem {
  id: string;
  name: string;
  icon: string;
  desc: string;
  unlocked: boolean;
  progress: string;
  unlocked_at: string | null;
}

export interface AchievementsData {
  updated_at: string;
  initial_capital: string;
  total_assets: string;
  net_assets_after_exit_fee: string;
  hp_pct: string;
  shield_rmb: string;
  shield_pct: string;
  unlocked_count: number;
  total_badges: number;
  level: number;
  title: string;
  current_profit_rmb: string;
  current_level_target_nav: string;
  next_level: number;
  next_title: string;
  next_level_target_nav: string;
  gap_rmb_to_next: string;
  level_progress_pct: string;
  levels_roadmap: LevelRoadmapItem[];
  badges: BadgeItem[];
}

export interface SnapshotQuote {
  symbol: string;
  code: string;
  name: string;
  source: string;
  price: string;
  prev_close: string;
  change_amount: string;
  change_pct: string;
  quote_time: string;
  fetched_at: string;
  is_suspended: boolean;
  asset_type: string;
  bucket: string;
  lot_cost_cny: string | null;
  cross_check?: {
    status: string;
    abs_diff: string;
    secondary_source: string;
  } | null;
}

export interface MarketSnapshot {
  fetched_at: string;
  source_used: string;
  cross_check_enabled: boolean;
  cross_check_all_ok: boolean | null;
  quotes: Record<string, SnapshotQuote>;
}

export interface AppConfig {
  project_name: string;
  initial_capital: number;
  rules: {
    stop_loss_aggressive_pct: number;
    take_profit_low_pct: number;
    take_profit_high_pct: number;
    rebalance_drift_pct: number;
  };
  fees: {
    repo: {
      enabled: boolean;
      min_cash: number;
    };
  };
}

export interface LedgerBundle {
  portfolio: PortfolioData;
  trades: TradeRecord[];
  navHistory: NavPoint[];
  briefs: DailyBrief[];
  achievements: AchievementsData;
  snapshot: MarketSnapshot;
  config: AppConfig;
}
