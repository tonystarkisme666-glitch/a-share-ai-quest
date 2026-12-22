export function parseNum(val: string | number | null | undefined, fallback = 0): number {
  if (typeof val === 'number') return Number.isFinite(val) ? val : fallback;
  if (val === null || val === undefined || val === '') return fallback;
  const n = Number(val);
  return Number.isFinite(n) ? n : fallback;
}

export function fmtCny(val: string | number, showSign = false): string {
  const n = parseNum(val);
  const abs = Math.abs(n).toLocaleString('zh-CN', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  if (n < 0) return `-¥${abs}`;
  if (showSign && n > 0) return `+¥${abs}`;
  return `¥${abs}`;
}

export function fmtPct(val: string | number, showSign = true, digits = 2): string {
  const n = parseNum(val);
  const abs = Math.abs(n).toFixed(digits);
  if (n < 0) return `-${abs}%`;
  if (showSign && n > 0) return `+${abs}%`;
  return `${abs}%`;
}

export function fmtBeijingMinute(iso: string | null | undefined): string {
  if (!iso) return '--';
  const normalized = iso.replace('T', ' ');
  return normalized.slice(0, 16);
}

export function fmtSourceLabel(source: string | null | undefined): string {
  switch ((source || '').toLowerCase()) {
    case 'tencent':
      return '腾讯财经';
    case 'eastmoney':
      return '东方财富';
    case 'sina':
      return '新浪财经';
    case 'error':
      return '接口异常';
    default:
      return source || '未知来源';
  }
}

export function getDeltaTextClass(val: string | number, cnColors: boolean, onDark = false): string {
  const n = parseNum(val);
  if (n === 0) return onDark ? 'text-slate-200' : 'text-slate-600';
  const isUp = n > 0;
  const isRed = cnColors ? isUp : !isUp;
  if (onDark) {
    return isRed ? 'text-rose-400' : 'text-emerald-400';
  }
  return isRed ? 'text-rose-600' : 'text-emerald-600';
}

export function getDeltaBadgeClass(val: string | number, cnColors: boolean): string {
  const n = parseNum(val);
  if (n === 0) return 'bg-slate-100 text-slate-600';
  const isUp = n > 0;
  const isRed = cnColors ? isUp : !isUp;
  return isRed ? 'bg-rose-50 text-rose-600' : 'bg-emerald-50 text-emerald-600';
}

export function getSessionLabel(session: string): string {
  switch (session) {
    case 'init':
      return '首日建仓';
    case 'midday':
      return '11:35 午盘';
    case 'close':
      return '15:35 收盘';
    case 'patrol':
      return '盘中巡检';
    default:
      return session;
  }
}

export function getRuleLabel(ruleCode: string): string {
  switch (ruleCode) {
    case 'RULE_INIT_ALLOCATION':
      return '初始三仓建仓';
    case 'RULE_STOP_LOSS':
      return '硬止损保护';
    case 'RULE_TAKE_PROFIT':
      return '分批止盈锁利';
    case 'RULE_REBALANCE':
      return '偏离再平衡';
    case 'RULE_REPO_OVERNIGHT':
      return 'GC001逆回购生息';
    default:
      return ruleCode;
  }
}
