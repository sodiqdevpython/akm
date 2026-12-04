'use client';

// Ball dinamikasi grafigi — recharts alohida bo'lakda (page.tsx'da next/dynamic orqali yuklanadi).

import { Area, Bar as RBar, CartesianGrid, ComposedChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { ChartTooltip, axisProps, gridProps } from '@/components/charts/chart-kit';

export interface ScoreChartPoint {
  label: string;
  score: number;
  comp: number | null | undefined;
  hl: number[] | null;
}

export function ScoreChart({ data, lo }: { data: ScoreChartPoint[]; lo: number }) {
  return (
    <ResponsiveContainer width="100%" height="100%">
      <ComposedChart data={data} margin={{ top: 6, right: 6, left: 0, bottom: 0 }}>
        <defs>
          <linearGradient id="akm-dash-g1" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" style={{ stopColor: 'var(--series-1)', stopOpacity: 0.14 }} />
            <stop offset="100%" style={{ stopColor: 'var(--series-1)', stopOpacity: 0 }} />
          </linearGradient>
          <linearGradient id="akm-dash-g2" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" style={{ stopColor: 'var(--series-2)', stopOpacity: 0.1 }} />
            <stop offset="100%" style={{ stopColor: 'var(--series-2)', stopOpacity: 0 }} />
          </linearGradient>
        </defs>
        <CartesianGrid {...gridProps} />
        <XAxis dataKey="label" {...axisProps} tickMargin={8} minTickGap={8} />
        <YAxis {...axisProps} domain={[lo, 100]} ticks={scoreTicks(lo)} interval={0} allowDataOverflow width={36} />
        <Tooltip content={<ChartTooltip />} cursor={{ fill: 'var(--color-subtle)' }} />
        <RBar dataKey="hl" fill="var(--brand)" fillOpacity={0.08} radius={10} maxBarSize={48} tooltipType="none" isAnimationActive={false} legendType="none" />
        <Area type="monotone" dataKey="comp" name="To'ldirilganlik, %" stroke="var(--series-2)" strokeWidth={2} fill="url(#akm-dash-g2)" dot={{ r: 3, strokeWidth: 2, fill: 'var(--card)' }} activeDot={{ r: 5 }} connectNulls />
        <Area type="monotone" dataKey="score" name="Ball" stroke="var(--series-1)" strokeWidth={2} fill="url(#akm-dash-g1)" dot={{ r: 3, strokeWidth: 2, fill: 'var(--card)' }} activeDot={{ r: 5 }} connectNulls />
      </ComposedChart>
    </ResponsiveContainer>
  );
}

/** lo..100 oralig'ida 10 (keng oraliqda 20) qadamli yumaloq bo'linmalar */
function scoreTicks(lo: number): number[] {
  const step = 100 - lo > 50 ? 20 : 10;
  const out: number[] = [];
  for (let v = 100; v >= lo; v -= step) out.unshift(v);
  return out;
}
