'use client';

// O'zbekiston xaritasi: 14 hudud GeoJSON (public/geo/uz-regions.json).
// GeoJSON yuklanmasa — hududlar geografik tartibdagi plitkalar (tile-map) sifatida chiziladi.
// Ranglar — Trendora ko'k ketma-ket shkalasi (--chart-5 → --chart-1), legend va tooltip kartasi shu yerda.

import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import type { Region } from '@/types';
import { cn } from '@/lib/utils';

type Ring = [number, number][];
export interface RegionFeature {
  properties: { id: string };
  geometry: { type: 'Polygon'; coordinates: Ring[] } | { type: 'MultiPolygon'; coordinates: Ring[][] };
}
let GEO: Promise<RegionFeature[] | null> | null = null;
export function loadGeo() {
  GEO ??= fetch('/geo/uz-regions.json')
    .then((r) => (r.ok ? r.json() : null))
    .then((j) => (j?.features as RegionFeature[]) ?? null)
    .catch(() => null);
  return GEO;
}

export interface MapPin {
  id: string;
  lat: number;
  lng: number;
  label?: string;
  tone?: 'good' | 'mid' | 'bad' | 'neutral';
}

interface Props {
  regions: Region[];
  /** hudud → rang (choropleth) */
  fill?: (regionId: string) => string | undefined;
  selected?: string | null;
  focusRegion?: string | null;
  /** sichqoncha yoki klaviatura fokusi: koordinata — ekran (client) nuqtasi (fokusda — hudud markazi) */
  onHover?: (regionId: string | null, e?: { clientX: number; clientY: number }) => void;
  onClick?: (regionId: string) => void;
  /** hudud uchun ekran o'quvchi nomi (masalan "Samarqand vil.: 82,4 ball"); standart — hudud nomi */
  regionLabel?: (regionId: string) => string;
  pins?: MapPin[];
  onMapClick?: (lat: number, lng: number) => void;
  className?: string;
  height?: number;
  labels?: boolean;
}

const W = 800;

