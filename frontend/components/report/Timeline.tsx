'use client';

// A5. Hisobot vaqt chizig'i va versiyalar orasidagi farq.

import { useMemo, useState } from 'react';
import { CheckCircle2, Circle, Clock, FileEdit, RotateCcw, Send, XCircle } from 'lucide-react';
import type { ReportTemplate, SubmissionStatus } from '@/types';
import { cn } from '@/lib/utils';
import { fmtDateTime } from '@/lib/format';
import { formatValue, getModel, valuesEqual } from '@/lib/validation';
import type { SubmissionRecord } from '@/services/mock/world';
import { useT } from '@/lib/i18n/react';

const ICON: Record<SubmissionStatus, typeof Circle> = {
  not_started: Circle,
  draft: FileEdit,
  submitted: Send,
  in_review: Clock,
  returned: RotateCcw,
  accepted: CheckCircle2,
  missed: XCircle,
};

const LABEL: Partial<Record<SubmissionStatus, string>> = {
  draft: 'Yaratildi / tahrirlanmoqda',
  submitted: 'Yuborildi',
  in_review: "Ko'rib chiqish boshlandi",
  returned: 'Qaytarildi',
  accepted: 'Qabul qilindi',
  missed: "Muddat o'tdi",
};

/** Hodisa turi bo'yicha avatar rangi */
const DOT: Record<SubmissionStatus, string> = {
  not_started: 'bg-[var(--tone-slate-bg)] text-[var(--tone-slate-fg)]',
  draft: 'bg-[var(--tone-sky-bg)] text-[var(--tone-sky-fg)]',
  submitted: 'bg-[var(--tone-violet-bg)] text-[var(--tone-violet-fg)]',
  in_review: 'bg-[var(--tone-violet-bg)] text-[var(--tone-violet-fg)]',
  returned: 'bg-[var(--tone-amber-bg)] text-[var(--tone-amber-fg)]',
  accepted: 'bg-[var(--tone-green-bg)] text-[var(--tone-green-fg)]',
  missed: 'bg-[var(--tone-rose-bg)] text-[var(--tone-rose-fg)]',
};

/** `showScore` — ball faqat boshqaruvchi va rahbarga ko'rsatiladi */
export function Timeline({ sub, template, showScore }: { sub: SubmissionRecord; template: ReportTemplate; showScore: boolean }) {
  const t = useT();
  const events = [...sub.history].reverse();
  return (
    <div className="space-y-4 p-4 text-[12.5px]">
      <ol className="space-y-0">
        {events.length === 0 && <li className="rounded-xl border border-dashed px-3 py-6 text-center text-muted-foreground">Hali harakat yo&apos;q</li>}
        {events.map((e, i) => {
          const Icon = ICON[e.to];
          return (
            <li key={e.id} className="relative flex gap-3 pb-4 last:pb-0">
              {i < events.length - 1 && <span className="absolute top-9 bottom-0 left-[17px] w-px bg-border" aria-hidden />}
              <span className={cn('relative flex size-9 shrink-0 items-center justify-center rounded-full', DOT[e.to])}>
                <Icon className="size-4" />
              </span>
              <div className="min-w-0 flex-1 pt-0.5">
                <div className="flex flex-wrap items-baseline gap-x-1.5 text-[13.5px] font-semibold">
                  {e.from === 'returned' && e.to === 'draft' ? 'Tuzatish boshlandi' : e.to === 'submitted' && e.note ? 'Qayta yuborildi' : LABEL[e.to] ?? t(`status.${e.to}`)}
                  {showScore && e.score !== undefined && <span className="text-[12.5px] font-normal text-muted-foreground">· {e.score} ball</span>}
                </div>
                <div className="mt-0.5 text-[12px] text-[var(--color-text-faint)]">
                  {fmtDateTime(e.at)} · {e.by}
                </div>
                {e.note && <div className="mt-1.5 rounded-[10px] bg-secondary px-2.5 py-1.5 text-foreground/90">{e.note}</div>}
                {e.cells && e.cells.length > 0 && (
                  <div className="mt-1.5 flex flex-wrap items-center gap-1">
                    <span className="text-[11.5px] text-[var(--color-text-faint)]">Belgilangan kataklar:</span>
                    {e.cells.map((c) => (
                      <span key={c} className="inline-flex h-5 items-center rounded-full bg-[var(--tone-violet-bg)] px-1.5 font-mono text-[11px] text-[var(--tone-violet-fg)]">
                        {c}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            </li>
          );
        })}
      </ol>
      {sub.versions.length > 0 && <VersionDiff sub={sub} template={template} />}
    </div>
  );
}

function VersionDiff({ sub, template }: { sub: SubmissionRecord; template: ReportTemplate }) {
  const versions = sub.versions;
  const [a, setA] = useState(Math.max(0, versions.length - 2));
  const b = versions.length - 1;
  const model = getModel(template, sub.dynamicRows);
  const diff = useMemo(() => {
    // cur — "qaysidan" (eski), base — "qaysiga" (yangi); bitta versiyada: v1 → joriy qoralama
    const multi = versions.length > 1;
    const cur = multi ? versions[a].values : versions[0].values;
    const base = multi ? versions[b].values : sub.values;
    const out: { cell: string; label: string; from: string; to: string }[] = [];
    const rows = new Set([...Object.keys(base), ...Object.keys(cur)]);
    for (const r of rows) {
      const cols = new Set([...Object.keys(base[r] ?? {}), ...Object.keys(cur[r] ?? {})]);
      for (const c of cols) {
        const x = cur[r]?.[c] ?? null;
        const y = base[r]?.[c] ?? null;
        if (!valuesEqual(x, y)) out.push({ cell: `${r}/${c}`, label: `${model.rowByCode.get(r)?.node.label ?? r} › ${model.columnByPath.get(c)?.labels.join(' › ') ?? c}`, from: formatValue(x), to: formatValue(y) });
      }
    }
    return out;
  }, [versions, a, b, sub.values, model]);

  return (
    <div className="overflow-hidden rounded-xl border bg-card">
      <div className="flex items-center justify-between gap-2 border-b px-3 py-2.5">
        <span className="text-[13.5px] font-semibold">Versiyalar farqi</span>
        {versions.length > 1 ? (
          <select className="h-8 rounded-[8px] border border-input bg-card px-2 text-[12px] shadow-[var(--shadow-xs)]" value={a} onChange={(e) => setA(Number(e.target.value))}>
            {versions.slice(0, -1).map((v, i) => (
              <option key={v.version} value={i}>
                v{v.version} → v{versions[b].version}
              </option>
            ))}
          </select>
        ) : (
          <span className="text-[12px] text-muted-foreground">v{versions[0].version} → joriy qoralama</span>
        )}
      </div>
      <ul className="max-h-60 divide-y overflow-y-auto">
        {diff.length === 0 && <li className="p-3 text-muted-foreground">Farq yo&apos;q</li>}
        {diff.map((d) => (
          <li key={d.cell} className="px-3 py-2">
            <div className="truncate text-[11px] text-muted-foreground" title={d.label}>
              <span className="font-mono">{d.cell}</span> · {d.label}
            </div>
            <div className="tabular">
              <span className="text-[var(--tone-rose-fg)] line-through">{d.from || '∅'}</span> → <span className="font-medium text-[var(--tone-green-fg)]">{d.to || '∅'}</span>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
