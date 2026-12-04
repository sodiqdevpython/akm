'use client';

// Umumiy vizual komponentlar: progress halqasi, "keyingi qadamlar" ro'yxati, callout, tashkilot avatari,
// mini progress chiziq, bo'lim ikonkasi.

import type { ReactNode } from 'react';
import Link from 'next/link';
import { AlertTriangle, CheckCircle2, ChevronRight, Info, Lightbulb, XCircle } from 'lucide-react';
import { cn } from '@/lib/utils';
import { TONE, type Tone } from './badges';

/* ───────────── progress halqasi ───────────── */

export function ProgressRing({
  value,
  size = 88,
  stroke = 8,
  label,
  sub,
  tone = 'auto',
  onDark,
  className,
}: {
  /** 0..1 */
  value: number;
  size?: number;
  stroke?: number;
  label?: ReactNode;
  sub?: ReactNode;
  tone?: 'auto' | 'primary' | 'good' | 'mid' | 'bad';
  /** hero ichida (oq trek) */
  onDark?: boolean;
  className?: string;
}) {
  const v = Math.max(0, Math.min(1, value));
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;
  const t = tone === 'auto' ? (v >= 0.9 ? 'good' : v >= 0.6 ? 'mid' : 'bad') : tone;
  // onDark — eski API (navy banner); yangi yorug' uslubda oddiy ranglar ishlatiladi
  void onDark;
  const color = t === 'good' ? 'var(--status-good)' : t === 'mid' ? 'var(--status-mid)' : t === 'bad' ? 'var(--status-bad)' : 'var(--brand)';
  return (
    <div className={cn('relative inline-flex items-center justify-center', className)} style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="var(--chart-grid)" strokeWidth={stroke} />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          fill="none"
          stroke={color}
          strokeWidth={stroke}
          strokeLinecap="round"
          strokeDasharray={c}
          strokeDashoffset={c * (1 - v)}
          style={{ transition: 'stroke-dashoffset 0.6s ease' }}
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center text-center leading-none">
        <span className="text-lg font-semibold tracking-[-0.02em] tabular" style={{ fontSize: Math.max(14, size * 0.22) }}>
          {label ?? `${Math.round(v * 100)}%`}
        </span>
        {sub && <span className="mt-1 text-[10.5px] text-muted-foreground">{sub}</span>}
      </div>
    </div>
  );
}

/* ───────────── mini progress chiziq ───────────── */

export function Bar({ value, tone = 'primary', className }: { value: number; tone?: 'primary' | 'good' | 'mid' | 'bad' | 'auto' | 'violet' | 'yellow' | 'teal' | 'pink' | 'muted' | 'none'; className?: string }) {
  const v = Math.max(0, Math.min(1, value));
  const t = tone === 'auto' ? (v >= 0.9 ? 'good' : v >= 0.6 ? 'mid' : 'bad') : tone;
  return (
    <div className={cn('h-2 w-full overflow-hidden rounded-full bg-[var(--chart-grid)]', className)}>
      <div
        className={cn('h-full rounded-full transition-[width] duration-500', t === 'good' || t === 'teal' ? 'bg-[var(--series-4)]' : t === 'mid' || t === 'yellow' ? 'bg-[var(--series-3)]' : t === 'bad' ? 'bg-[var(--status-bad)]' : t === 'violet' ? 'bg-[var(--series-1)]' : t === 'none' ? 'bg-[var(--status-none)]' : t === 'muted' ? 'bg-[var(--color-text-faint)]' : 'bg-[var(--brand)]')}
        style={{ width: `${v * 100}%` }}
      />
    </div>
  );
}

/* ───────────── keyingi qadamlar ───────────── */

export interface StepItem {
  key: string;
  title: ReactNode;
  description?: ReactNode;
  icon: ReactNode;
  tone?: Tone;
  href?: string;
  onClick?: () => void;
  /** o'ngdagi yorliq (masalan "2 kun") */
  meta?: ReactNode;
  done?: boolean;
}

/** "Nima qilish kerak" — eng muhim amallar ro'yxati (ustuvorlik tartibida) */
export function NextSteps({ items, empty, className }: { items: StepItem[]; empty?: ReactNode; className?: string }) {
  if (!items.length)
    return (
      <div className={cn('flex items-center gap-3 rounded-xl border border-[color-mix(in_oklab,var(--tone-green-fg),transparent_80%)] bg-[var(--tone-green-bg)] px-4 py-3 text-sm text-[var(--tone-green-fg)]', className)}>
        <CheckCircle2 className="size-5 shrink-0" />
        {empty ?? 'Hozircha bajariladigan ish yo\'q — hammasi joyida.'}
      </div>
    );
  return (
    <ul className={cn('space-y-2', className)}>
      {items.map((it) => {
        const body = (
          <>
            <span className={cn('flex size-9 shrink-0 items-center justify-center rounded-[10px] [&_svg]:size-[18px]', it.done ? TONE.green : TONE[it.tone ?? 'blue'])}>
              {it.done ? <CheckCircle2 /> : it.icon}
            </span>
            <span className="min-w-0 flex-1">
              <span className={cn('block text-[14px] font-medium', it.done && 'text-muted-foreground line-through')}>{it.title}</span>
              {it.description && <span className="block truncate text-xs text-muted-foreground">{it.description}</span>}
            </span>
            {it.meta && <span className="shrink-0 text-xs font-medium text-muted-foreground">{it.meta}</span>}
            {(it.href || it.onClick) && <ChevronRight className="size-4 shrink-0 text-muted-foreground transition group-hover:translate-x-0.5 group-hover:text-foreground" />}
          </>
        );
        const cls = 'group flex items-center gap-3 rounded-xl border bg-card px-3 py-2.5 shadow-[var(--shadow-xs)] card-interactive';
        return (
          <li key={it.key}>
            {it.href ? (
              <Link href={it.href} className={cls}>
                {body}
              </Link>
            ) : it.onClick ? (
              <button type="button" onClick={it.onClick} className={cn(cls, 'w-full text-left')}>
                {body}
              </button>
            ) : (
              <div className={cls}>{body}</div>
            )}
          </li>
        );
      })}
    </ul>
  );
}

