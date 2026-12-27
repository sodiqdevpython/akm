'use client';

import { useEffect, useMemo, useState } from 'react';
import { cn } from '@/lib/utils';
import { loadGeo, type RegionFeature } from './UzMap';

const SIZE = 100;

function outline(feature: RegionFeature): string {
  const polygons = feature.geometry.type === 'Polygon' ? [feature.geometry.coordinates] : feature.geometry.coordinates;
  const points = polygons.flatMap((p) => p.flat());
  const xs = points.map((p) => p[0]);
  const ys = points.map((p) => p[1]);
  const [minX, maxX, minY, maxY] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  const k = Math.cos((((minY + maxY) / 2) * Math.PI) / 180);
  const [w, h] = [(maxX - minX) * k, maxY - minY];
  const scale = (SIZE - 6) / Math.max(w, h);
  const [dx, dy] = [(SIZE - w * scale) / 2, (SIZE - h * scale) / 2];
  const at = ([x, y]: [number, number]) => `${(dx + (x - minX) * k * scale).toFixed(1)},${(dy + (maxY - y) * scale).toFixed(1)}`;
  return polygons.flatMap((p) => p.map((ring) => `M${ring.map(at).join('L')}Z`)).join('');
}

/** Viloyat shakli (bezak): geo fayl yuklanmasa — bo'sh joy */
export function RegionShape({ code, className }: { code: string; className?: string }) {
  const [geo, setGeo] = useState<RegionFeature[] | null>(null);
  useEffect(() => {
    let alive = true;
    loadGeo().then((g) => alive && setGeo(g));
    return () => {
      alive = false;
    };
  }, []);
  const d = useMemo(() => {
    const feature = geo?.find((f) => f.properties.id === code);
    return feature ? outline(feature) : null;
  }, [geo, code]);
  return (
    <svg viewBox={`0 0 ${SIZE} ${SIZE}`} className={cn('shrink-0', className)} aria-hidden>
      {d && <path d={d} fill="currentColor" fillOpacity={0.16} stroke="currentColor" strokeWidth={2} strokeLinejoin="round" />}
    </svg>
  );
}
