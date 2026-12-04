import Link from 'next/link';
import { ArrowLeft, FileQuestion, LayoutDashboard, LibraryBig } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { IconHalo } from '@/components/common/states';

// 404 — Trendora bo'sh holat uslubi: nuqtali fon, markazdagi oq karta, ko'k halqali ikonka.
export default function NotFound() {
  return (
    <div className="dot-grid flex min-h-dvh flex-col bg-[var(--color-subtle)] px-4 py-6 sm:px-8 sm:py-8">
      <Link href="/" className="flex w-fit items-center gap-2.5">
        <span className="brand-grad flex size-9 shrink-0 items-center justify-center rounded-full shadow-[0_2px_6px_-1px_rgb(37_99_235/0.45)]">
          <LibraryBig className="size-[18px]" strokeWidth={2.2} />
        </span>
        <span className="text-[18px] font-semibold tracking-[-0.02em]">AKM Monitoring</span>
      </Link>

      <main className="flex flex-1 items-center justify-center py-10">
        <div className="fade-in-up w-full max-w-[480px] rounded-2xl border bg-card p-6 text-center shadow-[var(--shadow-pop)] sm:p-8">
          <IconHalo size="lg" className="mx-auto">
            <FileQuestion />
          </IconHalo>
          <span className="mt-5 inline-flex h-[22px] items-center rounded-full bg-[var(--color-primary-soft)] px-2.5 text-[12px] font-medium text-[var(--color-primary-hex)]">Xato 404</span>
          <h1 className="mt-3 text-[24px] leading-tight font-semibold tracking-[-0.02em]">Sahifa topilmadi</h1>
          <p className="mx-auto mt-2 max-w-sm text-[15px] text-muted-foreground">
            Siz izlagan sahifa ko&apos;chirilgan, o&apos;chirilgan yoki manzil noto&apos;g&apos;ri kiritilgan bo&apos;lishi mumkin.
          </p>
          <div className="mt-7 grid gap-3 sm:grid-cols-2">
            <Button asChild variant="outline" className="h-11 rounded-[12px]">
              <Link href="/login">
                <ArrowLeft /> Kirish sahifasi
              </Link>
            </Button>
            <Button asChild className="h-11 rounded-[12px]">
              <Link href="/">
                <LayoutDashboard /> Bosh sahifaga qaytish
              </Link>
            </Button>
          </div>
        </div>
      </main>

      <footer className="text-center text-[13px] text-muted-foreground sm:text-left">© 2026 AKM Monitoring. Barcha huquqlar himoyalangan.</footer>
    </div>
  );
}
