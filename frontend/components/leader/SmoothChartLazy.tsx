'use client';

// recharts og'ir kutubxona — SmoothChart'ni alohida bo'lak (chunk) sifatida, sahifa chizilgandan keyin yuklaymiz.
// Faqat recharts'ni boshqa joyda ishlatmaydigan sahifalar uchun (aks holda foyda yo'q).

import dynamic from 'next/dynamic';
import type { SmoothChart as SmoothChartType } from './SmoothChart';

export const SmoothChart = dynamic(() => import('./SmoothChart').then((m) => m.SmoothChart), {
  ssr: false,
  loading: () => <div className="skeleton-shimmer h-[280px] w-full rounded-xl" />,
}) as typeof SmoothChartType;
