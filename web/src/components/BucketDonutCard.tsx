import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts';
import { PieChart as PieIcon } from 'lucide-react';
import type { BucketKey, PortfolioData } from '../types';
import { fmtCny, parseNum } from '../utils/format';

interface BucketDonutCardProps {
  portfolio: PortfolioData;
}

const BUCKET_META: Array<{ key: BucketKey; color: string; dotBg: string; desc: string }> = [
  { key: 'aggressive', color: '#f43f5e', dotBg: 'bg-rose-500', desc: '科技高弹性主线' },
  { key: 'core', color: '#3b82f6', dotBg: 'bg-blue-500', desc: '宽基核心底仓' },
  { key: 'defensive', color: '#10b981', dotBg: 'bg-emerald-500', desc: '红利低波 + 现金垫' },
];

export function BucketDonutCard({ portfolio }: BucketDonutCardProps) {
  const chartData = BUCKET_META.map(({ key, color }) => {
    const b = portfolio.buckets[key];
    return {
      key,
      name: b?.label ?? key,
      value: parseNum(b?.market_value),
      actualPct: parseNum(b?.actual_pct),
      targetPct: parseNum(b?.target_pct),
      color,
    };
  });

  return (
    <section className="card p-4">
      <div className="flex items-center justify-between mb-3">
        <div className="flex items-center gap-2">
          <div className="flex h-7 w-7 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
            <PieIcon className="h-4 w-4" />
          </div>
          <div>
            <h2 className="text-sm font-bold text-slate-900">三仓杠铃配置</h2>
            <p className="text-[11px] text-slate-500">实际占比 vs 目标 40 / 35 / 25（偏离&gt;5pp再平衡）</p>
          </div>
        </div>
      </div>

      <div className="flex flex-col gap-3">
        {/* Donut */}
        <div className="relative h-44 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <PieChart>
              <Pie
                data={chartData}
                dataKey="value"
                nameKey="name"
                cx="50%"
                cy="50%"
                innerRadius="58%"
                outerRadius="86%"
                paddingAngle={2.5}
                stroke="none"
              >
                {chartData.map((entry) => (
                  <Cell key={entry.key} fill={entry.color} />
                ))}
              </Pie>
              <Tooltip
                formatter={(value: number, name: string) => [fmtCny(value), name]}
                contentStyle={{
                  borderRadius: '12px',
                  border: '1px solid #e2e8f0',
                  fontSize: '12px',
                  boxShadow: '0 8px 20px -4px rgba(15,23,42,0.12)',
                }}
              />
            </PieChart>
          </ResponsiveContainer>
          <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
            <span className="text-[10px] text-slate-400">总资产</span>
            <span className="text-sm font-extrabold text-slate-900 num">
              {fmtCny(portfolio.total_assets)}
            </span>
          </div>
        </div>

        {/* Comparison Bars */}
        <div className="space-y-3">
          {BUCKET_META.map(({ key, color, dotBg, desc }) => {
            const b = portfolio.buckets[key];
            if (!b) return null;
            const drift = parseNum(b.drift_pp);
            const driftLabel = `${drift >= 0 ? '+' : ''}${drift.toFixed(2)}pp`;
            const driftOk = Math.abs(drift) <= 5;
            return (
              <div key={key} className="space-y-1">
                <div className="flex items-center justify-between gap-2 text-xs">
                  <div className="flex items-center gap-1.5 min-w-0">
                    <span className={`h-2.5 w-2.5 rounded-full shrink-0 ${dotBg}`} />
                    <span className="font-semibold text-slate-800 whitespace-nowrap">{b.label}</span>
                    <span className="text-[10px] text-slate-400 truncate">{desc}</span>
                  </div>
                  <div className="flex items-center gap-1.5 num shrink-0">
                    <span className="font-bold text-slate-900">{b.actual_pct}%</span>
                    <span className="text-[10px] text-slate-400">/ {b.target_pct}%</span>
                    <span
                      className={`rounded px-1.5 py-0.5 text-[10px] font-semibold whitespace-nowrap ${
                        driftOk ? 'bg-slate-100 text-slate-600' : 'bg-amber-50 text-amber-700'
                      }`}
                    >
                      {driftLabel}
                    </span>
                  </div>
                </div>
                {/* Bar with target tick */}
                <div className="relative h-2 rounded-full bg-slate-100 overflow-hidden">
                  <div
                    className="h-full rounded-full transition-all duration-500"
                    style={{ width: `${Math.min(100, parseNum(b.actual_pct))}%`, backgroundColor: color }}
                  />
                  <div
                    className="absolute top-0 bottom-0 w-0.5 bg-slate-900/50"
                    style={{ left: `${parseNum(b.target_pct)}%` }}
                    title={`目标占比 ${b.target_pct}%`}
                  />
                </div>
                <div className="flex items-center justify-between gap-2 text-[10px] text-slate-400 num">
                  <span className="truncate">
                    市值 {fmtCny(b.market_value)}
                    {key === 'defensive' && b.cash_value
                      ? `（ETF ${fmtCny(b.etf_value)} + 现金垫 ${fmtCny(b.cash_value)}）`
                      : ''}
                  </span>
                  <span className="whitespace-nowrap shrink-0">{driftOk ? '区间正常' : '触发再平衡监测'}</span>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
}
