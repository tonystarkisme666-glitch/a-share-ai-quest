import { useState } from 'react';
import { AlertTriangle, FileText, Home, Layers, RefreshCw, Trophy } from 'lucide-react';
import { AchievementsCard } from './components/AchievementsCard';
import { BriefsAndTradesCard } from './components/BriefsAndTradesCard';
import { BucketDonutCard } from './components/BucketDonutCard';
import { HoldingsCard } from './components/HoldingsCard';
import { NavChartCard } from './components/NavChartCard';
import { QuestHeroPanel } from './components/QuestHeroPanel';
import { TopStatusBar } from './components/TopStatusBar';
import { useLedgerData } from './hooks/useLedgerData';

type MobileTab = 'overview' | 'holdings' | 'quest' | 'briefs';

export function App() {
  const { data, loading, refreshing, error, liveState, reload } = useLedgerData();
  const [viewMode, setViewMode] = useState<'phone' | 'desktop'>('phone');
  const [cnColors, setCnColors] = useState(true);
  const [mobileTab, setMobileTab] = useState<MobileTab>('overview');

  if (loading) {
    return (
      <div className="min-h-screen flex flex-col items-center justify-center bg-[#f3f5f9] text-slate-600 gap-3 px-4">
        <div className="h-9 w-9 animate-spin rounded-full border-4 border-indigo-200 border-t-indigo-600" />
        <p className="text-sm font-medium">正在读取真实 A 股模拟盘账本...</p>
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#f3f5f9] px-4">
        <div className="max-w-md w-full card p-6 text-center space-y-3">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-rose-50 text-rose-600">
            <AlertTriangle className="h-6 w-6" />
          </div>
          <h1 className="text-base font-bold text-slate-900">真实账本数据加载失败</h1>
          <p className="text-xs text-slate-500 leading-relaxed">
            {error ?? '未获取到数据。严禁使用任何假数据填充界面，请检查 data/*.json 文件后重试。'}
          </p>
          <button
            type="button"
            onClick={() => void reload()}
            className="inline-flex items-center gap-1.5 rounded-full bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800 transition"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            重新加载
          </button>
        </div>
      </div>
    );
  }

  const isPhone = viewMode === 'phone';
  const navItems: Array<{ key: MobileTab; label: string; icon: typeof Home }> = [
    { key: 'overview', label: '总览', icon: Home },
    { key: 'holdings', label: '持仓', icon: Layers },
    { key: 'quest', label: '闯关', icon: Trophy },
    { key: 'briefs', label: '战报', icon: FileText },
  ];

  return (
    <div className={`min-h-screen bg-[#e9edf5] ${isPhone ? 'sm:py-5' : ''}`}>
      <div
        className={`mx-auto min-h-screen bg-[#f3f5f9] transition-all duration-300 ${
          isPhone
            ? 'max-w-[440px] sm:rounded-[28px] sm:min-h-[calc(100vh-40px)] sm:shadow-phone sm:overflow-hidden flex flex-col'
            : 'max-w-7xl shadow-sm flex flex-col'
        }`}
      >
        <TopStatusBar
          snapshot={data.snapshot}
          lastUpdated={data.portfolio.last_updated}
          liveState={liveState}
          viewMode={viewMode}
          onToggleView={() => setViewMode((v) => (v === 'phone' ? 'desktop' : 'phone'))}
          cnColors={cnColors}
          onToggleColors={() => setCnColors((c) => !c)}
          refreshing={refreshing}
          onRefresh={() => void reload()}
        />

        <main className={`flex-1 p-3 sm:p-4 space-y-3.5 ${isPhone ? 'pb-20' : 'pb-8'}`}>
          {isPhone ? (
            <>
              {mobileTab === 'overview' && (
                <>
                  <QuestHeroPanel
                    portfolio={data.portfolio}
                    achievements={data.achievements}
                    cnColors={cnColors}
                  />
                  <BucketDonutCard portfolio={data.portfolio} />
                  <NavChartCard navHistory={data.navHistory} cnColors={cnColors} />
                  <HoldingsCard portfolio={data.portfolio} cnColors={cnColors} />
                  <BriefsAndTradesCard
                    briefs={data.briefs.slice(0, 2)}
                    trades={data.trades}
                    cnColors={cnColors}
                  />
                </>
              )}
              {mobileTab === 'holdings' && (
                <>
                  <BucketDonutCard portfolio={data.portfolio} />
                  <HoldingsCard portfolio={data.portfolio} cnColors={cnColors} />
                </>
              )}
              {mobileTab === 'quest' && (
                <>
                  <QuestHeroPanel
                    portfolio={data.portfolio}
                    achievements={data.achievements}
                    cnColors={cnColors}
                  />
                  <AchievementsCard achievements={data.achievements} isPhone />
                </>
              )}
              {mobileTab === 'briefs' && (
                <BriefsAndTradesCard
                  briefs={data.briefs}
                  trades={data.trades}
                  cnColors={cnColors}
                  defaultTab="briefs"
                />
              )}
            </>
          ) : (
            <>
              {/* Desktop Widescreen Executive Layout */}
              <QuestHeroPanel
                portfolio={data.portfolio}
                achievements={data.achievements}
                cnColors={cnColors}
              />
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
                <div className="lg:col-span-5">
                  <BucketDonutCard portfolio={data.portfolio} />
                </div>
                <div className="lg:col-span-7">
                  <NavChartCard navHistory={data.navHistory} cnColors={cnColors} />
                </div>
              </div>
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
                <div className="lg:col-span-7 space-y-4">
                  <HoldingsCard portfolio={data.portfolio} cnColors={cnColors} />
                  <AchievementsCard achievements={data.achievements} isPhone={false} />
                </div>
                <div className="lg:col-span-5">
                  <BriefsAndTradesCard
                    briefs={data.briefs}
                    trades={data.trades}
                    cnColors={cnColors}
                  />
                </div>
              </div>
            </>
          )}

          <footer className="pt-2 pb-1 text-center text-[10px] text-slate-400">
            模拟盘仅供量化学习与策略追踪，不构成投资建议 · 行情与税费 100% 源自公开真实数据
          </footer>
        </main>

        {/* Sticky Mini-Program Bottom Tab Bar (phone mode only) */}
        {isPhone && (
          <nav className="sticky bottom-0 z-30 border-t border-slate-200/80 bg-white/95 backdrop-blur px-2 pt-1.5 pb-[max(0.5rem,env(safe-area-inset-bottom))]">
            <div className="grid grid-cols-4 gap-1">
              {navItems.map(({ key, label, icon: Icon }) => {
                const active = mobileTab === key;
                return (
                  <button
                    key={key}
                    type="button"
                    onClick={() => {
                      setMobileTab(key);
                      window.scrollTo({ top: 0, behavior: 'smooth' });
                    }}
                    className={`flex flex-col items-center justify-center gap-0.5 rounded-xl py-1.5 text-[10px] font-semibold transition ${
                      active ? 'text-indigo-600 bg-indigo-50/70' : 'text-slate-500 hover:text-slate-800'
                    }`}
                  >
                    <Icon className={`h-4 w-4 ${active ? 'stroke-[2.5]' : ''}`} />
                    <span>{label}</span>
                  </button>
                );
              })}
            </div>
          </nav>
        )}
      </div>
    </div>
  );
}

export default App;
