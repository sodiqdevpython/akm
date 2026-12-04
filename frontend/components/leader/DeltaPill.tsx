'use client';

// Trendora o'zgarish pill'i: yashil (yaxshi) / ko'k (yomon) / kulrang (o'zgarishsiz), konturli.

import { ArrowDown, ArrowUp, Minus } from 'lucide-react';
import { cn } from '@/lib/utils';
import { fmtNum } from '@/lib/format';

export function DeltaPill({
  value,
  suffix = '%',
  digits = 1,
  goodWhenUp = true,
  signed = false,
  className,
}: {
  value: number | null | undefined;
  suffix?: string;
  digits?: number;
  goodWhenUp?: boolean;
  /** "+" belgisini ko'rsatish */
  signed?: boolean;
  className?: string;
}) {
  if (value === null || value === undefined || Number.isNaN(value)) return <span className={cn('text-[12px] text-[var(--color-text-faint)]', className)}>—</span>;
  const flat = Math.abs(value) < Math.pow(10, -digits) / 2 || Math.abs(value) < 0.05;
  const good = goodWhenUp ? value > 0 : value < 0;
  return (
    <span
      className={cn(
        'inline-flex h-[22px] shrink-0 items-center gap-1 rounded-full border px-1.5 text-[12px] font-semibold whitespace-nowrap tabular',
        flat
          ? 'border-input bg-card text-muted-foreground'
          : good
            ? 'border-[color-mix(in_oklab,var(--tone-green-fg),transparent_72%)] bg-[var(--tone-green-bg)] text-[var(--tone-green-fg)]'
            : 'border-[color-mix(in_oklab,var(--tone-rose-fg),transparent_72%)] bg-[var(--tone-rose-bg)] text-[var(--tone-rose-fg)]',
        className,
      )}
    >
      {flat ? <Minus className="size-3" /> : value > 0 ? <ArrowUp className="size-3" strokeWidth={2.5} /> : <ArrowDown className="size-3" strokeWidth={2.5} />}
      {signed && !flat && (value > 0 ? '+' : '−')}
      {fmtNum(flat ? 0 : Math.abs(value), digits)}
      {suffix}
    </span>
  );
}

// oltin / kumush / bronza — yumshoq medal ranglari (yorug' va qorong'i rejim)
export const MEDAL = [
  'bg-[#fff4d6] text-[#8a6100] ring-1 ring-[#f4d27a] dark:bg-[#3a2d0c] dark:text-[#f8d779] dark:ring-[#6b5414]',
  'bg-[#eef1f5] text-[#4a5163] ring-1 ring-[#d5dae2] dark:bg-[#22252e] dark:text-[#c5ccd8] dark:ring-[#3a3f4b]',
  'bg-[#fbeee4] text-[#8a4a1c] ring-1 ring-[#efc6a6] dark:bg-[#3a2416] dark:text-[#f0b48a] dark:ring-[#6b4128]',
];

/** Reyting o'rni: 1–3 — medal rangidagi doira, qolganlari — oddiy raqam; teng o'rin — "=2" */
export function RankBadge({ rank, tied, className }: { rank: number; tied?: boolean; className?: string }) {
  return (
    <span
      className={cn('inline-flex h-7 min-w-7 items-center justify-center rounded-full px-1 text-[12px] font-semibold tabular', rank <= 3 ? MEDAL[rank - 1] : 'text-muted-foreground', className)}
      title={tied ? `${rank}-o'rin (teng)` : `${rank}-o'rin`}
    >
      {tied ? `=${rank}` : rank}
    </span>
  );
}
