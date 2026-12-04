'use client';

// Ball / o'rin dinamikasi grafigi — recharts alohida bo'lakda (page.tsx'da next/dynamic orqali yuklanadi).

import { Area, Bar as RBar, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { ChartTooltip, axisProps, gridProps } from '@/components/charts/chart-kit';

export interface ScoresChartPoint {
  period: string;
  score: number | null;
  region: number | null;
  rank: number | null;
  hl: number[] | null;
}

export function ScoresChart({ chart, metric, lo, maxRank }: { chart: ScoresChartPoint[]; metric: 'score' | 'rank'; lo: number; maxRank: number }) {
  return (
    <ResponsiveContainer width="100%" height="100%">
      <ComposedChart data={chart} margin={{ top: 6, right: 6, left: 0, bottom: 0 }}>
        <defs>
          <linearGradient id="akm-scores-g1" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" style={{ stopColor: 'var(--series-1)', stopOpacity: 0.14 }} />
            <stop offset="100%" style={{ stopColor: 'var(--series-1)', stopOpacity: 0 }} />
          </linearGradient>
          <linearGradient id="akm-scores-g2" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" style={{ stopColor: 'var(--series-2)', stopOpacity: 0.12 }} />
            <stop offset="100%" style={{ stopColor: 'var(--series-2)', stopOpacity: 0 }} />
          </linearGradient>
        </defs>
        <CartesianGrid {...gridProps} />
        <XAxis dataKey="period" {...axisProps} tickMargin={8} />
        {metric === 'score' ? (
          // yumaloq bo'linmalar (70 · 80 · 90 · 100) — avtomatik 78/86/94 o'rniga
          <YAxis domain={[lo, 100]} ticks={scoreTicks(lo)} interval={0} allowDataOverflow {...axisProps} width={36} />
        ) : (
          <YAxis reversed allowDecimals={false} domain={[1, maxRank]} allowDataOverflow {...axisProps} width={36} />
        )}
        <Tooltip content={<ChartTooltip format={metric === 'rank' ? (v) => `${v}-o'rin` : undefined} />} cursor={{ fill: 'var(--color-subtle)' }} />
        <RBar dataKey="hl" fill="var(--brand)" fillOpacity={0.08} radius={10} maxBarSize={52} tooltipType="none" isAnimationActive={false} legendType="none" />
        {metric === 'score' ? (
          <>
            <Line type="monotone" dataKey="region" name="Hudud o'rtachasi" stroke="var(--series-3)" strokeWidth={2} strokeDasharray="5 4" dot={false} activeDot={{ r: 4 }} connectNulls />
            <Area type="monotone" dataKey="score" name="Ball" stroke="var(--series-1)" strokeWidth={2} fill="url(#akm-scores-g1)" dot={{ r: 3.5, strokeWidth: 2, fill: 'var(--card)' }} activeDot={{ r: 5 }} connectNulls />
          </>
        ) : (
          <Area type="monotone" dataKey="rank" name="O'rin" stroke="var(--series-2)" strokeWidth={2} fill="url(#akm-scores-g2)" baseValue="dataMax" dot={{ r: 3.5, strokeWidth: 2, fill: 'var(--card)' }} activeDot={{ r: 5 }} connectNulls />
        )}
      </ComposedChart>
    </ResponsiveContainer>
  );
}

/** lo..100 oralig'ida 10 (keng oraliqda 20) qadamli bo'linmalar */
function scoreTicks(lo: number): number[] {
  const step = 100 - lo > 50 ? 20 : 10;
  const out: number[] = [];
  for (let v = 100; v >= lo; v -= step) out.unshift(v);
  return out;
}
