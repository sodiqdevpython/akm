'use client';

// Hisobotlar oqimi grafigi (yuborilgan / qabul qilingan / qaytarilgan) — recharts alohida bo'lakda (page.tsx'da next/dynamic orqali yuklanadi).

import { useId, type ComponentProps } from 'react';
import { Area, Bar as RBar, CartesianGrid, ComposedChart, ReferenceLine, ResponsiveContainer, Tooltip as RTooltip, XAxis, YAxis } from 'recharts';
import { axisProps, ChartTooltip, gridProps } from '@/components/charts/chart-kit';

export interface FlowPoint {
  key: string;
  label: string;
  full: string;
  sub: number | null;
  acc: number | null;
  ret: number | null;
  hl: number | null;
}

/** Grafik tooltipi: ajratilgan ustun (hl) ko'rsatilmaydi */
function FlowTip(props: ComponentProps<typeof ChartTooltip>) {
  return (
    <ChartTooltip
      {...props}
      payload={props.payload?.filter((p) => p.dataKey !== 'hl' && p.value !== null && p.value !== undefined)}
      title={(label, p) => (p?.full as string) ?? label}
    />
  );
}

export function FlowChart({
  flow,
  series,
}: {
  flow: { pts: FlowPoint[]; yMax: number; deadlineLabel?: string };
  series: readonly { key: 'sub' | 'acc' | 'ret'; label: string; color: string }[];
}) {
  const gid = `flow${useId().replace(/[^a-zA-Z0-9_-]/g, '')}`;
  return (
    <ResponsiveContainer width="100%" height="100%">
      <ComposedChart data={flow.pts} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
        <defs>
          {series.map((s) => (
            <linearGradient key={s.key} id={`${gid}-${s.key}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={s.color} stopOpacity={0.14} />
              <stop offset="100%" stopColor={s.color} stopOpacity={0} />
            </linearGradient>
          ))}
        </defs>
        <CartesianGrid {...gridProps} />
        <XAxis dataKey="label" {...axisProps} interval="preserveStartEnd" minTickGap={18} tickMargin={10} />
        <YAxis {...axisProps} domain={[0, flow.yMax]} ticks={[0, 1, 2, 3, 4].map((i) => (flow.yMax * i) / 4)} allowDecimals={false} width={44} />
        <RTooltip content={<FlowTip />} cursor={{ fill: 'var(--chart-grid)', fillOpacity: 0.55 }} />
        <RBar dataKey="hl" fill="var(--series-2)" fillOpacity={0.09} radius={[8, 8, 0, 0]} maxBarSize={44} isAnimationActive={false} legendType="none" />
        {flow.deadlineLabel && (
          <ReferenceLine x={flow.deadlineLabel} stroke="var(--series-2)" strokeDasharray="4 4" strokeOpacity={0.7} label={{ value: 'Muddat', position: 'insideTopRight', fontSize: 11, fill: 'var(--color-primary-hex)' }} />
        )}
        {series.map((s) => (
          <Area
            key={s.key}
            type="monotone"
            dataKey={s.key}
            name={s.label}
            stroke={s.color}
            strokeWidth={2}
            fill={`url(#${gid}-${s.key})`}
            dot={false}
            activeDot={{ r: 4, strokeWidth: 2, stroke: 'var(--card)' }}
            connectNulls={false}
          />
        ))}
      </ComposedChart>
    </ResponsiveContainer>
  );
}