export function UzMap({ regions, fill, selected, focusRegion, onHover, onClick, regionLabel, pins, onMapClick, className, height = 380, labels = true }: Props) {
  const [geo, setGeo] = useState<RegionFeature[] | null | undefined>(undefined);
  const svgRef = useRef<SVGSVGElement>(null);
  useEffect(() => {
    let alive = true;
    loadGeo().then((g) => alive && setGeo(g));
    return () => {
      alive = false;
    };
  }, []);

  const proj = useMemo(() => {
    if (!geo) return null;
    const feats = focusRegion ? geo.filter((f) => f.properties.id === focusRegion) : geo;
    let minX = Infinity,
      maxX = -Infinity,
      minY = Infinity,
      maxY = -Infinity;
    const each = (f: RegionFeature, fn: (p: [number, number]) => void) => {
      const polys = f.geometry.type === 'Polygon' ? [f.geometry.coordinates] : f.geometry.coordinates;
      for (const poly of polys) for (const ring of poly) for (const p of ring) fn(p);
    };
    for (const f of feats) each(f, ([x, y]) => ((minX = Math.min(minX, x)), (maxX = Math.max(maxX, x)), (minY = Math.min(minY, y)), (maxY = Math.max(maxY, y))));
    const k = Math.cos(((minY + maxY) / 2) * (Math.PI / 180));
    const pad = 12;
    const sx = (W - pad * 2) / ((maxX - minX) * k);
    const H = (maxY - minY) * sx + pad * 2;
    const toXY = (lng: number, lat: number): [number, number] => [pad + (lng - minX) * k * sx, pad + (maxY - lat) * sx];
    const toLL = (x: number, y: number) => ({ lng: minX + (x - pad) / (k * sx), lat: maxY - (y - pad) / sx });
    const paths = geo.map((f) => {
      const polys = f.geometry.type === 'Polygon' ? [f.geometry.coordinates] : f.geometry.coordinates;
      let cx = 0,
        cy = 0,
        n = 0,
        best = 0;
      const d = polys
        .map((poly) =>
          poly
            .map((ring, ri) => {
              const pts = ring.map(([x, y]) => toXY(x, y));
              if (ri === 0 && pts.length > best) {
                best = pts.length;
                cx = pts.reduce((s, p) => s + p[0], 0);
                cy = pts.reduce((s, p) => s + p[1], 0);
                n = pts.length;
              }
              return `M${pts.map((p) => `${p[0].toFixed(1)},${p[1].toFixed(1)}`).join('L')}Z`;
            })
            .join(''),
        )
        .join('');
      return { id: f.properties.id, d, cx: cx / n, cy: cy / n };
    });
    return { H, toXY, toLL, paths };
  }, [geo, focusRegion]);

  if (geo === undefined) return <div className={cn('skeleton-shimmer rounded-md', className)} style={{ height }} />;
  if (geo === null || !proj) return <TileMap regions={regions} fill={fill} selected={selected} onHover={onHover} onClick={onClick} regionLabel={regionLabel} className={className} />;

  const regionName = (id: string) => regions.find((r) => r.id === id)?.shortName ?? id;
  const labelOf = (id: string) => regionLabel?.(id) ?? regions.find((r) => r.id === id)?.name ?? regionName(id);
  // hududlar bosiladigan bo'lsa — har biri klaviatura bilan tanlanadigan tugma; aks holda butun xarita bitta rasm
  const interactive = Boolean(onClick && !onMapClick);
  const centerOf = (el: Element) => {
    const b = el.getBoundingClientRect();
    return { clientX: b.left + b.width / 2, clientY: b.top + b.height / 2 };
  };

  return (
    <svg
      ref={svgRef}
      viewBox={`0 0 ${W} ${proj.H}`}
      className={cn('h-auto w-full select-none', onMapClick && 'cursor-crosshair', className)}
      style={{ maxHeight: height }}
      onClick={(e) => {
        if (!onMapClick || !svgRef.current) return;
        const pt = svgRef.current.createSVGPoint();
        pt.x = e.clientX;
        pt.y = e.clientY;
        const p = pt.matrixTransform(svgRef.current.getScreenCTM()!.inverse());
        const ll = proj.toLL(p.x, p.y);
        onMapClick(Math.round(ll.lat * 10000) / 10000, Math.round(ll.lng * 10000) / 10000);
      }}
      role={interactive ? 'group' : 'img'}
      aria-label="O'zbekiston hududlari xaritasi"
    >
      {proj.paths.map((p) => {
        const dim = focusRegion && p.id !== focusRegion;
        const focusable = interactive && !dim;
        return (
          <path
            key={p.id}
            d={p.d}
            fillRule="evenodd"
            role={focusable ? 'button' : undefined}
            tabIndex={focusable ? 0 : undefined}
            aria-label={focusable ? labelOf(p.id) : undefined}
            onFocus={focusable ? (e) => onHover?.(p.id, centerOf(e.currentTarget)) : undefined}
            onBlur={focusable ? () => onHover?.(null) : undefined}
            onKeyDown={
              focusable
                ? (e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault();
                      onClick?.(p.id);
                    }
                  }
                : undefined
            }
            className={cn(
              'transition-[fill,opacity,stroke-width] duration-200',
              onClick && !dim && 'cursor-pointer hover:opacity-85',
              focusable && 'outline-none focus-visible:[stroke:var(--brand)] focus-visible:[stroke-width:3px]',
              dim && 'opacity-30',
            )}
            style={{ fill: fill?.(p.id) ?? 'var(--chart-grid)', stroke: selected === p.id ? 'var(--foreground)' : 'var(--card)' }}
            strokeWidth={selected === p.id ? 2 : 1.25}
            strokeLinejoin="round"
            onMouseMove={(e) => onHover?.(p.id, e)}
            onMouseLeave={() => onHover?.(null)}
            onClick={(e) => {
              if (onClick && !onMapClick) {
                e.stopPropagation();
                onClick(p.id);
              }
            }}
          >
            {!focusable && <title>{labelOf(p.id)}</title>}
          </path>
        );
      })}
      {labels &&
        !focusRegion &&
        proj.paths
          .filter((p) => p.id !== 'ts')
          .map((p) => (
            <text key={p.id} x={p.cx} y={p.cy} textAnchor="middle" className="pointer-events-none fill-foreground text-[13px] font-medium tracking-[-0.01em]" style={{ paintOrder: 'stroke', stroke: 'var(--card)', strokeWidth: 3.5, strokeLinejoin: 'round', strokeOpacity: 0.9 }}>
              {regionName(p.id)}
            </text>
          ))}
      {pins?.map((pin) => {
        const [x, y] = proj.toXY(pin.lng, pin.lat);
        const color = pin.tone === 'good' ? 'var(--status-good)' : pin.tone === 'mid' ? 'var(--status-mid)' : pin.tone === 'bad' ? 'var(--status-bad)' : pin.tone === 'neutral' ? 'var(--status-none)' : 'var(--brand)';
        return (
          <g key={pin.id} transform={`translate(${x},${y})`}>
            <circle r={focusRegion ? 11 : 7} style={{ fill: color }} opacity={0.18} />
            <circle r={focusRegion ? 6 : 4} style={{ fill: color, stroke: 'var(--card)' }} strokeWidth={2} />
            {pin.label && <title>{pin.label}</title>}
          </g>
        );
      })}
    </svg>
  );
}

