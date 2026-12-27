'use client';

// Tashkilotlar bo'limining umumiy qismlari: yo'l (breadcrumb), «To'liq ekran», holat belgisi.

import { Fragment, useEffect, type ReactNode } from 'react';
import Link from 'next/link';
import { ChevronRight, Maximize2, Minimize2 } from 'lucide-react';
import { create } from 'zustand';
import type { Organization } from '@/types';
import { cn } from '@/lib/utils';
import { TONE } from '@/components/common/badges';
import { Button } from '@/components/ui/button';

export const LEVEL_LABEL: Record<Organization['level'], string> = { national: 'Respublika', region: 'Viloyat', district: 'Tuman (shahar)' };

export function OrgStatusPill({ status }: { status: Organization['status'] }) {
  return (
    <span className={cn('inline-flex h-[22px] items-center gap-1.5 rounded-full px-2 text-[12px] font-medium whitespace-nowrap', status === 'active' ? TONE.green : TONE.slate)}>
      <span className={cn('size-1.5 rounded-full', status === 'active' ? 'bg-[#2bb596]' : 'bg-[#a4acb9]')} /> {status === 'active' ? 'Faol' : 'Arxivda'}
    </span>
  );
}

export function Chip({ children, className }: { children: ReactNode; className?: string }) {
  return <span className={cn('inline-flex h-[26px] items-center gap-1.5 rounded-full border bg-card px-2.5 text-[13px] font-medium text-muted-foreground', className)}>{children}</span>;
}

/** Sigla — AKMning logini */
export function Sigla({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <span title="Sigla — AKM logini" className={cn('inline-flex h-[24px] shrink-0 items-center rounded-md bg-[var(--color-primary-soft)] px-2 font-mono text-[12.5px] font-semibold text-[var(--color-primary-hex)]', className)}>
      {children}
    </span>
  );
}

export interface Crumb {
  label: string;
  href?: string;
}

export function Crumbs({ items }: { items: Crumb[] }) {
  return (
    <nav aria-label="Joylashuv">
      <ol className="flex flex-wrap items-center gap-x-1.5 gap-y-1 text-[14px]">
        {items.map((c, i) => (
          <Fragment key={i}>
            {i > 0 && (
              <li aria-hidden className="text-[var(--color-text-faint)]">
                <ChevronRight className="size-3.5" />
              </li>
            )}
            <li aria-current={c.href ? undefined : 'page'}>
              {c.href ? (
                <Link href={c.href} className="rounded-md text-muted-foreground transition hover:text-[var(--color-primary-hex)] focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none">
                  {c.label}
                </Link>
              ) : (
                <span className="font-medium">{c.label}</span>
              )}
            </li>
          </Fragment>
        ))}
      </ol>
    </nav>
  );
}

const useFocusMode = create<{ on: boolean }>(() => ({ on: false }));

/**
 * «To'liq ekran» holati — bo'limda bir marta chaqiriladi (OrgRegistry): viloyatdan tumanga, tumandan AKMga o'tilganda
 * saqlanib qoladi, bo'limdan chiqilganda o'chadi. Menyu va yuqori panel yashirinadi (globals.css, `html[data-focus]`).
 */
export function useFocusModeEffect() {
  const on = useFocusMode((s) => s.on);
  useEffect(() => {
    if (!on) return;
    const root = document.documentElement;
    root.dataset.focus = '1';
    // Esc bilan to'liq ekrandan chiqilsa — menyu ham qaytadi
    const onChange = () => !document.fullscreenElement && useFocusMode.setState({ on: false });
    document.addEventListener('fullscreenchange', onChange);
    return () => {
      document.removeEventListener('fullscreenchange', onChange);
      delete root.dataset.focus;
      if (document.fullscreenElement) void document.exitFullscreen().catch(() => undefined);
    };
  }, [on]);
  useEffect(() => () => useFocusMode.setState({ on: false }), []);
}

/** `exitOnly` — faqat to'liq ekranda ko'rinadi (pasport bo'lmagan sahifalarda chiqish tugmasi) */
export function FullscreenButton({ exitOnly }: { exitOnly?: boolean }) {
  const on = useFocusMode((s) => s.on);
  if (exitOnly && !on) return null;
  const toggle = () => {
    // to'liq ekranni brauzer taqiqlasa ham (masalan, ichki oynada) menyu va panel yashirinadi
    if (!on) void document.documentElement.requestFullscreen?.().catch(() => undefined);
    useFocusMode.setState({ on: !on });
  };
  return (
    <Button variant="outline" onClick={toggle} aria-pressed={on} aria-label={on ? "To'liq ekrandan chiqish" : "To'liq ekran"} className="max-md:hidden">
      {on ? <Minimize2 /> : <Maximize2 />} <span className="max-xl:hidden">{on ? 'Kichraytirish' : "To'liq ekran"}</span>
    </Button>
  );
}
