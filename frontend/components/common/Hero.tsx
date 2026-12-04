'use client';

// Sahifa kirish bloki (Trendora): sarlavha, izoh, amallar o'ngda va pastda ikki qavatli KPI kartalar.
// Eski "hero banner" API bilan mos.

import type { ReactNode } from 'react';
import { cn } from '@/lib/utils';

export function PageHero({
  eyebrow,
  title,
  description,
  actions,
  stats,
  className,
}: {
  /** sarlavha ustidagi kichik yozuv (masalan sana yoki rol) */
  eyebrow?: ReactNode;
  title: ReactNode;
  description?: ReactNode;
  /** asosiy tugmalar */
  actions?: ReactNode;
  /** eski API — yangi uslubda ko'rsatilmaydi (ma'lumot stats/description'da takrorlanadi) */
  aside?: ReactNode;
  /** KPI kartalar */
  stats?: { label: ReactNode; value: ReactNode; sub?: ReactNode; icon?: ReactNode }[];
  className?: string;
}) {
  return (
    <section className={cn('fade-in-up space-y-5', className)}>
      <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
        <div className="min-w-0 max-w-3xl">
          {eyebrow && <div className="mono-label mb-1">{eyebrow}</div>}
          <h1 className="text-[20px] leading-tight font-semibold tracking-[-0.02em] md:text-[22px]">{title}</h1>
          {description && <div className="mt-1 text-[14px] text-muted-foreground [&_.text-white]:font-semibold [&_.text-white]:text-foreground">{description}</div>}
        </div>
        {actions && <div className="flex shrink-0 flex-wrap items-center gap-2.5">{actions}</div>}
      </div>
      {stats && stats.length > 0 && (
        <div className={cn('grid gap-4', stats.length >= 4 ? 'grid-cols-2 xl:grid-cols-4' : stats.length === 3 ? 'grid-cols-1 sm:grid-cols-3' : 'grid-cols-2')}>
          {stats.map((s, i) => (
            <div key={i} className="min-w-0 rounded-2xl border bg-[var(--color-subtle)] p-1 shadow-[var(--shadow-card)]">
              <div className="rounded-xl border bg-card px-4 py-3.5 shadow-[var(--shadow-xs)]">
                <div className="flex items-center justify-between gap-2">
                  <span className="mono-label truncate">{s.label}</span>
                  {s.icon && <span className="text-[var(--color-text-faint)] [&_svg]:size-4">{s.icon}</span>}
                </div>
                <div className="mt-1.5 text-[24px] leading-tight font-semibold tracking-[-0.02em] tabular">{s.value}</div>
              </div>
              {s.sub && <div className="truncate px-3 pt-2 pb-1.5 text-[13px] text-muted-foreground">{s.sub}</div>}
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

/** Kirish blokidagi tugma uslublari (eski API) */
export const heroButton = {
  primary: '',
  ghost: 'border border-input bg-card text-foreground shadow-[var(--shadow-xs)] hover:bg-secondary',
};
