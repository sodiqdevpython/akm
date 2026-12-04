'use client';

// Shakllar ro'yxati ("Hisobotlarim"): Trendora "Planner — List View" qatorlari yoki kartalar to'ri.
// Har bir shakl: kod avatari, nom, to'ldirilganlik, holat, ball va keyingi amal.

import type { ReactNode } from 'react';
import Link from 'next/link';
import { ArrowRight, MessageSquareWarning } from 'lucide-react';
import { cn } from '@/lib/utils';
import { ScoreBadge, StatusBadge, TONE } from '@/components/common/badges';
import { useSource } from '@/services/hooks';
import { fillRatio, subScore } from '@/services/evaluation';
import type { SubmissionRecord } from '@/services/mock/world';

export const FORM_CTA: Record<SubmissionRecord['status'], string> = {
  not_started: 'Boshlash',
  draft: 'Davom ettirish',
  returned: 'Tuzatish',
  submitted: "Ko'rish",
  in_review: "Ko'rish",
  accepted: "Ko'rish",
  missed: "Ko'rish",
};

/** Holatga mos avatar rangi */
const AVATAR: Record<SubmissionRecord['status'], string> = {
  not_started: TONE.slate,
  draft: TONE.sky,
  submitted: TONE.violet,
  in_review: TONE.violet,
  returned: TONE.amber,
  accepted: TONE.green,
  missed: TONE.rose,
};

/** Holatga mos progress rangi */
const FILL: Record<SubmissionRecord['status'], string> = {
  not_started: 'bg-[var(--brand)]',
  draft: 'bg-[var(--brand)]',
  submitted: 'bg-[var(--series-1)]',
  in_review: 'bg-[var(--series-1)]',
  returned: 'bg-[var(--series-3)]',
  accepted: 'bg-[var(--series-4)]',
  missed: 'bg-[var(--color-error)]',
};

/** Amal talab qiladigan holatlar. Urg'u rangi tejamkor: to'liq ko'k — faqat eng shoshilinch (qaytarilgan),
 *  qoralama / boshlanmagan — yumshoq ko'k, ko'rish — oddiy kontur tugma. */
const ACTIONABLE = new Set<SubmissionRecord['status']>(['not_started', 'draft', 'returned']);

/** Qaytarilgan hisobotning oxirgi qaytarish izohi */
export function returnNote(s: SubmissionRecord): string | undefined {
  return [...s.history].reverse().find((h) => h.to === 'returned')?.note;
}

function FillBar({ value, status, className }: { value: number; status: SubmissionRecord['status']; className?: string }) {
  return (
    <span className={cn('block h-2 w-full overflow-hidden rounded-full bg-[var(--chart-grid)]', className)}>
      <span className={cn('block h-full rounded-full transition-[width] duration-500', FILL[status])} style={{ width: `${Math.round(value * 100)}%` }} />
    </span>
  );
}

function CodeAvatar({ code, status, className }: { code: string; status: SubmissionRecord['status']; className?: string }) {
  return <span className={cn('flex size-10 shrink-0 items-center justify-center rounded-full text-[12.5px] font-semibold tabular', AVATAR[status], className)}>{code}</span>;
}

