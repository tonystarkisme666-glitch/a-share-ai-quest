import { useState } from 'react';
import { BellRing, FileText, Receipt } from 'lucide-react';
import type { DailyBrief, TradeRecord } from '../types';
import {
  fmtBeijingMinute,
  fmtCny,
  fmtPct,
  fmtSourceLabel,
  getDeltaTextClass,
  getRuleLabel,
  getSessionLabel,
} from '../utils/format';

interface BriefsAndTradesCardProps {
  briefs: DailyBrief[];
  trades: TradeRecord[];
  cnColors: boolean;
  defaultTab?: 'briefs' | 'trades';
}

const STATUS_STYLE: Record<string, string> = {
  TRADED: 'bg-indigo-50 text-indigo-700 border-indigo-200',
  HOLD: 'bg-slate-100 text-slate-600 border-slate-200',
  REPO: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  ERROR: 'bg-rose-50 text-rose-700 border-rose-200',
};

export function BriefsAndTradesCard({
  briefs,
  trades,
  cnColors,
  defaultTab = 'briefs',
}: BriefsAndTradesCardProps) {
  const [tab, setTab] = useState<'briefs' | 'trades'>(defaultTab);
  const reversedTrades = [...trades].reverse();

  return (
    <section className="card p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <div className="flex h-7 w-7 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
            {tab === 'briefs' ? <BellRing className="h-4 w-4" /> : <Receipt className="h-4 w-4" />}
          </div>
          <div>
            <h2 className="text-sm font-bold text-slate-900">AI 每日战报与审计流水</h2>
            <p className="text-[11px] text-slate-500">
              每笔买卖附真实行情时间、规则依据与实扣税费明细
            </p>
          </div>
        </div>

        <div className="flex items-center gap-1 rounded-full bg-slate-100 p-0.5 text-[11px]">
          <button
            type="button"
            onClick={() => setTab('briefs')}
            className={`inline-flex items-center gap-1 rounded-full px-3 py-1 font-medium transition ${
              tab === 'briefs'
                ? 'bg-white text-slate-900 shadow-sm'
                : 'text-slate-500 hover:text-slate-700'
            }`}
          >
            <FileText className="h-3 w-3" />
            战报 ({briefs.length})
          </button>
          <button
            type="button"
            onClick={() => setTab('trades')}
            className={`inline-flex items-center gap-1 rounded-full px-3 py-1 font-medium transition ${
              tab === 'trades'
                ? 'bg-white text-slate-900 shadow-sm'
                : 'text-slate-500 hover:text-slate-700'
            }`}
          >
            <Receipt className="h-3 w-3" />
            流水 ({trades.length})
          </button>
        </div>
      </div>

      {tab === 'briefs' ? (
        <div className="space-y-3">
          {briefs.map((b) => (
            <article
              key={b.id}
              className="rounded-2xl border border-slate-100 bg-slate-50/75 p-3.5 space-y-2.5"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-1.5 flex-wrap">
                  <span
                    className={`rounded-full border px-2 py-0.5 text-[10px] font-bold ${
                      STATUS_STYLE[b.status] ?? STATUS_STYLE.HOLD
                    }`}
                  >
                    {getSessionLabel(b.session)}
                  </span>
                  <h3 className="text-[13px] font-bold text-slate-900">{b.title}</h3>
                </div>
                <span className="text-[10px] text-slate-400 num">
                  {fmtBeijingMinute(b.created_at)}
                </span>
              </div>

              <p className="text-xs leading-relaxed text-slate-700">{b.summary}</p>

              {/* Indices strip inside brief */}
              {Object.keys(b.indices || {}).length > 0 && (
                <div className="flex flex-wrap items-center gap-1.5">
                  {Object.entries(b.indices).map(([sym, idx]) => (
                    <span
                      key={sym}
                      className="rounded-lg bg-white border border-slate-200/70 px-2 py-0.5 text-[10px] num"
                    >
                      <span className="text-slate-500 mr-1">{idx.name}</span>
                      <span className={`font-bold ${getDeltaTextClass(idx.change_pct, cnColors)}`}>
                        {idx.price} ({fmtPct(idx.change_pct)})
                      </span>
                    </span>
                  ))}
                </div>
              )}

              <div className="pt-2 border-t border-slate-200/60 flex flex-wrap items-center justify-between gap-2 text-[10px] text-slate-500 num">
                <div className="flex items-center gap-3">
                  <span>成交 {b.trades_count} 笔</span>
                  <span>实扣税费 {fmtCny(b.total_fees)}</span>
                  {Number(b.repo_interest) > 0 && (
                    <span className="text-emerald-700 font-semibold">
                      逆回购生息 +{fmtCny(b.repo_interest)}
                    </span>
                  )}
                </div>
                <span>数据源：{fmtSourceLabel(b.data_source)}</span>
              </div>
            </article>
          ))}
        </div>
      ) : (
        <div className="space-y-2.5 max-h-[540px] overflow-y-auto scrollbar-thin pr-0.5">
          {reversedTrades.map((t) => {
            const sideStyle =
              t.side === 'BUY'
                ? 'bg-rose-50 text-rose-700 border-rose-200'
                : t.side === 'SELL'
                ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                : 'bg-indigo-50 text-indigo-700 border-indigo-200';
            const sideLabel =
              t.side === 'BUY' ? '买入' : t.side === 'SELL' ? '卖出' : '逆回购';
            return (
              <div
                key={t.id}
                className="rounded-2xl border border-slate-100 bg-slate-50/70 p-3 space-y-1.5"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-1.5 flex-wrap">
                    <span className={`rounded-md border px-1.5 py-0.5 text-[10px] font-bold ${sideStyle}`}>
                      {sideLabel}
                    </span>
                    <span className="text-xs font-bold text-slate-900">{t.name}</span>
                    <span className="text-[10px] font-mono text-slate-400">
                      {t.symbol.toUpperCase()}
                    </span>
                    <span className="rounded bg-slate-200/70 px-1.5 py-0.5 text-[10px] text-slate-600">
                      {getRuleLabel(t.rule_code)}
                    </span>
                  </div>
                  <span className="text-[10px] font-mono text-slate-400 shrink-0">{t.id}</span>
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] num">
                  <span className="text-slate-700">
                    成交价 <span className="font-bold">¥{Number(t.price).toFixed(3)}</span> ·{' '}
                    {t.lots}手（{t.shares}股）· 成交额 {fmtCny(t.gross_amount)}
                  </span>
                  <span className="text-slate-500">
                    费 {fmtCny(t.total_fee)}（佣{fmtCny(t.commission)}
                    {Number(t.stamp_duty) > 0 ? `/印${fmtCny(t.stamp_duty)}` : ''}
                    {Number(t.transfer_fee) > 0 ? `/过${fmtCny(t.transfer_fee)}` : ''}）
                  </span>
                </div>

                <p className="text-[11px] leading-relaxed text-slate-500">{t.reason}</p>

                <div className="flex items-center justify-between text-[10px] text-slate-400 num pt-1 border-t border-slate-200/50">
                  <span>行情时间：{t.quote_time}</span>
                  <span>
                    现金变动{' '}
                    <span className="font-semibold text-slate-700">
                      {fmtCny(t.net_cash_delta, true)}
                    </span>
                    {t.realized_pnl !== null && (
                      <span className={`ml-2 font-bold ${getDeltaTextClass(t.realized_pnl, cnColors)}`}>
                        实现盈亏 {fmtCny(t.realized_pnl, true)}
                      </span>
                    )}
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
