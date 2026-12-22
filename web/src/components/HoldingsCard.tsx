import { useState } from 'react';
import { Layers, Lock, Unlock, Wallet } from 'lucide-react';
import type { BucketKey, PortfolioData, PositionItem } from '../types';
import { fmtCny, fmtPct, getDeltaBadgeClass, getDeltaTextClass } from '../utils/format';

interface HoldingsCardProps {
  portfolio: PortfolioData;
  cnColors: boolean;
}

const GROUPS: Array<{ key: BucketKey; title: string; badge: string; accent: string }> = [
  { key: 'aggressive', title: '激进进攻仓', badge: '目标40%', accent: 'bg-rose-50 text-rose-600' },
  { key: 'core', title: '稳健中军仓', badge: '目标35%', accent: 'bg-blue-50 text-blue-600' },
  { key: 'defensive', title: '安全压舱仓', badge: '目标25%', accent: 'bg-emerald-50 text-emerald-600' },
];

export function HoldingsCard({ portfolio, cnColors }: HoldingsCardProps) {
  const [filter, setFilter] = useState<'all' | BucketKey>('all');
  const allPositions = Object.values(portfolio.positions);
  const visibleGroups = filter === 'all' ? GROUPS : GROUPS.filter((g) => g.key === filter);

  return (
    <section className="card p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <div className="flex h-7 w-7 items-center justify-center rounded-xl bg-slate-900 text-white">
            <Layers className="h-4 w-4" />
          </div>
          <div>
            <h2 className="text-sm font-bold text-slate-900">实时持仓明细</h2>
            <p className="text-[11px] text-slate-500">
              {allPositions.length} 只 ETF · 净浮盈亏已扣除预估卖出税费
            </p>
          </div>
        </div>

        {/* Filter pills */}
        <div className="flex items-center gap-1 rounded-full bg-slate-100 p-0.5 text-[11px]">
          {([
            ['all', '全部'],
            ['aggressive', '进攻'],
            ['core', '中军'],
            ['defensive', '安全'],
          ] as const).map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => setFilter(key)}
              className={`rounded-full px-2.5 py-1 font-medium transition ${
                filter === key
                  ? 'bg-white text-slate-900 shadow-sm'
                  : 'text-slate-500 hover:text-slate-700'
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {/* Grouped Lists */}
      <div className="space-y-4">
        {visibleGroups.map((group) => {
          const items = allPositions.filter((p) => p.bucket === group.key);
          const bSummary = portfolio.buckets[group.key];
          return (
            <div key={group.key} className="space-y-2">
              <div className="flex items-center justify-between px-1">
                <div className="flex items-center gap-2">
                  <span className={`rounded-md px-2 py-0.5 text-[11px] font-bold ${group.accent}`}>
                    {group.title}
                  </span>
                  <span className="text-[11px] text-slate-400 num">
                    {group.badge} · 实际 {bSummary?.actual_pct ?? '0.00'}%
                  </span>
                </div>
                <span className="text-[11px] font-semibold text-slate-600 num">
                  {fmtCny(bSummary?.market_value ?? '0')}
                </span>
              </div>

              {items.length === 0 ? (
                <div className="rounded-xl border border-dashed border-slate-200 px-3 py-4 text-center text-xs text-slate-400">
                  该仓位暂无 ETF 持仓
                </div>
              ) : (
                <div className="space-y-2">
                  {items.map((pos: PositionItem) => (
                    <div
                      key={pos.symbol}
                      className="rounded-2xl border border-slate-100 bg-slate-50/70 p-3 hover:bg-slate-50 transition"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="flex items-center gap-1.5 flex-wrap">
                            <span className="text-[13px] font-bold text-slate-900">
                              {pos.name}
                            </span>
                            <span className="text-[10px] font-mono text-slate-400">
                              {pos.symbol.toUpperCase()}
                            </span>
                            {pos.locked_lots > 0 ? (
                              <span className="inline-flex items-center gap-0.5 rounded-full bg-amber-50 border border-amber-200/70 px-1.5 py-0.5 text-[10px] font-semibold text-amber-700">
                                <Lock className="h-2.5 w-2.5" />
                                T+1锁 {pos.locked_lots}手
                              </span>
                            ) : (
                              <span className="inline-flex items-center gap-0.5 rounded-full bg-emerald-50 border border-emerald-200/70 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-700">
                                <Unlock className="h-2.5 w-2.5" />
                                可卖 {pos.available_lots}手
                              </span>
                            )}
                          </div>
                          <p className="mt-1 text-[11px] text-slate-500 num">
                            {pos.total_lots}手（{pos.total_shares}股）· 市值 {fmtCny(pos.market_value)}
                          </p>
                        </div>

                        <div className="text-right shrink-0">
                          <div className="text-[13px] font-extrabold text-slate-900 num">
                            ¥{Number(pos.last_price).toFixed(3)}
                          </div>
                          <span
                            className={`inline-block mt-0.5 rounded px-1.5 py-0.5 text-[10px] font-semibold num ${getDeltaBadgeClass(
                              pos.day_change_pct,
                              cnColors,
                            )}`}
                          >
                            {fmtPct(pos.day_change_pct)}
                          </span>
                        </div>
                      </div>

                      <div className="mt-2.5 pt-2 border-t border-slate-200/60 flex flex-wrap items-center justify-between gap-2 text-[11px] num">
                        <div className="flex items-center gap-3 text-slate-500">
                          <span>成本 ¥{Number(pos.avg_cost).toFixed(4)}</span>
                          <span>预估卖费 {fmtCny(pos.estimated_sell_fee)}</span>
                        </div>
                        <div className="flex items-center gap-1.5 font-bold">
                          <span className="text-[10px] font-normal text-slate-400">净盈亏</span>
                          <span className={getDeltaTextClass(pos.net_pnl, cnColors)}>
                            {fmtCny(pos.net_pnl, true)} ({fmtPct(pos.net_pnl_pct)})
                          </span>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {/* Cash Cushion row inside defensive group */}
              {group.key === 'defensive' && (
                <div className="rounded-2xl border border-emerald-100 bg-emerald-50/60 p-3 flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2.5">
                    <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-emerald-100 text-emerald-700">
                      <Wallet className="h-4 w-4" />
                    </div>
                    <div>
                      <p className="text-xs font-bold text-emerald-950">机动现金垫（GC001 自动生息）</p>
                      <p className="text-[10px] text-emerald-700/90">
                        收盘可用现金 ≥ ¥1,000 自动计提隔夜逆回购利息（周四 3 天）
                      </p>
                    </div>
                  </div>
                  <span className="text-sm font-extrabold text-emerald-800 num shrink-0">
                    {fmtCny(portfolio.cash)}
                  </span>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </section>
  );
}