/** Shakllar ro'yxati: holat, to'ldirilganlik, ball va keyingi amal */
export function FormTiles({
  subs,
  showReturnNote,
  meta,
  view = 'list',
  className,
}: {
  subs: SubmissionRecord[];
  /** qaytarilgan shakllarda boshqaruvchi izohini ko'rsatish */
  showReturnNote?: boolean;
  /** qo'shimcha yozuv (masalan e'lon nomi yoki yuborilgan sana) */
  meta?: (s: SubmissionRecord) => ReactNode;
  /** ko'rinish: qatorlar (Trendora List View) yoki kartalar */
  view?: 'list' | 'grid';
  className?: string;
}) {
  const src = useSource();
  const items = subs.flatMap((s) => {
    const t = src.template(s.templateId);
    if (!t) return [];
    return [
      {
        s,
        t,
        fill: fillRatio(src, s),
        score: s.status === 'not_started' ? null : subScore(src, s),
        note: showReturnNote && s.status === 'returned' ? returnNote(s) : undefined,
        extra: meta?.(s),
      },
    ];
  });

  if (view === 'grid')
    return (
      <div className={cn('grid gap-4 sm:grid-cols-2 2xl:grid-cols-3', className)}>
        {items.map(({ s, t, fill, score, note, extra }) => (
          <Link key={s.id} href={`/akm/reports/${s.id}`} className="group card-interactive flex min-w-0 flex-col rounded-2xl border bg-card shadow-[var(--shadow-card)] outline-none focus-visible:ring-3 focus-visible:ring-ring/30">
            <div className="flex flex-1 flex-col gap-3 p-4">
              <div className="flex items-start justify-between gap-2">
                <CodeAvatar code={t.code} status={s.status} />
                <StatusBadge status={s.status} />
              </div>
              <div className="min-w-0">
                <div className="line-clamp-2 text-[14px] leading-snug font-semibold">{t.title}</div>
                {extra && <div className="mt-1 truncate text-[12.5px] text-muted-foreground">{extra}</div>}
              </div>
              {note && (
                <div className="flex items-start gap-2 rounded-[10px] bg-[var(--tone-amber-bg)] px-2.5 py-2 text-[12.5px] text-[var(--tone-amber-fg)]">
                  <MessageSquareWarning className="mt-px size-3.5 shrink-0" />
                  <span className="line-clamp-2 min-w-0">{note}</span>
                </div>
              )}
              <div className="mt-auto">
                <div className="mb-2 flex items-center justify-between text-[13px]">
                  <span className="text-muted-foreground">To&apos;ldirilganlik</span>
                  <span className="font-medium tabular">{Math.round(fill * 100)}%</span>
                </div>
                <FillBar value={fill} status={s.status} />
              </div>
            </div>
            <div className="flex items-center justify-between gap-2 border-t px-4 py-3">
              <span className="flex items-center gap-1.5 text-[13px] text-muted-foreground">
                Ball <ScoreBadge score={score} />
              </span>
              <CtaLabel status={s.status} />
            </div>
          </Link>
        ))}
      </div>
    );

  return (
    <div className={cn('min-w-0 space-y-2', className)}>
      {/* sarlavha qatori (Trendora jadval sarlavhasi) */}
      <div className="hidden grid-cols-[minmax(0,2.4fr)_minmax(140px,1fr)_150px_64px_128px] items-center gap-4 rounded-[10px] border bg-secondary px-4 py-2.5 text-[13px] font-medium text-muted-foreground md:grid">
        <span>Shakl</span>
        <span>To&apos;ldirilganlik</span>
        <span>Holat</span>
        <span className="text-right">Ball</span>
        <span />
      </div>
      <ul className="space-y-2">
        {items.map(({ s, t, fill, score, note, extra }) => (
          <li key={s.id}>
            <Link
              href={`/akm/reports/${s.id}`}
              className={cn(
                'group grid grid-cols-1 items-center gap-x-4 gap-y-3 rounded-xl border bg-card px-4 py-3 shadow-[var(--shadow-xs)] outline-none transition-colors duration-150 hover:bg-[var(--color-subtle)] focus-visible:ring-3 focus-visible:ring-ring/30 md:grid-cols-[minmax(0,2.4fr)_minmax(140px,1fr)_150px_64px_128px]',
                s.status === 'returned' && 'border-[color-mix(in_oklab,var(--series-3),transparent_45%)]',
              )}
            >
              <span className="flex min-w-0 items-center gap-3">
                <CodeAvatar code={t.code} status={s.status} />
                <span className="min-w-0">
                  <span className="block truncate text-[14px] font-medium">{t.title}</span>
                  <span className="mt-0.5 flex min-w-0 items-center gap-2 text-[12.5px] text-muted-foreground">
                    <StatusBadge status={s.status} className="md:hidden" />
                    {extra ? <span className="truncate">{extra}</span> : <span className="hidden truncate md:inline">{t.code}-shakl</span>}
                  </span>
                </span>
              </span>
              <span className="hidden items-center gap-2.5 md:flex">
                <FillBar value={fill} status={s.status} />
                <span className="w-9 shrink-0 text-right text-[13px] text-muted-foreground tabular">{Math.round(fill * 100)}%</span>
              </span>
              <span className="hidden md:block">
                <StatusBadge status={s.status} />
              </span>
              <span className="hidden text-right md:block">
                <ScoreBadge score={score} />
              </span>
              <span className="hidden justify-end md:flex">
                <CtaLabel status={s.status} />
              </span>
              {/* mobil: progress chiziq, ball va amal */}
              <span className="flex items-center gap-2.5 md:hidden">
                <FillBar value={fill} status={s.status} className="min-w-12 flex-1" />
                <span className="shrink-0 text-[12.5px] text-muted-foreground tabular">{Math.round(fill * 100)}%</span>
                {score !== null && <ScoreBadge score={score} />}
                <CtaLabel status={s.status} />
              </span>
              {note && (
                <span className="flex items-start gap-2 rounded-[10px] bg-[var(--tone-amber-bg)] px-3 py-2 text-[12.5px] text-[var(--tone-amber-fg)] md:col-span-5">
                  <MessageSquareWarning className="mt-px size-3.5 shrink-0" />
                  <span className="line-clamp-2 min-w-0">{note}</span>
                </span>
              )}
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}

function CtaLabel({ status }: { status: SubmissionRecord['status'] }) {
  const urgent = status === 'returned';
  const soft = !urgent && ACTIONABLE.has(status);
  return (
    <span
      className={cn(
        'inline-flex h-8 shrink-0 items-center gap-1.5 rounded-[8px] px-3 text-[13px] font-semibold whitespace-nowrap transition duration-150',
        urgent && 'brand-grad shadow-[0_1px_2px_rgb(37_99_235/0.25)] group-hover:brightness-[1.06]',
        soft && 'border border-[var(--color-primary-ghost)] bg-[var(--color-primary-soft)] text-[var(--color-primary-hex)] group-hover:border-[var(--color-primary-hex)]',
        !urgent && !soft && 'border border-input bg-card text-foreground shadow-[var(--shadow-xs)] group-hover:bg-secondary',
      )}
    >
      {FORM_CTA[status]} <ArrowRight className="size-3.5 transition group-hover:translate-x-0.5" />
    </span>
  );
}
