'use client';

// Hudud / tashkilot sahifalari uchun Trendora uslubidagi "profil kartasi": yuqorida amallar qatori
// (orqaga + davr/filtr), so'ng yumshoq ko'k muqovali karta — avatar, nom, yorliqlar, meta qatori
// va pastda ikki qavatli ko'rsatkich plitkalari.

import type { ReactNode } from 'react';
import { cn } from '@/lib/utils';
import { TONE, type Tone } from '@/components/common/badges';
import { OrgAvatar } from '@/components/common/visual';

export interface EntityStat {
  label: ReactNode;
  value: ReactNode;
  sub?: ReactNode;
  icon?: ReactNode;
  tone?: Tone;
}

export function EntityHeader({
  name,
  avatarName,
  eyebrow,
  chips,
  meta,
  back,
  actions,
  stats,
  aside,
}: {
  name: ReactNode;
  /** avatar harflari va rangi uchun */
  avatarName: string;
  eyebrow?: ReactNode;
  /** daraja / tur yorliqlari */
  chips?: { label: ReactNode; tone?: Tone; icon?: ReactNode }[];
  /** ikonkali meta qatori (manzil, aholi, telefon…) */
  meta?: { icon: ReactNode; text: ReactNode }[];
  /** amallar qatori chap tomonidagi "orqaga" tugmasi */
  back?: ReactNode;
  /** amallar qatori o'ng tomoni (davr, filtr…) */
  actions?: ReactNode;
  stats?: EntityStat[];
  /** nom qatorining o'ng tomoni (masalan progress halqasi) */
  aside?: ReactNode;
}) {
  return (
    <div className="space-y-4">
      {(back || actions) && (
        <div className="flex flex-wrap items-center gap-2.5">
          <div className="min-w-0">{back}</div>
          {actions && <div className="ml-auto flex flex-wrap items-center gap-2.5">{actions}</div>}
        </div>
      )}
      <section className="fade-in-up min-w-0 overflow-hidden rounded-2xl border bg-card shadow-[var(--shadow-card)]">
        {/* muqova: yumshoq ko'k gradient + nuqtali naqsh */}
        <div className="relative h-20 overflow-hidden border-b bg-[linear-gradient(120deg,var(--color-primary-soft)_0%,color-mix(in_oklab,var(--color-primary-soft),var(--card)_55%)_60%,var(--color-subtle)_100%)] md:h-24">
          <div className="dot-grid absolute inset-0 opacity-60 [mask-image:linear-gradient(90deg,transparent,black_70%)]" />
        </div>
        <div className="px-5 pb-5 md:px-6">
          <div className="-mt-9 flex items-end justify-between gap-4 md:-mt-10">
            <span className="relative w-fit rounded-full bg-card p-1 shadow-[var(--shadow-xs)]">
              <OrgAvatar name={avatarName} size="lg" className="size-[68px] text-lg md:size-[76px] md:text-xl" />
            </span>
            {aside && <div className="hidden shrink-0 translate-y-2 sm:block">{aside}</div>}
          </div>
          <div className="mt-3 min-w-0">
            <h1 className="text-[20px] leading-tight font-semibold tracking-[-0.02em] break-words md:text-[22px]">{name}</h1>
            {(eyebrow || (chips && chips.length > 0)) && (
              <div className="mt-2 flex flex-wrap items-center gap-1.5">
                {chips?.map((c, i) => (
                  <span key={i} className={cn('inline-flex h-[22px] items-center gap-1 rounded-full px-2 text-[12px] font-medium whitespace-nowrap [&_svg]:size-3', TONE[c.tone ?? 'slate'])}>
                    {c.icon}
                    {c.label}
                  </span>
                ))}
                {eyebrow && <span className="ml-1 text-[12.5px] text-[var(--color-text-faint)]">{eyebrow}</span>}
              </div>
            )}
            {meta && meta.length > 0 && (
              <div className="mt-3 flex flex-wrap gap-x-5 gap-y-1.5 text-[13px] text-muted-foreground">
                {meta.map((m, i) => (
                  <span key={i} className="inline-flex min-w-0 items-center gap-1.5 [&_svg]:size-3.5 [&_svg]:shrink-0 [&_svg]:text-[var(--color-text-faint)]">
                    {m.icon}
                    <span className="min-w-0 break-words">{m.text}</span>
                  </span>
                ))}
              </div>
            )}
          </div>
        </div>
        {stats && stats.length > 0 && (
          <div className="grid grid-cols-2 border-t bg-[var(--color-subtle)] lg:grid-cols-4">
            {stats.map((s, i) => (
              <div
                key={i}
                className={cn(
                  'flex min-w-0 flex-col px-5 py-4',
                  // ichki ajratuvchi chiziqlar: mobil 2×2, katta ekranda 4 ustun
                  i % 2 === 1 && 'border-l',
                  i >= 2 && 'border-t lg:border-t-0',
                  i === 2 && 'lg:border-l',
                )}
              >
                <div className="flex items-center gap-2">
                  {s.icon && <span className={cn('flex size-6 shrink-0 items-center justify-center rounded-md [&_svg]:size-3.5', TONE[s.tone ?? 'slate'])}>{s.icon}</span>}
                  {/* tor ustunda (1024) yorliq kesilmasin — ikki qatorga o'tadi */}
                  <span className="mono-label line-clamp-2 leading-[1.3]">{s.label}</span>
                </div>
                {/* qiymatlar bir chiziqda turadi — yorliq ikki qatorga o'tsa ham */}
                <div className="mt-auto pt-2">
                  <div className="text-[22px] leading-none font-semibold tracking-[-0.02em] tabular">{s.value}</div>
                  {s.sub && <div className="mt-1.5 truncate text-[12.5px] text-muted-foreground">{s.sub}</div>}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
