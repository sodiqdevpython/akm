'use client';

// Xatolik chegaralari (error.tsx) uchun umumiy karta: qayta urinish, bosh sahifa va demo ma'lumotlarini tiklash.
// Xatolik matni ko'zga tashlanmaydi — faqat yig'iladigan "Texnik tafsilot" ichida.

import { useEffect } from 'react';
import Link from 'next/link';
import { DatabaseBackup, LayoutDashboard, RefreshCw, ServerCrash } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { IconHalo } from './states';
import { resetDemoData } from '@/services/store';
import { cn } from '@/lib/utils';

export function ErrorCard({
  error,
  onRetry,
  homeHref = '/',
  className,
  headingLevel = 1,
}: {
  error: Error & { digest?: string };
  onRetry?: () => void;
  homeHref?: string;
  className?: string;
  headingLevel?: 1 | 2;
}) {
  useEffect(() => {
    console.error(error);
  }, [error]);
  const H = headingLevel === 1 ? 'h1' : 'h2';
  return (
    <div role="alert" className={cn('fade-in-up w-full max-w-[520px] rounded-2xl border bg-card p-6 text-center shadow-[var(--shadow-pop)] sm:p-8', className)}>
      <IconHalo size="lg" className="mx-auto">
        <ServerCrash />
      </IconHalo>
      <H className="mt-5 text-[24px] leading-tight font-semibold tracking-[-0.02em]">Sahifani ko&apos;rsatib bo&apos;lmadi</H>
      <p className="mx-auto mt-2 max-w-sm text-[15px] text-muted-foreground">
        Kutilmagan xatolik yuz berdi. Qayta urinib ko&apos;ring. Muammo takrorlansa — demo ma&apos;lumotlarini tiklang yoki administratorga murojaat qiling.
      </p>
      <div className="mt-7 grid gap-3 sm:grid-cols-2">
        <Button asChild variant="outline" className="h-11 rounded-[12px]">
          <Link href={homeHref}>
            <LayoutDashboard /> Bosh sahifa
          </Link>
        </Button>
        <Button className="h-11 rounded-[12px]" onClick={() => (onRetry ? onRetry() : window.location.reload())}>
          <RefreshCw /> Qayta urinish
        </Button>
      </div>
      <Button
        variant="ghost"
        className="mt-3 h-10 w-full rounded-[12px] text-muted-foreground"
        onClick={() => {
          if (window.confirm("Barcha demo ma'lumotlari boshlang'ich holatga qaytariladi va qayta kirish so'raladi. Davom etasizmi?")) resetDemoData();
        }}
      >
        <DatabaseBackup /> Ma&apos;lumotlarni tiklash
      </Button>
      {(error.message || error.digest) && (
        <details className="mt-4 rounded-[12px] border bg-secondary px-3.5 py-2.5 text-left">
          <summary className="cursor-pointer text-[13px] font-medium text-muted-foreground">Texnik tafsilot</summary>
          {error.message && <div className="mt-1.5 font-mono text-[12px] break-words text-muted-foreground">{error.message}</div>}
          {error.digest && <div className="mt-1 font-mono text-[11px] text-[var(--color-text-faint)]">Kod: {error.digest}</div>}
        </details>
      )}
    </div>
  );
}

/** Rol bo'limi ichidagi xatolik (qobiq — sidebar va yuqori panel — saqlanib qoladi) */
export function SectionError({ error, retry, reset, homeHref }: { error: Error & { digest?: string }; retry?: () => void; reset?: () => void; homeHref: string }) {
  return (
    <div className="flex min-h-[60vh] items-center justify-center py-8">
      <ErrorCard error={error} onRetry={retry ?? reset} homeHref={homeHref} />
    </div>
  );
}
