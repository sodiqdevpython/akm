'use client';

import { AlertOctagon, AlertTriangle, CheckCircle2, Circle, Clock, FileEdit, Info, RotateCcw, Send, XCircle } from 'lucide-react';
import type { Severity, SubmissionStatus } from '@/types';
import { cn } from '@/lib/utils';
import { scoreTone } from '@/lib/scoring';
import { useT } from '@/lib/i18n/react';
import { fmtNum } from '@/lib/format';

// Tailwind klasslarni statik ko'rishi uchun to'liq yozilgan
export const TONE = {
  green: 'bg-[var(--tone-green-bg)] text-[var(--tone-green-fg)]',
  blue: 'bg-[var(--tone-blue-bg)] text-[var(--tone-blue-fg)]',
  violet: 'bg-[var(--tone-violet-bg)] text-[var(--tone-violet-fg)]',
  rose: 'bg-[var(--tone-rose-bg)] text-[var(--tone-rose-fg)]',
  amber: 'bg-[var(--tone-amber-bg)] text-[var(--tone-amber-fg)]',
  slate: 'bg-[var(--tone-slate-bg)] text-[var(--tone-slate-fg)]',
  sky: 'bg-[var(--tone-sky-bg)] text-[var(--tone-sky-fg)]',
} as const;
export type Tone = keyof typeof TONE;
const T = (tone: Tone) => TONE[tone];

const STATUS_STYLE: Record<SubmissionStatus, { cls: string; icon: typeof Circle }> = {
  not_started: { cls: T('slate'), icon: Circle },
  draft: { cls: T('sky'), icon: FileEdit },
  submitted: { cls: T('blue'), icon: Send },
  in_review: { cls: T('violet'), icon: Clock },
  returned: { cls: T('amber'), icon: RotateCcw },
  accepted: { cls: T('green'), icon: CheckCircle2 },
  missed: { cls: T('rose'), icon: XCircle },
};

export const STATUS_DOT: Record<SubmissionStatus, string> = {
  not_started: 'bg-[var(--status-none)]',
  draft: 'bg-[#33b5e5]',
  submitted: 'bg-[var(--series-2)]',
  in_review: 'bg-[var(--series-1)]',
  returned: 'bg-[var(--status-mid)]',
  accepted: 'bg-[var(--status-good)]',
  missed: 'bg-[var(--status-bad)]',
};

export function StatusBadge({ status, className, compact }: { status: SubmissionStatus; className?: string; compact?: boolean }) {
  const t = useT();
  const s = STATUS_STYLE[status];
  const Icon = s.icon;
  return (
    <span className={cn('inline-flex h-[22px] items-center gap-1.5 rounded-full px-2 text-[12px] font-medium whitespace-nowrap', s.cls, compact && 'px-1.5', className)}>
      {compact ? <Icon className="size-3" /> : <span className={cn('size-1.5 shrink-0 rounded-full', STATUS_DOT[status])} />}
      {!compact && t(`status.${status}`)}
    </span>
  );
}

const SEV_STYLE: Record<Severity, { cls: string; icon: typeof Info }> = {
  block: { cls: 'bg-[var(--color-error)] text-white', icon: AlertOctagon },
  error: { cls: T('rose'), icon: XCircle },
  warning: { cls: T('amber'), icon: AlertTriangle },
  info: { cls: T('sky'), icon: Info },
};

export const SEVERITY_ORDER: Severity[] = ['block', 'error', 'warning', 'info'];

export function SeverityIcon({ severity, className }: { severity: Severity; className?: string }) {
  const Icon = SEV_STYLE[severity].icon;
  const color = severity === 'block' || severity === 'error' ? 'text-red-600' : severity === 'warning' ? 'text-amber-600' : 'text-sky-600';
  return <Icon className={cn('size-3.5 shrink-0', color, className)} />;
}

export function SeverityBadge({ severity, count, className }: { severity: Severity; count?: number; className?: string }) {
  const t = useT();
  const s = SEV_STYLE[severity];
  const Icon = s.icon;
  return (
    <span className={cn('inline-flex h-[22px] items-center gap-1 rounded-full px-2 text-[12px] font-medium whitespace-nowrap', s.cls, className)}>
      <Icon className="size-3" />
      {count !== undefined ? <span className="tabular">{count}</span> : t(`severity.${severity}`)}
    </span>
  );
}

export function scoreClass(score: number | null | undefined) {
  const tone = scoreTone(score);
  return tone === 'good' ? T('green') : tone === 'mid' ? T('amber') : T('rose');
}

export function scoreTextClass(score: number | null | undefined) {
  const tone = scoreTone(score);
  return tone === 'good' ? 'text-[var(--tone-green-fg)]' : tone === 'mid' ? 'text-[var(--tone-amber-fg)]' : 'text-[var(--tone-rose-fg)]';
}

export function ScoreBadge({ score, className, suffix }: { score: number | null | undefined; className?: string; suffix?: string }) {
  if (score === null || score === undefined) return <span className="text-xs text-muted-foreground">—</span>;
  return (
    <span className={cn('inline-flex h-[22px] min-w-10 items-center justify-center rounded-full px-2 text-[12px] font-semibold tabular', scoreClass(score), className)}>
      {fmtNum(score, score % 1 ? 1 : 0)}
      {suffix}
    </span>
  );
}
