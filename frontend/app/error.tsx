'use client';

import Link from 'next/link';
import { LibraryBig } from 'lucide-react';
import { ErrorCard } from '@/components/common/ErrorFallback';

// Kutilmagan xatolik — Trendora bo'sh holat uslubi: nuqtali fon, markazdagi karta, qayta urinish, bosh sahifa va ma'lumotlarni tiklash.
export default function Error({ error, retry, reset }: { error: Error & { digest?: string }; retry?: () => void; reset?: () => void }) {
  return (
    <div className="dot-grid flex min-h-dvh flex-col bg-[var(--color-subtle)] px-4 py-6 sm:px-8 sm:py-8">
      <Link href="/" className="flex w-fit items-center gap-2.5">
        <span className="brand-grad flex size-9 shrink-0 items-center justify-center rounded-full shadow-[0_2px_6px_-1px_rgb(37_99_235/0.45)]">
          <LibraryBig className="size-[18px]" strokeWidth={2.2} />
        </span>
        <span className="text-[18px] font-semibold tracking-[-0.02em]">AKM Monitoring</span>
      </Link>

      <main className="flex flex-1 items-center justify-center py-10">
        <ErrorCard error={error} onRetry={retry ?? reset} />
      </main>

      <footer className="text-center text-[13px] text-muted-foreground sm:text-left">© 2026 AKM Monitoring. Barcha huquqlar himoyalangan.</footer>
    </div>
  );
}
