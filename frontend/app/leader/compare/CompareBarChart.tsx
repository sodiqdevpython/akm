'use client';

// Tanlangan hudud/davrlar bo'yicha bitta KPI ustunli grafigi — recharts alohida bo'lakda (page.tsx'da next/dynamic orqali yuklanadi).

import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { ChartTooltip, SERIES, axisProps, gridProps } from '@/components/charts/chart-kit';
import { shortTick } from '@/components/leader/SmoothChart';

export function CompareBarChart({ bars, name, format }: { bars: { name: string; value: number | null }[]; name: string; format: (v: number) => string }) {
  return (
    <ResponsiveContainer width="100%" height="100%">
      <BarChart data={bars} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
        <CartesianGrid {...gridProps} />
        <XAxis dataKey="name" {...axisProps} tickMargin={10} />
        <YAxis {...axisProps} width={48} tickFormatter={shortTick} />
        <Tooltip content={<ChartTooltip format={format} />} cursor={{ fill: 'var(--brand)', fillOpacity: 0.05 }} />
        <Bar dataKey="value" name={name} radius={[8, 8, 8, 8]} maxBarSize={56} animationDuration={650} animationEasing="ease-out">
          {bars.map((d, i) => (
            <Cell key={d.name} fill={SERIES[i]} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}
