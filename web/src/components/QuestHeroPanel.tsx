import { Award, Flame, Heart, Shield, Sparkles, Wallet } from 'lucide-react';
import type { AchievementsData, PortfolioData } from '../types';
import { fmtCny, fmtPct, getDeltaTextClass, parseNum } from '../utils/format';

interface QuestHeroPanelProps {
  portfolio: PortfolioData;
  achievements: AchievementsData;
  cnColors: boolean;
}

export function QuestHeroPanel({ portfolio, achievements, cnColors }: QuestHeroPanelProps) {
  const hpPct = Math.max(0, Math.min(100, parseNum(achievements.hp_pct)));
  const shieldPct = Math.max(0, Math.min(100, parseNum(achievements.shield_pct)));
  const expPct = Math.max(0, Math.min(100, parseNum(achievements.level_progress_pct)));
  const cashReady = parseNum(portfolio.cash) >= 1000;

  return (
    <section className="relative overflow-hidden rounded-3xl bg-gradient-to-br from-slate-900 via-[#15203b] to-indigo-950 p-4 sm:p-5 text-white shadow-lg">
      {/* Subtle RPG aura glow */}
      <div className="pointer-events-none absolute -top-12 -right-12 h-40 w-40 rounded-full bg-amber-400/15 blur-3xl" />
      <div className="pointer-events-none absolute -bottom-12 -left-10 h-36 w-36 rounded-full bg-indigo-400/20 blur-3xl" />

      <div className="relative space-y-4">
        {/* Level & Badges Strip */}
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-gradient-to-r from-amber-400 to-amber-500 px-3 py-1 text-xs font-extrabold text-slate-950 shadow-sm">
              <Sparkles className="h-3.5 w-3.5" />
              Lv.{achievements.level} {achievements.title}
            </span>
            <span className="inline-flex items-center gap-1 rounded-full bg-white/10 px-2.5 py-1 text-[11px] font-medium text-amber-200 border border-white/10">
              <Award className="h-3.5 w-3.5" />
              徽章 {achievements.unlocked_count}/{achievements.total_badges}
            </span>
          </div>
          <span className="inline-flex items-center gap-1 rounded-full bg-white/10 px-2.5 py-1 text-[11px] font-medium text-slate-200">
            <Flame className="h-3.5 w-3.5 text-orange-400" />
            运行第 {portfolio.trading_days_count} 交易日
          </span>
        </div>

        {/* Total Assets Display */}
        <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-2">
          <div>
            <p className="text-xs text-slate-300/90 flex items-center gap-1.5">
              <span>总资产（人民币 · 含现金垫）</span>
            </p>
            <div className="mt-1 flex items-baseline gap-2.5">
              <span className="text-3xl sm:text-4xl font-extrabold tracking-tight num">
                {fmtCny(portfolio.total_assets)}
              </span>
              <span className="text-xs font-medium text-slate-300 num">
                净值 {portfolio.nav}
              </span>
            </div>
            <p className="mt-1 text-[11px] text-slate-400 num">
              扣除预估卖出税费（{fmtCny(portfolio.total_estimated_sell_fees)}）后可落袋净资产{' '}
              <span className="text-slate-200 font-semibold">
                {fmtCny(portfolio.net_assets_after_exit_fee)}
              </span>
            </p>
          </div>

          <div className="text-left sm:text-right">
            <span className="text-[11px] text-slate-400">初始本金</span>
            <p className="text-sm font-semibold text-slate-200 num">
              {fmtCny(portfolio.initial_capital)}
            </p>
          </div>
        </div>

        {/* 3 Compact Stat Tiles */}
        <div className="grid grid-cols-3 gap-2">
          <div className="rounded-2xl bg-white/[0.07] border border-white/10 px-3 py-2.5">
            <p className="text-[10px] text-slate-300">今日真实盈亏</p>
            <p className={`mt-1 text-sm font-bold num ${getDeltaTextClass(portfolio.today_pnl, cnColors, true)}`}>
              {fmtCny(portfolio.today_pnl, true)}
            </p>
            <p className={`text-[10px] font-medium num ${getDeltaTextClass(portfolio.today_return_pct, cnColors, true)}`}>
              {fmtPct(portfolio.today_return_pct)}
            </p>
          </div>

          <div className="rounded-2xl bg-white/[0.07] border border-white/10 px-3 py-2.5">
            <p className="text-[10px] text-slate-300">累计净盈亏</p>
            <p className={`mt-1 text-sm font-bold num ${getDeltaTextClass(portfolio.cumulative_net_pnl, cnColors, true)}`}>
              {fmtCny(portfolio.cumulative_net_pnl, true)}
            </p>
            <p className={`text-[10px] font-medium num ${getDeltaTextClass(portfolio.cumulative_net_return_pct, cnColors, true)}`}>
              {fmtPct(portfolio.cumulative_net_return_pct)} · 费{fmtCny(portfolio.cumulative_fees)}
            </p>
          </div>

          <div className="rounded-2xl bg-white/[0.07] border border-white/10 px-3 py-2.5">
            <p className="text-[10px] text-slate-300 flex items-center gap-1">
              <Wallet className="h-3 w-3 text-emerald-400" />
              现金垫
            </p>
            <p className="mt-1 text-sm font-bold num text-white">
              {fmtCny(portfolio.cash)}
            </p>
            <p className="text-[10px] font-medium text-emerald-300">
              {cashReady ? '逆回购已就绪' : '低于¥1,000'}
            </p>
          </div>
        </div>

        {/* HP / Shield / Level EXP Bars */}
        <div className="rounded-2xl bg-black/25 border border-white/10 p-3 space-y-2.5">
          {/* HP & Shield side by side */}
          <div className="grid grid-cols-2 gap-3">
            <div>
              <div className="flex items-center justify-between text-[10px] mb-1">
                <span className="inline-flex items-center gap-1 text-rose-300 font-semibold">
                  <Heart className="h-3 w-3 fill-rose-400 text-rose-400" />
                  本金血量 HP
                </span>
                <span className="num text-slate-200 font-semibold">{hpPct.toFixed(1)}%</span>
              </div>
              <div className="h-2 rounded-full bg-white/10 overflow-hidden">
                <div
                  className="h-full rounded-full bg-gradient-to-r from-rose-500 to-orange-400 transition-all duration-500"
                  style={{ width: `${hpPct}%` }}
                />
              </div>
            </div>

            <div>
              <div className="flex items-center justify-between text-[10px] mb-1">
                <span className="inline-flex items-center gap-1 text-sky-300 font-semibold">
                  <Shield className="h-3 w-3 fill-sky-400/30 text-sky-400" />
                  盈利护盾
                </span>
                <span className="num text-slate-200 font-semibold">{fmtCny(achievements.shield_rmb)}</span>
              </div>
              <div className="h-2 rounded-full bg-white/10 overflow-hidden">
                <div
                  className="h-full rounded-full bg-gradient-to-r from-sky-400 to-emerald-400 transition-all duration-500"
                  style={{ width: `${shieldPct}%` }}
                />
              </div>
            </div>
          </div>

          {/* Level Progress Bar */}
          <div>
            <div className="flex items-center justify-between text-[11px] mb-1">
              <span className="text-amber-200 font-semibold">
                下一关：Lv.{achievements.next_level} {achievements.next_title}（目标 {fmtCny(achievements.next_level_target_nav)}）
              </span>
              <span className="num font-bold text-amber-300">
                还差 {fmtCny(achievements.gap_rmb_to_next)}
              </span>
            </div>
            <div className="h-2.5 rounded-full bg-white/10 overflow-hidden">
              <div
                className="h-full rounded-full bg-gradient-to-r from-amber-300 via-amber-400 to-yellow-500 transition-all duration-500"
                style={{ width: `${Math.max(expPct, 1.5)}%` }}
              />
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
