'use client';

import type { ScoreBreakdown } from '@/types';
import { cn } from '@/lib/utils';
import { scoreTone } from '@/lib/scoring';
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover';
import { SeverityIcon } from '@/components/common/badges';
import { fmtNum } from '@/lib/format';

const TONE_COLOR = { good: 'var(--series-4)', mid: 'var(--series-3)', bad: 'var(--color-error)' } as const;

/** Yarim doira "chiziqli" shkala: to'lgan chiziqlar ball rangida, qolgani kulrang (Trendora ranglari) */
export function ScoreGauge({ score, size = 120, label = 'Kutilayotgan ball', sub }: { score: number | null; size?: number; label?: string; sub?: React.ReactNode }) {
  const v = score ?? 0;
  const tone = scoreTone(score);
  const ticks = 42;
  const cx = size / 2;
  const cy = size / 2 + 4;
  const rOuter = size / 2 - 2;
  const rInner = rOuter - Math.max(12, size * 0.13);
  const filled = score === null ? 0 : Math.round((Math.max(0, Math.min(100, v)) / 100) * ticks);
  return (
    <div className="flex flex-col items-center">
      <div className="relative" style={{ width: size, height: size / 2 + 10 }}>
        <svg width={size} height={size / 2 + 10} viewBox={`0 0 ${size} ${size / 2 + 10}`} role="img" aria-label={`${label}: ${fmtNum(v, 1)}`}>
          {Array.from({ length: ticks }).map((_, i) => {
            const a = Math.PI - (i / (ticks - 1)) * Math.PI;
            const x1 = cx + Math.cos(a) * rInner;
            const y1 = cy - Math.sin(a) * rInner;
            const x2 = cx + Math.cos(a) * rOuter;
            const y2 = cy - Math.sin(a) * rOuter;
            return <line key={i} x1={x1} y1={y1} x2={x2} y2={y2} strokeWidth={Math.max(2.5, size / 60)} strokeLinecap="round" stroke={i < filled ? TONE_COLOR[tone] : 'var(--chart-grid)'} style={{ transition: 'stroke .3s ease' }} />;
          })}
        </svg>
        <div className="absolute inset-x-0 bottom-0 flex flex-col items-center leading-none">
          <span className="font-semibold tracking-[-0.02em] tabular" style={{ fontSize: Math.max(20, size / 5.2) }}>
            {score === null ? '—' : fmtNum(v, v % 1 ? 1 : 0)}
          </span>
        </div>
      </div>
      <div className="mt-1.5 text-[13px] text-muted-foreground">{label}</div>
      {sub && <div className="mt-1 text-[13px]">{sub}</div>}
    </div>
  );
}

/** Header'dagi ixcham ball: bosilsa ayirmalar ro'yxati */
export function ScoreChip({
  score,
  breakdown,
  className,
  extra,
  label = 'Kutilayotgan ball',
}: {
  score: number | null;
  breakdown?: ScoreBreakdown | null;
  className?: string;
  extra?: { label: string; value: number }[];
  /** qabul qilingan hisobotda — "Yakuniy ball" */
  label?: string;
}) {
  const tone = scoreTone(score);
  return (
    <Popover>
      <PopoverTrigger asChild>
        <button
          className={cn(
            'inline-flex h-8 items-center gap-1.5 rounded-full border px-3 text-[12.5px] font-medium whitespace-nowrap transition duration-150 outline-none hover:shadow-[var(--shadow-xs)] focus-visible:ring-3 focus-visible:ring-ring/30',
            tone === 'good' && 'border-[color-mix(in_oklab,var(--tone-green-fg),transparent_70%)] bg-[var(--tone-green-bg)] text-[var(--tone-green-fg)]',
            tone === 'mid' && 'border-[color-mix(in_oklab,var(--tone-amber-fg),transparent_70%)] bg-[var(--tone-amber-bg)] text-[var(--tone-amber-fg)]',
            tone === 'bad' && 'border-[color-mix(in_oklab,var(--tone-rose-fg),transparent_70%)] bg-[var(--tone-rose-bg)] text-[var(--tone-rose-fg)]',
            className,
          )}
        >
          <span className="hidden sm:inline">{label}:</span>
          <span className="sm:hidden" aria-hidden>Ball:</span>
          <span className="sr-only sm:hidden">{label}</span>
          <span className="text-[14px] font-semibold tabular">{score === null ? '—' : fmtNum(score, score % 1 ? 1 : 0)}</span>
        </button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-80 overflow-hidden rounded-2xl p-0">
        <div className="border-b px-4 py-3 text-[14px] font-semibold">Ball qanday hisoblandi</div>
        <div className="space-y-1.5 p-4 text-[12.5px]">
          <div className="flex justify-between">
            <span>Boshlang&apos;ich ball</span>
            <span className="tabular">{breakdown?.base ?? 100}</span>
          </div>
          {breakdown?.deductions.map((d) => (
            <div key={d.ruleId} className="flex items-start justify-between gap-2">
              <span className="flex min-w-0 items-start gap-1">
                <SeverityIcon severity={d.severity} className="mt-0.5" />
                <span className="min-w-0">
                  <span className="font-mono text-[10px] text-muted-foreground">{d.ruleId}</span> · {d.findings} ta
                  <span className="block truncate text-muted-foreground">{d.message}</span>
                  {d.raw > d.capped && <span className="block text-[10px] text-muted-foreground">cheklov: {d.raw} → {d.capped}</span>}
                  {d.restored > 0 && <span className="block text-[10px] text-[var(--tone-sky-fg)]">asoslash qabul qilindi: +{d.restored}</span>}
                </span>
              </span>
              <span className="shrink-0 text-[var(--tone-rose-fg)] tabular">−{d.capped}</span>
            </div>
          ))}
          {breakdown && breakdown.emptyRequired.count > 0 && (
            <div className="flex justify-between">
              <span>Bo&apos;sh majburiy kataklar ({breakdown.emptyRequired.count})</span>
              <span className="text-[var(--tone-rose-fg)] tabular">−{breakdown.emptyRequired.penalty}</span>
            </div>
          )}
          {extra?.map((e) => (
            <div key={e.label} className="flex justify-between">
              <span>{e.label}</span>
              <span className="text-[var(--tone-rose-fg)] tabular">−{e.value}</span>
            </div>
          ))}
          {breakdown && breakdown.deductions.length === 0 && breakdown.emptyRequired.count === 0 && !extra?.length && <div className="text-muted-foreground">Ayirmalar yo&apos;q</div>}
          <div className="mt-2 flex justify-between border-t pt-2 font-semibold">
            <span>Natija</span>
            <span className="tabular">{score === null ? '—' : fmtNum(score, 1)}</span>
          </div>
          {breakdown && breakdown.blockers > 0 && (
            <div className="rounded-[10px] bg-[var(--tone-rose-bg)] p-2.5 text-[12px] text-[var(--tone-rose-fg)]">
              {breakdown.blockers} ta bloklovchi xato bor — tuzatilmaguncha hisobotni yuborib bo&apos;lmaydi.
            </div>
          )}
        </div>
      </PopoverContent>
    </Popover>
  );
}
