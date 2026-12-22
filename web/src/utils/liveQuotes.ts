export type LiveSource = 'eastmoney' | 'tencent';

export interface LiveQuote {
  symbol: string;
  code: string;
  name: string;
  source: LiveSource;
  price: number;
  prev_close: number;
  change_amount: number;
  change_pct: number;
  quote_time: string;
  fetched_at: string;
}

export interface LiveQuoteBatch {
  quotes: Record<string, LiveQuote>;
  source: LiveSource;
  fetchedAt: string;
}

const BJT_OFFSET_MS = 8 * 60 * 60 * 1000;

function pad2(n: number): string {
  return String(n).padStart(2, '0');
}

function formatUtcAsBjt(ms: number): string {
  const d = new Date(ms + BJT_OFFSET_MS);
  return `${d.getUTCFullYear()}-${pad2(d.getUTCMonth() + 1)}-${pad2(d.getUTCDate())} ${pad2(
    d.getUTCHours(),
  )}:${pad2(d.getUTCMinutes())}:${pad2(d.getUTCSeconds())}`;
}

export function nowBjtString(): string {
  return formatUtcAsBjt(Date.now());
}

export function epochToBjtString(epochSec: number): string {
  if (!Number.isFinite(epochSec) || epochSec <= 0) return nowBjtString();
  return formatUtcAsBjt(epochSec * 1000);
}

/** True during A-share continuous/call auction windows (Mon-Fri, Beijing Time). */
export function isCnTradingHoursNow(): boolean {
  const d = new Date(Date.now() + BJT_OFFSET_MS);
  const day = d.getUTCDay(); // 0=Sun, 6=Sat
  if (day === 0 || day === 6) return false;
  const hhmm = d.getUTCHours() * 100 + d.getUTCMinutes();
  return (hhmm >= 925 && hhmm <= 1132) || (hhmm >= 1258 && hhmm <= 1505);
}

function toEastmoneySecid(symbol: string): string | null {
  const s = symbol.trim().toLowerCase();
  if (s.startsWith('sh')) return `1.${s.slice(2)}`;
  if (s.startsWith('sz')) return `0.${s.slice(2)}`;
  return null;
}

function formatTencentTimestamp(raw: string): string {
  const digits = (raw || '').replace(/\D/g, '');
  if (digits.length >= 14) {
    return `${digits.slice(0, 4)}-${digits.slice(4, 6)}-${digits.slice(6, 8)} ${digits.slice(
      8,
      10,
    )}:${digits.slice(10, 12)}:${digits.slice(12, 14)}`;
  }
  return nowBjtString();
}

function toFiniteNumber(val: unknown, fallback = 0): number {
  if (typeof val === 'number') return Number.isFinite(val) ? val : fallback;
  if (val === null || val === undefined) return fallback;
  const str = String(val).trim();
  if (str === '' || str === '-' || str === '--') return fallback;
  const n = Number(str);
  return Number.isFinite(n) ? n : fallback;
}

interface EastmoneyDiffItem {
  f2?: unknown;
  f3?: unknown;
  f4?: unknown;
  f12?: unknown;
  f13?: unknown;
  f14?: unknown;
  f18?: unknown;
  f124?: unknown;
}

interface EastmoneyPayload {
  data?: {
    diff?: EastmoneyDiffItem[] | Record<string, EastmoneyDiffItem>;
  };
}

