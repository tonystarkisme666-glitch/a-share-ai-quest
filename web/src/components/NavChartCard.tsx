import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { TrendingUp } from 'lucide-react';
import type { NavPoint } from '../types';
import { fmtCny, fmtPct, getDeltaTextClass, parseNum } from '../utils/format';

interface NavChartCardProps {
  navHistory: NavPoint[];
  cnColors: boolean;
}

export function NavChartCard({ navHistory, cnColors }: NavChartCardProps) {
  const latest = navHistory[navHistory.length - 1];
  const chartData = navHistory.map((row) => ({
    date: row.trade_date.slice(5),
    fullDate: row.trade_date,
    nav: parseNum(row.nav, 1),
    hs300Nav: parseNum(row.hs300_nav, 1),
    totalAssets: parseNum(row.total_assets, 10000),
    cumRet: row.cumulative_return_pct,
    excess: row.excess_return_pct,
  }));

  const allVals = chartData.flatMap((d) => [d.nav, d.hs300Nav, 1]);
  const minVal = Math.min(...allVals);
  const maxVal = Math.max(...allVals);
  const pad = Math.max(0.01, (maxVal - minVal) * 0.25);
  const domain: [number, number] = [
    Number((minVal - pad).toFixed(4)),
    Number((maxVal + pad).toFixed(4)),
  ];

  const primaryColor = cnColors ? '#e11d48' : '#059669';

  return (
    <section className="card p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <div className="flex h-7 w-7 items-center justify-center rounded-xl bg-rose-50 text-rose-600">
            <TrendingUp className="h-4 w-4" />
          </div>
          <div>
            <h2 className="text-sm font-bold text-slate-900">净值走势 vs 沪深300</h2>
            <p className="text-[11px] text-slate-500">单位净值 1.0000 起跑，直观衡量超额收益</p>
          </div>
        </div>

        {latest && (
          <div className="flex items-center gap-1.5 text-[11px] num">
            <span className="rounded-lg bg-slate-100 px-2 py-0.5 font-semibold text-slate-800">
              账户 {latest.nav}
            </span>
            <span className="rounded-lg bg-slate-100 px-2 py-0.5 font-semibold text-slate-600">
              HS300 {latest.hs300_nav}
            </span>
            <span
              className={`rounded-lg bg-slate-100 px-2 py-0.5 font-bold ${getDeltaTextClass(
                latest.excess_return_pct,
                cnColors,
              )}`}
            >
              α {fmtPct(latest.excess_return_pct)}
            </span>
          </div>
        )}
      </div>

      <div className="h-52 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={chartData} margin={{ top: 10, right: 12, left: -12, bottom: 2 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
            <XAxis
              dataKey="date"
              tick={{ fontSize: 11, fill: '#64748b' }}
              tickLine={false}
              axisLine={{ stroke: '#cbd5e1' }}
            />
            <YAxis
              domain={domain}
              tick={{ fontSize: 11, fill: '#64748b' }}
              tickLine={false}
              axisLine={false}
              tickFormatter={(v: number) => v.toFixed(3)}
            />
            <ReferenceLine y={1} stroke="#94a3b8" strokeDasharray="4 4" />
            <Tooltip
              content={({ active, payload }) => {
                if (!active || !payload || payload.length === 0) return null;
                const d = payload[0].payload as (typeof chartData)[number];
                return (
                  <div className="rounded-xl border border-slate-200 bg-white/95 p-2.5 shadow-lg text-xs num space-y-1">
                    <div className="font-bold text-slate-900">{d.fullDate}</div>
                    <div className="flex items-center justify-between gap-4">
                      <span className="text-slate-500">账户净值</span>
                      <span className="font-bold" style={{ color: primaryColor }}>
                        {d.nav.toFixed(4)} ({fmtPct(d.cumRet)})
                      </span>
                    </div>
                    <div className="flex items-center justify-between gap-4">
                      <span className="text-slate-500">总资产</span>
                      <span className="font-semibold text-slate-800">{fmtCny(d.totalAssets)}</span>
                    </div>
                    <div className="flex items-center justify-between gap-4">
                      <span className="text-slate-500">沪深300基准</span>
                      <span className="font-semibold text-slate-600">{d.hs300Nav.toFixed(4)}</span>
                    </div>
                    <div className="flex items-center justify-between gap-4 pt-1 border-t border-slate-100">
                      <span className="text-slate-500">超额收益</span>
                      <span className={`font-bold ${getDeltaTextClass(d.excess, cnColors)}`}>
                        {fmtPct(d.excess)}
                      </span>
                    </div>
                  </div>
                );
              }}
            />
            <Line
              type="monotone"
              dataKey="nav"
              name="账户净值"
              stroke={primaryColor}
              strokeWidth={2.5}
              dot={{ r: 5, fill: primaryColor, stroke: '#fff', strokeWidth: 2 }}
              activeDot={{ r: 6 }}
            />
            <Line
              type="monotone"
              dataKey="hs300Nav"
              name="沪深300"
              stroke="#64748b"
              strokeWidth={2}
              strokeDasharray="5 3"
              dot={{ r: 4, fill: '#64748b', stroke: '#fff', strokeWidth: 1.5 }}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>

      {/* Legend + Honest Day-1 Note */}
      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500">
        <div className="flex items-center gap-3">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-4 rounded-full" style={{ backgroundColor: primaryColor }} />
            AI 账户净值
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-0.5 w-4 border-t-2 border-dashed border-slate-500" />
            沪深300基准
          </span>
        </div>
        {navHistory.length <= 1 && (
          <span className="text-[10px] text-amber-700 bg-amber-50 rounded-full px-2 py-0.5">
            首日基准点已锁定（{latest?.trade_date}），后续交易日自动追加真实曲线
          </span>
        )}
      </div>
    </section>
  );
}
