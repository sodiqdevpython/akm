'use client';

import type { ReactNode } from 'react';
import Link from 'next/link';
import { ArrowDown, ArrowUp, ChevronRight, Info, Minus } from 'lucide-react';
import { cn } from '@/lib/utils';
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover';
import type { Tone } from './badges';
import { Bar } from './visual';
import { fmtNum } from '@/lib/format';

/** Kichik trend chizig'i (KPI kartasi uchun) */
function Sparkline({ data, tone }: { data: number[]; tone: Tone }) {
  if (data.length < 2) return null;
  const w = 88;
  const h = 28;
  const min = Math.min(...data);
  const max = Math.max(...data);
  const span = max - min || 1;
  const pts = data.map((v, i) => [(i / (data.length - 1)) * w, h - 3 - ((v - min) / span) * (h - 6)] as const);
  const d = pts.map((p, i) => `${i ? 'L' : 'M'}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join('');
  // trend chizig'i — neytral seriya ranglari, qorong'i rejimga moslashadi. Qizil ishlatilmaydi: o'sish/pasayish
  // bahosi yonidagi o'zgarish pill'ida (yashil/qizil), chiziq esa faqat shaklni ko'rsatadi.
  const color = tone === 'green' ? 'var(--series-4)' : tone === 'amber' ? 'var(--series-3)' : tone === 'violet' ? 'var(--series-1)' : 'var(--series-2)';
  return (
    <svg width={w} height={h} className="shrink-0 overflow-visible" aria-hidden>
      <path d={`${d}L${w},${h}L0,${h}Z`} style={{ fill: color }} opacity={0.12} />
      <path d={d} fill="none" style={{ stroke: color }} strokeWidth={1.75} strokeLinecap="round" strokeLinejoin="round" />
      <circle cx={pts[pts.length - 1][0]} cy={pts[pts.length - 1][1]} r={2.5} style={{ fill: color }} />
    </svg>
  );
}

/** KPI karta (Trendora, ikki qavatli): ichki oq karta — yorliq va raqam; tashqi — o'zgarish pill va izoh */
export function KpiCard({
  label,
  value,
  sub,
  delta,
  deltaUnit = '%',
  deltaGoodWhenUp = true,
  icon,
  accent = 'slate',
  info,
  onClick,
  href,
  progress,
  spark,
  tone,
  className,
}: {
  label: string;
  value: ReactNode;
  sub?: ReactNode;
  /** o'zgarish qiymati (birligi — deltaUnit): +3.2 */
  delta?: number | null;
  /** o'zgarish birligi: '%' — nisbiy (standart), 'p.p.' — foiz punkti, 'ball' — ball, yoki istalgan qo'shimcha */
  deltaUnit?: '%' | 'p.p.' | 'ball' | (string & {});
  deltaGoodWhenUp?: boolean;
  icon?: ReactNode;
  accent?: Tone;
  info?: ReactNode;
  onClick?: () => void;
  /** bosilganda o'tadigan sahifa */
  href?: string;
  /** 0..1 — pastki progress chiziq */
  progress?: number | null;
  /** trend qiymatlari (eski → yangi) */
  spark?: number[];
  tone?: 'default' | 'warn' | 'bad' | 'good';
  className?: string;
}) {
  const hasDelta = delta !== null && delta !== undefined;
  const good = hasDelta && (deltaGoodWhenUp ? delta > 0 : delta < 0);
  const flat = hasDelta && Math.abs(delta) < 0.05;
  const interactive = Boolean(onClick || href);
  const body = (
    <>
      {/* ichki karta: yorliq, raqam, trend */}
      <div
        className={cn(
          'rounded-xl border bg-card px-4 py-3.5 shadow-[var(--shadow-xs)]',
          tone === 'warn' && 'border-[color-mix(in_oklab,var(--status-mid),transparent_45%)]',
          tone === 'bad' && 'border-[color-mix(in_oklab,var(--status-bad),transparent_55%)]',
        )}
      >
        <div className="flex items-start justify-between gap-2">
          <span className="flex min-w-0 items-start gap-1.5">
            {icon && <span className={cn('mt-px shrink-0 text-[var(--color-text-faint)] max-[440px]:hidden [&_svg]:size-3.5', tone === 'bad' && 'text-[var(--status-bad)]', tone === 'warn' && 'text-[var(--status-mid)]')}>{icon}</span>}
            <span className="mono-label line-clamp-2 leading-[1.35] [overflow-wrap:anywhere] max-[440px]:text-[10.5px] max-[440px]:tracking-normal sm:line-clamp-1">{label}</span>
          </span>
          {info ? (
            <Popover>
              <PopoverTrigger asChild>
                <button onClick={(e) => e.stopPropagation()} aria-label="Formula" className="shrink-0 rounded-full text-[var(--color-text-faint)] transition hover:text-foreground">
                  <Info className="size-4" />
                </button>
              </PopoverTrigger>
              <PopoverContent className="w-72 text-xs">{info}</PopoverContent>
            </Popover>
          ) : interactive ? (
            <ChevronRight className="size-4 shrink-0 text-[var(--color-text-faint)] transition group-hover:translate-x-0.5 group-hover:text-foreground" />
          ) : null}
        </div>
        <div className="mt-1.5 flex items-end justify-between gap-2">
          <span className="min-w-0 truncate text-[22px] leading-[1.15] font-semibold tracking-[-0.02em] tabular sm:text-[24px]">{value}</span>
          {spark && (
            <span className="hidden min-[440px]:block">
              <Sparkline data={spark} tone={accent} />
            </span>
          )}
        </div>
        {progress !== undefined && progress !== null && <Bar value={progress} className="mt-3" tone={accent === 'rose' ? 'bad' : accent === 'amber' ? 'mid' : accent === 'green' ? 'good' : 'primary'} />}
      </div>
      {/* tashqi karta pastki qismi: o'zgarish va izoh */}
      {hasDelta || sub ? (
        <div className="flex min-w-0 items-center gap-x-2 gap-y-1 px-2.5 pt-2.5 pb-1.5 text-[13px] max-[440px]:flex-wrap">
          {hasDelta && (
            <span
              className={cn(
                'inline-flex h-[22px] shrink-0 items-center gap-1 rounded-full border px-1.5 text-[12px] font-semibold tabular',
                flat ? 'border-input bg-card text-muted-foreground' : good ? 'border-[color-mix(in_oklab,var(--tone-green-fg),transparent_78%)] bg-[var(--tone-green-bg)] text-[var(--tone-green-fg)]' : 'border-[color-mix(in_oklab,var(--tone-rose-fg),transparent_78%)] bg-[var(--tone-rose-bg)] text-[var(--tone-rose-fg)]',
              )}
            >
              {flat ? <Minus className="size-3" /> : delta > 0 ? <ArrowUp className="size-3" strokeWidth={2.5} /> : <ArrowDown className="size-3" strokeWidth={2.5} />}
              {fmtNum(Math.abs(delta), 1)}
              {deltaUnit === '%' ? '%' : deltaUnit === 'p.p.' ? ' f.p.' : ` ${deltaUnit}`}
            </span>
          )}
          {/* tor kartada (telefon, 2 ustun) izoh alohida qatorga o'tadi — kesilib qolmaydi */}
          {sub && <span className="min-w-0 truncate text-muted-foreground max-[440px]:line-clamp-2 max-[440px]:basis-full max-[440px]:text-[12px] max-[440px]:whitespace-normal">{sub}</span>}
        </div>
      ) : null}
    </>
  );
  const cls = cn(
    'group relative block min-w-0 rounded-2xl border bg-[var(--color-subtle)] p-1 text-left shadow-[var(--shadow-card)]',
    interactive && 'card-interactive cursor-pointer',
    className,
  );
  if (href)
    return (
      <Link href={href} className={cls}>
        {body}
      </Link>
    );
  return (
    <div onClick={onClick} className={cls}>
      {body}
    </div>
  );
}