export function TileMap({ regions, fill, selected, onHover, onClick, regionLabel, className }: Pick<Props, 'regions' | 'fill' | 'selected' | 'onHover' | 'onClick' | 'regionLabel' | 'className'>) {
  const cols = Math.max(...regions.map((r) => r.tile.x)) + 1;
  const rows = Math.max(...regions.map((r) => r.tile.y)) + 1;
  return (
    <div className={cn('grid gap-1.5', className)} style={{ gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))`, gridTemplateRows: `repeat(${rows}, 64px)` }}>
      {regions.map((r) => (
        <button
          key={r.id}
          type="button"
          aria-label={regionLabel?.(r.id) ?? r.name}
          className={cn('min-w-0 truncate rounded-[10px] border p-1.5 text-left text-[11px] leading-tight font-medium transition hover:opacity-85 focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none', selected === r.id && 'ring-2 ring-foreground')}
          style={{ gridColumn: r.tile.x + 1, gridRow: r.tile.y + 1, background: fill?.(r.id) ?? 'var(--chart-grid)' }}
          onMouseMove={(e) => onHover?.(r.id, e)}
          onMouseLeave={() => onHover?.(null)}
          onFocus={(e) => {
            const b = e.currentTarget.getBoundingClientRect();
            onHover?.(r.id, { clientX: b.left + b.width / 2, clientY: b.top + b.height / 2 });
          }}
          onBlur={() => onHover?.(null)}
          onClick={() => onClick?.(r.id)}
        >
          {r.shortName}
        </button>
      ))}
    </div>
  );
}

/** Trendora ko'k ketma-ket shkala (past → yuqori). Tokenlar yorug' va qorong'i rejimda alohida aniqlangan. */
export const SEQ_RAMP = ['var(--seq-1)', 'var(--seq-2)', 'var(--seq-3)', 'var(--seq-4)', 'var(--seq-5)'];

/** Ketma-ket rang shkalasi: t ∈ [0..1] → ko'k tus */
export function sequentialColor(t: number | null | undefined): string {
  if (t === null || t === undefined || Number.isNaN(t)) return 'var(--chart-grid)';
  const i = Math.max(0, Math.min(SEQ_RAMP.length - 1, Math.round(t * (SEQ_RAMP.length - 1))));
  return SEQ_RAMP[i];
}

/** Xarita legendasi: 5 pog'onali ko'k shkala + min/max yorliqlari + "ma'lumot yo'q" */
export function MapLegend({ min, max, label, className }: { min: ReactNode; max: ReactNode; label?: ReactNode; className?: string }) {
  return (
    <div className={cn('flex flex-wrap items-center gap-x-4 gap-y-2 text-[12px] text-muted-foreground', className)}>
      {label && <span className="font-medium text-foreground">{label}</span>}
      <span className="flex min-w-0 items-center gap-2 tabular">
        <span className="shrink-0">{min}</span>
        <span className="flex shrink-0 gap-0.5">
          {SEQ_RAMP.map((c) => (
            <span key={c} className="h-2.5 w-6 rounded-[3px] sm:w-8" style={{ background: c }} />
          ))}
        </span>
        <span className="shrink-0">{max}</span>
      </span>
      <span className="inline-flex items-center gap-1.5">
        <span className="size-2.5 rounded-[3px] bg-[var(--chart-grid)]" /> ma&apos;lumot yo&apos;q
      </span>
    </div>
  );
}

/** Xarita ustidagi tooltip kartasi (Trendora): sarlavha + kalit/qiymat qatorlari */
export function MapTooltip({
  x,
  y,
  title,
  rows,
  hint,
  containerWidth,
}: {
  x: number;
  y: number;
  title: ReactNode;
  rows: { label: ReactNode; value: ReactNode; color?: string }[];
  hint?: ReactNode;
  /** chegaradan chiqib ketmasligi uchun */
  containerWidth?: number;
}) {
  const W = 224;
  const left = containerWidth ? Math.max(4, Math.min(x + 14, containerWidth - W - 4)) : x + 14;
  return (
    <div className="pointer-events-none absolute z-10 w-56 rounded-xl border bg-popover px-3 py-2.5 text-xs shadow-[var(--shadow-pop)]" style={{ left, top: y + 14 }}>
      <div className="mb-1.5 text-[13px] font-semibold">{title}</div>
      {rows.map((r, i) => (
        <div key={i} className="flex items-center gap-2 py-0.5">
          {r.color && <span className="size-2 shrink-0 rounded-[2px]" style={{ background: r.color }} />}
          <span className="truncate text-muted-foreground">{r.label}</span>
          <span className="ml-auto pl-3 font-semibold tabular">{r.value}</span>
        </div>
      ))}
      {hint && <div className="mt-1.5 border-t pt-1.5 text-[11px] text-[var(--color-text-faint)]">{hint}</div>}
    </div>
  );
}
