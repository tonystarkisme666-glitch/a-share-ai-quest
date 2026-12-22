import { AlertTriangle, Monitor, RefreshCw, ShieldCheck, Smartphone, ArrowLeftRight } from 'lucide-react';
import type { LiveQuoteState } from '../hooks/useLedgerData';
import type { MarketSnapshot } from '../types';
import { fmtBeijingMinute, fmtPct, fmtSourceLabel, getDeltaTextClass } from '../utils/format';

interface TopStatusBarProps {
  snapshot: MarketSnapshot;
  lastUpdated: string;
  liveState: LiveQuoteState;
  viewMode: 'phone' | 'desktop';
  onToggleView: () => void;
  cnColors: boolean;
  onToggleColors: () => void;
  refreshing: boolean;
  onRefresh: () => void;
}

const INDEX_SYMBOLS = [
  { symbol: 'sh000001', label: '上证指数' },
  { symbol: 'sz399006', label: '创业板指' },
  { symbol: 'sh000688', label: '科创50' },
];

export function TopStatusBar({
  snapshot,
  lastUpdated,
  liveState,
  viewMode,
  onToggleView,
  cnColors,
  onToggleColors,
  refreshing,
  onRefresh,
}: TopStatusBarProps) {
  const repoQuote = snapshot.quotes['sh204001'];
  const sseQuote = snapshot.quotes['sh000001'];
  const quoteTime = sseQuote?.quote_time ? sseQuote.quote_time.slice(0, 19) : fmtBeijingMinute(snapshot.fetched_at);
  const liveTimeShort = liveState.fetchedAt ? liveState.fetchedAt.slice(11, 19) : '';
  const sourceText =
    liveState.source !== null
      ? `${fmtSourceLabel(liveState.source)}直连`
      : `${fmtSourceLabel(snapshot.source_used)}${snapshot.cross_check_all_ok ? ' · 双源已验' : ''}`;
  const dotClass =
    liveState.status === 'live_trading'
      ? 'bg-emerald-500 animate-pulse shadow-[0_0_0_3px_rgba(16,185,129,0.28)]'
      : liveState.status === 'live_closed'
      ? 'bg-emerald-500 shadow-[0_0_0_3px_rgba(16,185,129,0.18)]'
      : liveState.status === 'error'
      ? 'bg-amber-500 shadow-[0_0_0_3px_rgba(245,158,11,0.2)]'
      : 'bg-sky-500 animate-pulse';
  const liveBadgeText =
    liveState.status === 'live_trading'
      ? `盘中实时直连 · 15秒自动刷新${liveTimeShort ? ` (${liveTimeShort})` : ''}`
      : liveState.status === 'live_closed'
      ? `实时行情直连 · 当前休市${liveTimeShort ? ` (${liveTimeShort})` : ''}`
      : liveState.status === 'error'
      ? '实时直连异常 · 已回退云端快照'
      : '正在直连实时行情...';

  return (
    <header className="sticky top-0 z-30 bg-white/95 backdrop-blur border-b border-slate-100">
      <div className="px-4 pt-3 pb-2.5 space-y-2.5">
        {/* Title & Controls */}
        <div className="flex items-center justify-between gap-2">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <span className={`inline-flex h-2 w-2 rounded-full ${dotClass}`} />
              <h1 className="text-[15px] font-bold tracking-tight text-slate-900 whitespace-nowrap">
                A股1万元AI模拟炒股
              </h1>
              {viewMode === 'desktop' && (
                <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2 py-0.5 text-[10px] font-semibold text-amber-700 whitespace-nowrap shrink-0">
                  升级打怪
                </span>
              )}
            </div>
            <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px] text-slate-500 num">
              <span>同步 {fmtBeijingMinute(lastUpdated)} (BJT)</span>
              <span className="text-slate-300">|</span>
              <span className="inline-flex items-center gap-1 text-slate-600 font-medium">
                <ShieldCheck className="h-3 w-3 text-emerald-600" />
                {sourceText}
              </span>
              {repoQuote && (
                <>
                  <span className="text-slate-300">|</span>
                  <span className="rounded bg-indigo-50 px-1.5 py-0.5 text-[10px] font-semibold text-indigo-700">
                    GC001 {Number(repoQuote.price).toFixed(3)}%
                  </span>
                </>
              )}
            </div>
          </div>

          <div className="flex items-center gap-1.5 shrink-0">
            <button
              type="button"
              onClick={onToggleColors}
              title="切换涨跌配色习惯"
              className="inline-flex items-center gap-1 rounded-full border border-slate-200 bg-slate-50 px-2 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-100 transition whitespace-nowrap"
            >
              <ArrowLeftRight className="h-3 w-3 shrink-0" />
              <span>{cnColors ? '红涨绿跌' : '绿涨红跌'}</span>
            </button>
            <button
              type="button"
              onClick={onToggleView}
              title="切换手机竖屏 / 电脑宽屏视图"
              className="inline-flex items-center gap-1 rounded-full border border-slate-200 bg-slate-900 px-2 py-1 text-[11px] font-medium text-white hover:bg-slate-800 transition whitespace-nowrap"
            >
              {viewMode === 'phone' ? (
                <>
                  <Monitor className="h-3 w-3" />
                  <span>电脑宽屏</span>
                </>
              ) : (
                <>
                  <Smartphone className="h-3 w-3" />
                  <span>手机竖屏</span>
                </>
              )}
            </button>
            <button
              type="button"
              onClick={onRefresh}
              aria-label="刷新账本"
              title="重新读取最新账本数据"
              className="inline-flex h-7 w-7 items-center justify-center rounded-full border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 transition"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? 'animate-spin' : ''}`} />
            </button>
          </div>
        </div>

        {/* 3 Real A-share Indices */}
        <div className="grid grid-cols-3 gap-2">
          {INDEX_SYMBOLS.map(({ symbol, label }) => {
            const q = snapshot.quotes[symbol];
            const pct = q ? q.change_pct : '0';
            const deltaCls = getDeltaTextClass(pct, cnColors);
            return (
              <div
                key={symbol}
                className="rounded-xl bg-slate-50/90 border border-slate-100 px-2.5 py-1.5 flex flex-col"
              >
                <div className="flex items-center justify-between gap-1">
                  <span className="text-[11px] font-medium text-slate-500">{label}</span>
                  <span className={`text-[10px] font-semibold num ${deltaCls}`}>
                    {q ? fmtPct(q.change_pct) : '--'}
                  </span>
                </div>
                <span className={`text-[14px] font-bold num leading-tight mt-0.5 ${deltaCls}`}>
                  {q ? Number(q.price).toFixed(2) : '--'}
                </span>
              </div>
            );
          })}
        </div>
        <div className="flex flex-wrap items-center justify-between gap-1 text-[10px] text-slate-500 num px-0.5">
          <span>{liveBadgeText}</span>
          <span>行情时间：{quoteTime} (BJT)</span>
        </div>
        {liveState.status === 'error' && (
          <div className="rounded-xl border border-amber-200 bg-amber-50 px-2.5 py-1.5 flex items-center justify-between gap-2 text-[10px] text-amber-800">
            <span className="inline-flex items-center gap-1 min-w-0 truncate">
              <AlertTriangle className="h-3 w-3 shrink-0" />
              实时直连暂不可用，当前展示云端最近一次真实账本快照（绝不伪造价格）
            </span>
            <button
              type="button"
              onClick={onRefresh}
              className="shrink-0 font-semibold underline hover:text-amber-950"
            >
              重试
            </button>
          </div>
        )}
      </div>
    </header>
  );
}
