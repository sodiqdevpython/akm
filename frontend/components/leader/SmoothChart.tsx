'use client';

// Trendora uslubidagi silliq ko'p chiziqli grafik: monotone chiziqlar, ostida yumshoq gradient,
// tanlangan ustun ko'k chiziq-fon bilan ajratiladi, tooltip — karta.

import { useId } from 'react';
import { Area, Bar, CartesianGrid, ComposedChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { ChartTooltip, axisProps, gridProps } from '@/components/charts/chart-kit';

export interface SmoothSeries {
  key: string;
  name: string;
  color: string;
  /** chiziq ostida gradient (standart: ha) */
  area?: boolean;
  dashed?: boolean;
}

type TipProps = Parameters<typeof ChartTooltip>[0];

/** katta sonlar uchun o'q yorliqlari: 1 250 000 → 1,3M */
export function shortTick(v: number) {
  const a = Math.abs(v);
  if (a >= 1e6) return `${(v / 1e6).toFixed(a >= 1e7 ? 0 : 1)}M`;
  if (a >= 1e3) return `${Math.round(v / 1e3)}k`;
  return String(Math.round(v * 100) / 100);
}

export function SmoothChart<T extends Record<string, unknown>>({
  data,
  xKey,
  series,
  highlight,
  height = 280,
  format,
  yFormat = shortTick,
  tooltipTitle,
  yWidth = 48,
  zeroBased = false,
}: {
  data: T[];
  xKey: keyof T & string;
  series: SmoothSeries[];
  /** ajratib ko'rsatiladigan x qiymati (masalan joriy chorak) */
  highlight?: string | null;
  height?: number;
  format?: (v: number) => string;
  yFormat?: (v: number) => string;
  tooltipTitle?: TipProps['title'];
  yWidth?: number;
  /** Y o'qi 0 dan boshlansinmi (standart: yo'q — ma'lumot oralig'iga moslanadi) */
  zeroBased?: boolean;
}) {
  const uid = useId().replace(/:/g, '');
  const rows = data.map((d) => ({ ...d, __hl: highlight !== null && highlight !== undefined && String(d[xKey]) === highlight ? 1 : null }));
  // o'q chegarasi: 0 dan emas, ma'lumot oralig'idan (aks holda katta qiymatlarda chiziqlar tekis ko'rinadi)
  const vals = data.flatMap((d) => series.map((s) => d[s.key])).filter((v): v is number => typeof v === 'number' && Number.isFinite(v));
  let domain: [number, number] | undefined;
  if (!zeroBased && vals.length) {
    const lo = Math.min(...vals);
    const hi = Math.max(...vals);
    const pad = (hi - lo) * 0.2 || Math.abs(hi) * 0.05 || 1;
    const raw = (hi - lo + 2 * pad) / 4;
    const mag = 10 ** Math.floor(Math.log10(raw));
    const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((m) => m >= raw) ?? raw;
    const min = Math.floor((lo - pad) / step) * step;
    domain = [lo >= 0 ? Math.max(0, min) : min, Math.ceil((hi + pad) / step) * step];
  }
  return (
    <div style={{ height }} className="w-full min-w-0">
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={rows} margin={{ top: 8, right: 8, left: 0, bottom: 0 }} barCategoryGap="22%">
          <defs>
            <linearGradient id={`hl-${uid}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="var(--brand)" stopOpacity={0.16} />
              <stop offset="100%" stopColor="var(--brand)" stopOpacity={0.03} />
            </linearGradient>
            {series.map((s) => (
              <linearGradient key={s.key} id={`g-${uid}-${s.key}`} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={s.color} stopOpacity={0.14} />
                <stop offset="100%" stopColor={s.color} stopOpacity={0} />
              </linearGradient>
            ))}
          </defs>
          <CartesianGrid {...gridProps} yAxisId="v" />
          <XAxis dataKey={xKey as string} {...axisProps} tickMargin={10} interval="preserveStartEnd" />
          <YAxis yAxisId="v" {...axisProps} width={yWidth} domain={domain ?? [0, 'auto']} allowDataOverflow={false} tickCount={5} tickFormatter={(v: number) => yFormat(v)} />
          <YAxis yAxisId="hl" hide orientation="right" width={0} domain={[0, 1]} />
          <Tooltip
            cursor={{ fill: 'var(--brand)', fillOpacity: 0.04 }}
            content={({ active, payload, label }) => (
              <ChartTooltip
                active={active}
                label={label as TipProps['label']}
                payload={(payload ?? []).filter((p) => p.dataKey !== '__hl') as unknown as TipProps['payload']}
                format={format}
                title={tooltipTitle}
              />
            )}
          />
          <Bar yAxisId="hl" dataKey="__hl" fill={`url(#hl-${uid})`} radius={[10, 10, 10, 10]} maxBarSize={56} isAnimationActive={false} legendType="none" />
          {series.map((s) => (
            <Area
              key={s.key}
              yAxisId="v"
              type="monotone"
              dataKey={s.key}
              name={s.name}
              stroke={s.color}
              strokeWidth={2}
              strokeDasharray={s.dashed ? '5 4' : undefined}
              fill={s.area === false ? 'transparent' : `url(#g-${uid}-${s.key})`}
              connectNulls
              animationDuration={650}
              animationEasing="ease-out"
              dot={{ r: 3, strokeWidth: 2, stroke: 'var(--card)', fill: s.color }}
              activeDot={{ r: 5, strokeWidth: 2, stroke: 'var(--card)', fill: s.color }}
            />
          ))}
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}