/* ───────────── callout ───────────── */

const CALLOUT = {
  info: { cls: 'border-[color-mix(in_oklab,var(--tone-blue-fg),transparent_80%)] bg-[var(--tone-blue-bg)] text-[var(--tone-blue-fg)]', icon: Info },
  tip: { cls: 'border-[color-mix(in_oklab,var(--tone-violet-fg),transparent_80%)] bg-[var(--tone-violet-bg)] text-[var(--tone-violet-fg)]', icon: Lightbulb },
  warning: { cls: 'border-[color-mix(in_oklab,var(--tone-amber-fg),transparent_75%)] bg-[var(--tone-amber-bg)] text-[var(--tone-amber-fg)]', icon: AlertTriangle },
  danger: { cls: 'border-[color-mix(in_oklab,var(--tone-rose-fg),transparent_78%)] bg-[var(--tone-rose-bg)] text-[var(--tone-rose-fg)]', icon: XCircle },
  success: { cls: 'border-[color-mix(in_oklab,var(--tone-green-fg),transparent_78%)] bg-[var(--tone-green-bg)] text-[var(--tone-green-fg)]', icon: CheckCircle2 },
} as const;

/** Izohli xabar bloki: sarlavha, matn va amal */
export function Callout({
  tone = 'info',
  title,
  children,
  action,
  icon,
  className,
}: {
  tone?: keyof typeof CALLOUT;
  title?: ReactNode;
  children?: ReactNode;
  action?: ReactNode;
  icon?: ReactNode;
  className?: string;
}) {
  const c = CALLOUT[tone];
  const Icon = c.icon;
  return (
    <div className={cn('flex flex-col gap-3 rounded-xl border px-4 py-3 sm:flex-row sm:items-center', c.cls, className)}>
      <span className="flex items-start gap-3 sm:flex-1">
        <span className="mt-0.5 shrink-0 [&_svg]:size-[18px]">{icon ?? <Icon />}</span>
        <span className="min-w-0 flex-1">
          {title && <span className="block text-sm font-semibold">{title}</span>}
          {children && <span className="block text-[13px]">{children}</span>}
        </span>
      </span>
      {action && <span className="shrink-0">{action}</span>}
    </div>
  );
}

/* ───────────── tashkilot avatari ───────────── */

// holat ranglari (qizil — xato, sariq — ogohlantirish) avatarlarda ishlatilmaydi: tasodifiy kutubxona "xatoda" ko'rinmasin
const AVATAR_TONES: Tone[] = ['blue', 'violet', 'sky', 'green', 'slate'];

/** Tashkilot / foydalanuvchi uchun bosh harfli avatar (rang — nomdan barqaror) */
export function OrgAvatar({ name, size = 'md', className }: { name: string; size?: 'sm' | 'md' | 'lg'; className?: string }) {
  const words = name.replace(/["«»]/g, '').split(/\s+/).filter(Boolean);
  const letters = (words[0]?.[0] ?? '?') + (words[1]?.[0] ?? '');
  let h = 0;
  for (let i = 0; i < name.length; i++) h = (h * 31 + name.charCodeAt(i)) | 0;
  const tone = AVATAR_TONES[Math.abs(h) % AVATAR_TONES.length];
  return (
    <span
      className={cn(
        'inline-flex shrink-0 items-center justify-center rounded-full font-semibold uppercase',
        size === 'sm' ? 'size-7 text-[10.5px]' : size === 'lg' ? 'size-12 text-base' : 'size-9 text-xs',
        TONE[tone],
        className,
      )}
      aria-hidden
    >
      {letters}
    </span>
  );
}

/* ───────────── ikonka plitka ───────────── */

export function IconTile({ icon, tone = 'blue', size = 'md', className }: { icon: ReactNode; tone?: Tone; size?: 'sm' | 'md' | 'lg'; className?: string }) {
  return (
    <span
      className={cn(
        'inline-flex shrink-0 items-center justify-center rounded-lg',
        size === 'sm' ? 'size-7 [&_svg]:size-3.5' : size === 'lg' ? 'size-11 rounded-xl [&_svg]:size-5' : 'size-9 [&_svg]:size-[18px]',
        TONE[tone],
        className,
      )}
    >
      {icon}
    </span>
  );
}