export function fetchEastmoneyJsonp(
  symbols: string[],
  timeoutMs = 8000,
): Promise<Record<string, LiveQuote>> {
  const norm = Array.from(new Set(symbols.map((s) => s.trim().toLowerCase()).filter(Boolean)));
  const secids = norm.map(toEastmoneySecid).filter((v): v is string => Boolean(v));
  if (secids.length === 0) return Promise.resolve({});

  return new Promise((resolve, reject) => {
    const cbName = `__aq_em_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
    const win = window as unknown as Record<string, unknown>;
    const script = document.createElement('script');
    script.async = true;

    let settled = false;
    const cleanup = () => {
      window.clearTimeout(timer);
      if (script.parentNode) script.parentNode.removeChild(script);
      try {
        delete win[cbName];
      } catch {
        win[cbName] = undefined;
      }
    };

    const fail = (err: Error) => {
      if (settled) return;
      settled = true;
      cleanup();
      reject(err);
    };

    const timer = window.setTimeout(() => {
      fail(new Error('东方财富实时行情请求超时'));
    }, timeoutMs);

    win[cbName] = (payload: EastmoneyPayload) => {
      if (settled) return;
      settled = true;
      try {
        const diff = payload?.data?.diff;
        const items: EastmoneyDiffItem[] = Array.isArray(diff)
          ? diff
          : diff && typeof diff === 'object'
          ? Object.values(diff)
          : [];
        const fetchedAt = nowBjtString();
        const out: Record<string, LiveQuote> = {};
        for (const item of items) {
          const code = String(item.f12 ?? '').trim();
          if (!code) continue;
          const prefix = String(item.f13) === '1' ? 'sh' : 'sz';
          const symbol = `${prefix}${code}`.toLowerCase();
          const price = toFiniteNumber(item.f2, 0);
          if (price <= 0) continue;
          const prevClose = toFiniteNumber(item.f18, price);
          const changeAmt = toFiniteNumber(item.f4, price - prevClose);
          const changePct = toFiniteNumber(
            item.f3,
            prevClose > 0 ? ((price - prevClose) / prevClose) * 100 : 0,
          );
          const epoch = toFiniteNumber(item.f124, 0);
          out[symbol] = {
            symbol,
            code,
            name: String(item.f14 ?? symbol).trim(),
            source: 'eastmoney',
            price,
            prev_close: prevClose,
            change_amount: changeAmt,
            change_pct: changePct,
            quote_time: epoch > 0 ? epochToBjtString(epoch) : fetchedAt,
            fetched_at: fetchedAt,
          };
        }
        cleanup();
        if (Object.keys(out).length === 0) {
          reject(new Error('东方财富未返回有效实时价格'));
          return;
        }
        resolve(out);
      } catch (e) {
        cleanup();
        reject(e instanceof Error ? e : new Error('解析东方财富行情失败'));
      }
    };

    script.onerror = () => fail(new Error('东方财富实时行情网络异常'));
    script.src =
      'https://push2.eastmoney.com/api/qt/ulist.np/get' +
      '?fltt=2&invt=2&fields=f2,f3,f4,f12,f13,f14,f18,f124' +
      `&secids=${encodeURIComponent(secids.join(','))}` +
      `&cb=${encodeURIComponent(cbName)}&_=${Date.now()}`;

    document.head.appendChild(script);
  });
}

export function fetchTencentScript(
  symbols: string[],
  timeoutMs = 8000,
): Promise<Record<string, LiveQuote>> {
  const norm = Array.from(new Set(symbols.map((s) => s.trim().toLowerCase()).filter(Boolean)));
  if (norm.length === 0) return Promise.resolve({});

  return new Promise((resolve, reject) => {
    const win = window as unknown as Record<string, unknown>;
    const script = document.createElement('script');
    script.async = true;
    script.charset = 'gbk';

    let settled = false;
    const cleanup = () => {
      window.clearTimeout(timer);
      if (script.parentNode) script.parentNode.removeChild(script);
    };

    const timer = window.setTimeout(() => {
      if (settled) return;
      settled = true;
      cleanup();
      reject(new Error('腾讯财经实时行情请求超时'));
    }, timeoutMs);

    script.onerror = () => {
      if (settled) return;
      settled = true;
      cleanup();
      reject(new Error('腾讯财经实时行情网络异常'));
    };

    script.onload = () => {
      if (settled) return;
      settled = true;
      try {
        const fetchedAt = nowBjtString();
        const out: Record<string, LiveQuote> = {};
        for (const sym of norm) {
          const raw = win[`v_${sym}`];
          if (typeof raw !== 'string' || !raw.includes('~')) continue;
          const fields = raw.split('~');
          if (fields.length < 34) continue;
          const price = toFiniteNumber(fields[3], 0);
          if (price <= 0) continue;
          const prevClose = toFiniteNumber(fields[4], price);
          const changeAmt = toFiniteNumber(fields[31], price - prevClose);
          const changePct = toFiniteNumber(
            fields[32],
            prevClose > 0 ? ((price - prevClose) / prevClose) * 100 : 0,
          );
          out[sym] = {
            symbol: sym,
            code: fields[2]?.trim() || sym.slice(2),
            name: fields[1]?.trim() || sym,
            source: 'tencent',
            price,
            prev_close: prevClose,
            change_amount: changeAmt,
            change_pct: changePct,
            quote_time: formatTencentTimestamp(fields[30] ?? ''),
            fetched_at: fetchedAt,
          };
        }
        cleanup();
        if (Object.keys(out).length === 0) {
          reject(new Error('腾讯财经未返回有效实时价格'));
          return;
        }
        resolve(out);
      } catch (e) {
        cleanup();
        reject(e instanceof Error ? e : new Error('解析腾讯财经行情失败'));
      }
    };

    script.src = `https://qt.gtimg.cn/q=${norm.join(',')}&_=${Date.now()}`;
    document.head.appendChild(script);
  });
}

export async function fetchLiveQuotes(symbols: string[]): Promise<LiveQuoteBatch> {
  const errors: string[] = [];
  try {
    const quotes = await fetchEastmoneyJsonp(symbols);
    return { quotes, source: 'eastmoney', fetchedAt: nowBjtString() };
  } catch (err) {
    errors.push(err instanceof Error ? err.message : String(err));
  }
  try {
    const quotes = await fetchTencentScript(symbols);
    return { quotes, source: 'tencent', fetchedAt: nowBjtString() };
  } catch (err) {
    errors.push(err instanceof Error ? err.message : String(err));
  }
  throw new Error(errors.join('；'));
}
