'use client';

// Yuborish oynasidagi "Server tekshiruvi" qatori: tanlangan shakllar DRF backend dvigatelida (Python) qayta
// tekshiriladi va natija brauzerdagi (TS) hisob bilan solishtiriladi. Server natijasi asosiy.
// DRF backend ulanmagan bo'lsa (mustaqil demo) — hech narsa ko'rsatilmaydi.

import { useEffect, useMemo, useState } from 'react';
import { AlertTriangle, Loader2, ServerCog, ShieldCheck } from 'lucide-react';
import type { Finding, Justification } from '@/types';
import { buildValidateInput } from '@/services/evaluation';
import { useSource } from '@/services/hooks';
import { useValidationEnabled } from '@/services/useValidationEnabled';
import { compareFindings, serverEngineHealth, validateOnServer, type EngineDiff } from '@/services/serverEngine';
import { fmtNum } from '@/lib/format';

export interface ServerCheckItem {
  subId: string;
  code: string;
  /** brauzerdagi (TS dvigatel) topilmalar va ball */
  findings: Finding[];
  score: number;
  justifications: Justification[];
}

interface Row {
  code: string;
  local: number;
  server: number;
  diff: EngineDiff;
  canSubmit: boolean;
  total: number;
}

type State =
  | { state: 'off' }
  | { state: 'checking' }
  | { state: 'done'; rows: Row[]; version: string; ms: number }
  | { state: 'error'; message: string };

export function ServerCheck({ items, beforeCheck }: { items: ServerCheckItem[]; beforeCheck?: () => Promise<void> }) {
  const src = useSource();
  // jadval tekshiruvi o'chirilgan (Django admin) — solishtiradigan narsa yo'q
  const validationOn = useValidationEnabled();
  const [state, setState] = useState<State>({ state: 'off' });
  // tekshiruv faqat mazmun o'zgarganda qayta ishlaydi (har bir render'da emas)
  const signature = useMemo(() => (validationOn ? '' : 'off|') + items.map((i) => `${i.subId}:${i.score}:${i.findings.map((f) => `${f.key}~${f.stamp ?? ''}`).join(',')}`).join('|'), [items, validationOn]);

  useEffect(() => {
    if (!items.length || !validationOn) return;
    const ctrl = new AbortController();
    let cancelled = false;
    const timer = setTimeout(async () => {
      const health = await serverEngineHealth();
      if (cancelled) return;
      if (!health) {
        setState({ state: 'off' });
        return;
      }
      setState({ state: 'checking' });
      try {
        // saqlanmagan o'zgarishlar avval do'konga yoziladi — server ham aynan shu qiymatlarni ko'radi
        await beforeCheck?.();
        const t0 = performance.now();
        const rows: Row[] = [];
        for (const item of items) {
          const input = buildValidateInput(src, item.subId);
          if (!input) continue;
          const res = await validateOnServer(input, item.justifications, ctrl.signal);
          rows.push({ code: item.code, local: item.score, server: res.score.total, diff: compareFindings(item.findings, res.findings), canSubmit: res.canSubmit, total: res.findings.length });
        }
        if (!cancelled) setState({ state: 'done', rows, version: health.engine.version, ms: performance.now() - t0 });
      } catch (e) {
        if (!cancelled && !ctrl.signal.aborted) setState({ state: 'error', message: (e as Error).message });
      }
    }, 350);
    return () => {
      cancelled = true;
      clearTimeout(timer);
      ctrl.abort();
    };
    // signature — items mazmunining barqaror ifodasi; src/beforeCheck har render'da yangi bo'lishi mumkin
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [signature]);

  if (!validationOn || state.state === 'off' || !items.length) return null;

  if (state.state === 'checking') {
    return (
      <div className="flex items-center gap-2 rounded-xl border bg-[var(--color-subtle)] px-3.5 py-2.5 text-[12.5px] text-muted-foreground" aria-live="polite" data-testid="server-check">
        <Loader2 className="size-4 shrink-0 animate-spin" /> Server tekshiruvi…
      </div>
    );
  }

  if (state.state === 'error') {
    return (
      <div className="flex items-start gap-2 rounded-xl border bg-[var(--color-subtle)] px-3.5 py-2.5 text-[12.5px] text-muted-foreground" aria-live="polite" data-testid="server-check">
        <ServerCog className="mt-0.5 size-4 shrink-0" />
        <span>Server tekshiruvi bajarilmadi ({state.message}) — brauzerdagi tekshiruv natijasi ko&apos;rsatilmoqda.</span>
      </div>
    );
  }

  const bad = state.rows.filter((r) => !r.diff.same || r.local !== r.server);
  const findings = state.rows.reduce((a, r) => a + r.total, 0);

  if (!bad.length) {
    return (
      <div className="flex items-center gap-2 rounded-xl border border-[color-mix(in_oklab,var(--tone-green-fg),transparent_78%)] bg-[var(--tone-green-bg)] px-3.5 py-2.5 text-[12.5px] text-[var(--tone-green-fg)]" aria-live="polite" data-testid="server-check" data-state="match">
        <ShieldCheck className="size-4 shrink-0" />
        <span className="min-w-0 flex-1">
          <b className="font-semibold">Server tekshiruvi mos keldi:</b> {state.rows.length} ta shakl, {findings} ta topilma — ball va topilmalar brauzerdagi bilan bir xil.
        </span>
        <span className="shrink-0 tabular opacity-80" title={`${Math.round(state.ms)} ms`}>
          dvigatel v{state.version}
        </span>
      </div>
    );
  }

  return (
    <div className="rounded-xl border border-[color-mix(in_oklab,var(--tone-amber-fg),transparent_75%)] bg-[var(--tone-amber-bg)] p-3.5 text-[12.5px]" aria-live="polite" data-testid="server-check" data-state="mismatch">
      <div className="mb-1.5 flex items-center gap-1.5 text-[14px] font-semibold text-[var(--tone-amber-fg)]">
        <AlertTriangle className="size-4 shrink-0" /> Server natijasi brauzerdagidan farq qiladi
      </div>
      <ul className="space-y-1">
        {bad.map((r) => (
          <li key={r.code} className="rounded-[10px] bg-card px-3 py-2">
            <b>{r.code}</b> · ball: brauzer {fmtNum(r.local, r.local % 1 ? 1 : 0)}, server {fmtNum(r.server, r.server % 1 ? 1 : 0)}
            {r.diff.onlyServer.length > 0 && ` · faqat serverda: ${r.diff.onlyServer.slice(0, 3).join(', ')}${r.diff.onlyServer.length > 3 ? '…' : ''}`}
            {r.diff.onlyLocal.length > 0 && ` · faqat brauzerda: ${r.diff.onlyLocal.slice(0, 3).join(', ')}${r.diff.onlyLocal.length > 3 ? '…' : ''}`}
            {r.diff.changed.length > 0 && ` · farqli: ${r.diff.changed.slice(0, 3).join(', ')}${r.diff.changed.length > 3 ? '…' : ''}`}
          </li>
        ))}
      </ul>
      <div className="mt-2 text-[var(--tone-amber-fg)] opacity-90">Server natijasi asosiy hisoblanadi. Sahifani yangilab qayta urinib ko&apos;ring.</div>
    </div>
  );
}
