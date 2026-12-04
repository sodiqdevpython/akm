'use client';

import { useEffect } from 'react';
import './globals.css';
import { ErrorCard } from '@/components/common/ErrorFallback';

// Ildiz layout'idagi xatoliklar uchun — o'z <html>/<body>'ini chizadi (layout, Providers va shriftlar bu yerda yo'q).
// Mavzu saqlangan sessiyadan qo'llanadi.
export default function GlobalError({ error, retry, reset }: { error: Error & { digest?: string }; retry?: () => void; reset?: () => void }) {
  useEffect(() => {
    try {
      const s = JSON.parse(localStorage.getItem('akm-monitoring-session') || 'null');
      document.documentElement.classList.toggle('dark', s?.state?.theme === 'dark');
    } catch {
      /* saqlangan sessiya o'qilmadi — yorug' mavzu */
    }
  }, []);
  return (
    <html lang="uz" suppressHydrationWarning>
      <head>
        <title>Xatolik · AKM Monitoring</title>
      </head>
      <body className="min-h-dvh bg-background font-sans text-foreground antialiased">
        <main className="dot-grid flex min-h-dvh items-center justify-center bg-[var(--color-subtle)] px-4 py-10">
          <ErrorCard error={error} onRetry={retry ?? reset} />
        </main>
      </body>
    </html>
  );
}
