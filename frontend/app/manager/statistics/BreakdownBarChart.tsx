'use client';

// Kesim bo'yicha ustunli grafik (eng kattasi ajratib ko'rsatiladi) — recharts alohida bo'lakda (page.tsx'da next/dynamic orqali yuklanadi).

import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { ChartTooltip, axisProps, gridProps } from '@/components/charts/chart-kit';
import { shortTick } from '@/components/leader/SmoothChart';

export function BreakdownBarChart({ data, name }: { data: { name: string; value: number }[]; name: string }) {
  return (
    <ResponsiveContainer width="100%" height="100%">
      <BarChart data={data} margin={{ top: 4, right: 8, left: 0, bottom: 36 }}>
        <CartesianGrid {...gridProps} />
        <XAxis dataKey="name" {...axisProps} angle={-35} textAnchor="end" interval={0} height={50} />
        <YAxis {...axisProps} width={48} tickFormatter={shortTick} />
        <Tooltip content={<ChartTooltip />} cursor={{ fill: 'var(--brand)', fillOpacity: 0.05 }} />
        <Bar dataKey="value" name={name} radius={[6, 6, 6, 6]} maxBarSize={28}>
          {data.map((d, i) => (
            // bitta rang (aksent ko'k): yetakchi to'liq, qolganlari och — binafsha aralashmasdan
            <Cell key={d.name} fill="var(--series-2)" fillOpacity={i === 0 ? 1 : 0.42} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}
