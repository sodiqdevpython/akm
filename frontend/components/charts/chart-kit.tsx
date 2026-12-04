'use client';

// Grafiklar uchun umumiy uslub: ingichka chiziqlar, sust grid/o'qlar, hover tooltip.

import type { ReactNode } from 'react';
import { fmtNum } from '@/lib/format';

export const SERIES = ['var(--series-1)', 'var(--series-2)', 'var(--series-3)', 'var(--series-4)'];

export const axisProps = {
  tick: { fontSize: 12, fill: 'var(--muted-foreground)' },
  axisLine: false,
  tickLine: false,
} as const;

export const gridProps = { stroke: 'var(--chart-grid)', strokeDasharray: '4 4', vertical: false } as const;

interface TipPayload {
  name?: string;
  value?: number | string;
  color?: string;
  dataKey?: string | number;
  payload?: Record<string, unknown>;
}

export function ChartTooltip({
  active,
  payload,
  label,
  format = (v) => fmtNum(v, v % 1 ? 1 : 0),
  title,
}: {
  active?: boolean;
  payload?: TipPayload[];
  label?: ReactNode;
  format?: (v: number) => string;
  title?: (label: ReactNode, p?: Record<string, unknown>) => ReactNode;
}) {
  if (!active || !payload?.length) return null;
  return (
    <div className="min-w-36 rounded-xl border bg-popover px-3 py-2.5 text-xs shadow-[var(--shadow-pop)]">
      <div className="mb-1.5 text-[13px] font-semibold">{title ? title(label, payload[0]?.payload) : label}</div>
      {payload.map((p) => (
        <div key={String(p.dataKey)} className="flex items-center gap-2 py-0.5">
          <span className="size-2 rounded-[2px]" style={{ background: p.color }} />
          <span className="text-muted-foreground">{p.name}</span>
          <span className="ml-auto pl-3 font-semibold tabular">{typeof p.value === 'number' ? format(p.value) : p.value}</span>
        </div>
      ))}
    </div>
  );
}

export function Legend({ items }: { items: { label: string; color: string }[] }) {
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1 text-[13px] text-muted-foreground">
      {items.map((i) => (
        <span key={i.label} className="inline-flex items-center gap-1.5">
          <span className="size-2.5 rounded-[3px]" style={{ background: i.color }} />
          {i.label}
        </span>
      ))}
    </div>
  );
}
