import {
  Anchor,
  CalendarCheck,
  CheckCircle2,
  Coins,
  Lock,
  Rocket,
  ShieldAlert,
  ShieldCheck,
  Target,
  Trophy,
} from 'lucide-react';
import type { AchievementsData } from '../types';
import { fmtBeijingMinute, fmtCny } from '../utils/format';

interface AchievementsCardProps {
  achievements: AchievementsData;
  isPhone?: boolean;
}

function renderBadgeIcon(icon: string, unlocked: boolean) {
  const cls = `h-4 w-4 ${unlocked ? 'text-amber-600' : 'text-slate-400'}`;
  switch (icon) {
    case 'rocket':
      return <Rocket className={cls} />;
    case 'shield-alert':
      return <ShieldAlert className={cls} />;
    case 'target':
      return <Target className={cls} />;
    case 'shield-check':
      return <ShieldCheck className={cls} />;
    case 'calendar-check':
      return <CalendarCheck className={cls} />;
    case 'anchor':
      return <Anchor className={cls} />;
    case 'coins':
      return <Coins className={cls} />;
    case 'trophy':
      return <Trophy className={cls} />;
    default:
      return <Trophy className={cls} />;
  }
}

export function AchievementsCard({ achievements, isPhone = false }: AchievementsCardProps) {
  return (
    <section className="card p-4 space-y-4">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <div className="flex h-7 w-7 items-center justify-center rounded-xl bg-amber-50 text-amber-600">
            <Trophy className="h-4 w-4" />
          </div>
          <div>
            <h2 className="text-sm font-bold text-slate-900">升级打怪 · 段位与成就徽章</h2>
            <p className="text-[11px] text-slate-500">
              全部由真实净值与成交记录自动解锁 · 已点亮 {achievements.unlocked_count}/{achievements.total_badges}
            </p>
          </div>
        </div>
      </div>

      {/* Level Roadmap */}
      <div className="overflow-x-auto scrollbar-thin pb-1">
        <div className="flex items-stretch gap-2 min-w-[460px]">
          {achievements.levels_roadmap.map((lv) => {
            const reached = achievements.level >= lv.level;
            const current = achievements.level === lv.level;
            return (
              <div
                key={lv.level}
                className={`flex-1 rounded-xl border p-2.5 transition ${
                  current
                    ? 'border-amber-400 bg-gradient-to-b from-amber-50 to-white shadow-sm'
                    : reached
                    ? 'border-emerald-200 bg-emerald-50/50'
                    : 'border-slate-100 bg-slate-50/70'
                }`}
              >
                <div className="flex items-center justify-between">
                  <span
                    className={`text-[10px] font-extrabold rounded px-1.5 py-0.5 ${
                      current
                        ? 'bg-amber-400 text-slate-950'
                        : reached
                        ? 'bg-emerald-500 text-white'
                        : 'bg-slate-200 text-slate-600'
                    }`}
                  >
                    Lv.{lv.level}
                  </span>
                  {reached ? (
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500" />
                  ) : (
                    <Lock className="h-3 w-3 text-slate-400" />
                  )}
                </div>
                <p className="mt-1.5 text-xs font-bold text-slate-900">{lv.title}</p>
                <p className="text-[10px] text-slate-500 num">
                  {fmtCny(lv.target_nav)}
                </p>
              </div>
            );
          })}
          <div className="flex-1 rounded-xl border border-dashed border-indigo-200 bg-indigo-50/40 p-2.5">
            <span className="text-[10px] font-extrabold rounded px-1.5 py-0.5 bg-indigo-100 text-indigo-700">
              Lv.6+
            </span>
            <p className="mt-1.5 text-xs font-bold text-indigo-950">无尽进阶</p>
            <p className="text-[10px] text-indigo-600 num">每+5%升一阶</p>
          </div>
        </div>
      </div>

      {/* 8 Boss / Achievement Badges */}
      <div className={`grid gap-2.5 ${isPhone ? 'grid-cols-2' : 'grid-cols-2 lg:grid-cols-4'}`}>
        {achievements.badges.map((badge) => (
          <div
            key={badge.id}
            className={`rounded-2xl border p-3 flex flex-col justify-between transition min-w-0 ${
              badge.unlocked
                ? 'border-amber-200 bg-gradient-to-br from-amber-50/90 to-white shadow-sm'
                : 'border-slate-100 bg-slate-50/60 opacity-85'
            }`}
          >
            <div>
              <div className="flex items-center justify-between gap-1.5">
                <div
                  className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-xl ${
                    badge.unlocked ? 'bg-amber-100' : 'bg-slate-200/70'
                  }`}
                >
                  {renderBadgeIcon(badge.icon, badge.unlocked)}
                </div>
                <span
                  className={`rounded-full px-1.5 py-0.5 text-[10px] font-bold num whitespace-nowrap truncate max-w-[115px] ${
                    badge.unlocked
                      ? 'bg-amber-400/20 text-amber-800'
                      : 'bg-slate-200/70 text-slate-500'
                  }`}
                  title={badge.unlocked ? '已解锁' : badge.progress}
                >
                  {badge.unlocked ? '已解锁' : badge.progress}
                </span>
              </div>
              <h3 className="mt-2 text-xs font-bold text-slate-900">{badge.name}</h3>
              <p className="mt-1 text-[10px] leading-relaxed text-slate-500">{badge.desc}</p>
            </div>
            {badge.unlocked && badge.unlocked_at && (
              <p className="mt-2 pt-1.5 border-t border-amber-200/50 text-[10px] text-amber-700 num">
                {fmtBeijingMinute(badge.unlocked_at)}
              </p>
            )}
          </div>
        ))}
      </div>
    </section>
  );
}
