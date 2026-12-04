// DRF backend (../backend, 1-bosqich: `engine`) bilan aloqa.
//
// Brauzer /drf/* ga murojaat qiladi; next.config.ts uni AKM_DRF_URL dagi DRF serverining /api/* yo'llariga
// proksilaydi (bir xil origin — CSP `connect-src 'self'` buzilmaydi, CORS kerak emas).
// AKM_DRF_URL berilmagan bo'lsa (mustaqil demo, Vercel) /drf/health 404 qaytaradi va server tekshiruvi jimgina
// o'chadi — ilova avvalgidek faqat brauzerdagi TS dvigatel bilan ishlaydi.
//
// TS dvigatel (lib/validation, lib/scoring) jonli tekshiruv uchun qoladi; server natijasi asosiy.
// Ikkalasi bitta golden fayl bilan sinaladi (lib/validation/parity.test.ts ↔ backend/engine/tests/golden).

import type { Finding, Justification, ScoreBreakdown, Severity } from '@/types';
import type { TemplateInput, ValidateInput } from '@/lib/validation/engine';

const BASE = '/drf';

export interface ServerHealth {
  status: 'ok';
  service: string;
  version: string;
  engine: { version: string; ruleTypes: number; public: boolean };
  database: 'not_configured' | 'ok' | 'error';
  time: string;
}

export interface ServerValidateResult {
  templateCode: string;
  findings: Finding[];
  score: ScoreBreakdown;
  counts: Record<Severity, number>;
  ruleErrors: { ruleId: string; message: string }[];
  fill: { rows: number; filledRows: number; cells: number; filledCells: number; share: number };
  /** bloklovchi xato yo'q va shakl bo'sh emas */
  canSubmit: boolean;
  engine: { version: string };
}

let healthy: Promise<ServerHealth | null> | null = null;

/** DRF backend ulanganmi. Muvaffaqiyatli javob keshlanadi; ulanmagan bo'lsa keyingi chaqiruvda qayta tekshiriladi. */
export function serverEngineHealth(): Promise<ServerHealth | null> {
  if (healthy) return healthy;
  const probe = fetch(`${BASE}/health`, { cache: 'no-store' })
    .then((r) => (r.ok ? (r.json() as Promise<ServerHealth>) : null))
    .then((h) => (h && h.service === 'akm-backend' && h.engine?.public ? h : null))
    .catch(() => null);
  healthy = probe;
  void probe.then((h) => {
    if (!h && healthy === probe) healthy = null;
  });
  return probe;
}

/** Dvigatelga faqat hisob uchun kerakli maydonlar ketadi: fayl mazmuni (dataUrl) serverga yuborilmaydi */
function wireInput(t: TemplateInput) {
  return {
    template: t.template,
    values: t.values,
    dynamicRows: t.dynamicRows ?? null,
    attachments: (t.attachments ?? []).map((a) => ({ rowCode: a.rowCode ?? null })),
    period: t.period ?? null,
  };
}

export async function validateOnServer(input: ValidateInput, justifications: Justification[] = [], signal?: AbortSignal): Promise<ServerValidateResult> {
  const res = await fetch(`${BASE}/engine/validate`, {
    method: 'POST',
    // tizimga kirgan foydalanuvchi uchun backend CSRF tokenini talab qiladi (akm_csrftoken cookie'si)
    headers: { 'content-type': 'application/json', 'X-CSRFToken': typeof document === 'undefined' ? '' : (document.cookie.match(/(?:^|; )akm_csrftoken=([^;]+)/)?.[1] ?? '') },
    cache: 'no-store',
    signal,
    body: JSON.stringify({
      current: wireInput(input.current),
      previous: input.previous ? wireInput(input.previous) : null,
      subPeriods: (input.subPeriods ?? []).map(wireInput),
      related: (input.related ?? []).map(wireInput),
      settings: input.settings,
      justifications: justifications.map((j) => ({ findingKey: j.findingKey, status: j.status, valueStamp: j.valueStamp ?? null })),
    }),
  });
  if (!res.ok) {
    const body = (await res.json().catch(() => null)) as { detail?: string } | null;
    throw new Error(body?.detail ?? `Server tekshiruvi bajarilmadi (${res.status})`);
  }
  return (await res.json()) as ServerValidateResult;
}

export interface EngineDiff {
  same: boolean;
  /** faqat brauzerda / faqat serverda chiqqan topilmalar kalitlari */
  onlyLocal: string[];
  onlyServer: string[];
  /** ikkalasida bor, lekin jiddiyligi, ayirmasi yoki qiymat muhri farq qiladi */
  changed: string[];
}

/** Brauzer (TS) va server (Python) topilmalarini solishtiradi: kalit, jiddiylik, ayirma va qiymat muhri bo'yicha */
export function compareFindings(local: Finding[], server: Finding[]): EngineDiff {
  const sig = (f: Finding) => `${f.severity}|${f.penalty}|${f.stamp ?? ''}`;
  const l = new Map(local.map((f) => [f.key, sig(f)]));
  const s = new Map(server.map((f) => [f.key, sig(f)]));
  const onlyLocal = [...l.keys()].filter((k) => !s.has(k));
  const onlyServer = [...s.keys()].filter((k) => !l.has(k));
  const changed = [...l.keys()].filter((k) => s.has(k) && s.get(k) !== l.get(k));
  return { same: !onlyLocal.length && !onlyServer.length && !changed.length, onlyLocal, onlyServer, changed };
}
