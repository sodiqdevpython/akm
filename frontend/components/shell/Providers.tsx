'use client';

import { useEffect, type ReactNode } from 'react';
import { TooltipProvider } from '@/components/ui/tooltip';
import { Toaster } from '@/components/ui/sonner';
import '@/services/store';
import { useSession } from '@/services/session';
import { remindersTick, startApp } from '@/services/sync';
import { activeLang } from '@/lib/i18n';

export function Providers({ children }: { children: ReactNode }) {
  const theme = useSession((s) => s.theme);
  const lang = activeLang(useSession((s) => s.lang));
  const hydrated = useSession((s) => s.hydrated);

  useEffect(() => {
    // tiklash/yuklash faqat mijozda (SSR bilan nomuvofiqlik bo'lmasligi uchun): sessiya sozlamalari, backendni aniqlash,
    // ma'lumotlar (lokal rejim — localStorage, server rejimi — /api/sync) — services/sync.ts
    void startApp();
    // muddat eslatmalari vaqt o'tishi bilan ham paydo bo'ladi
    const id = setInterval(() => remindersTick(), 10 * 60_000);
    return () => clearInterval(id);
  }, []);

  useEffect(() => {
    // rehydrate'dan oldin store'da standart 'light' turadi — layout'dagi skript qo'ygan .dark'ni olib tashlamaslik uchun kutamiz
    if (!hydrated) return;
    document.documentElement.classList.toggle('dark', theme === 'dark');
  }, [theme, hydrated]);

  useEffect(() => {
    document.documentElement.lang = lang === 'ru' ? 'ru' : lang === 'uz-Cyrl' ? 'uz-Cyrl' : 'uz';
  }, [lang]);

  return (
    <TooltipProvider delayDuration={250}>
      {children}
      {/* pastda, markazda: sahifa sarlavhasi va yuqori panel tugmalari yopilmaydi; ish maydoni ekranlarida (pastki amallar
          paneli bor) — globals.css'dagi qoida xabarni panel ustiga ko'taradi */}
      <Toaster position="bottom-center" offset={{ bottom: 24 }} mobileOffset={{ bottom: 16 }} closeButton />
    </TooltipProvider>
  );
}
