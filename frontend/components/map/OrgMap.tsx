'use client';

// AKMlar xaritasi: Leaflet + OpenStreetMap (CSP'da faqat tile.openstreetmap.org rasmlariga ruxsat — next.config.ts).
// Nuqta — AKM (bir xil koordinatalilar bitta nuqtada); bosilganda nomi, manzili, pasportiga va tashqi xaritaga havola.

import 'leaflet/dist/leaflet.css';
import { useEffect, useRef, useState } from 'react';
import type * as Leaflet from 'leaflet';
import { cn } from '@/lib/utils';
import { groupByLocation, mapLink } from '@/lib/passport';
import type { PassportOrg } from '@/services/passports';
import { loadGeo } from './UzMap';

/** O'zbekiston — nuqta bo'lmaganda ko'rinadigan chegara */
const HOME: Leaflet.LatLngBoundsLiteral = [
  [37.1, 56],
  [45.6, 73.2],
];

function el<K extends keyof HTMLElementTagNameMap>(tag: K, className: string, text?: string): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  node.className = className;
  if (text) node.textContent = text;
  return node;
}

/** Popup DOM orqali yig'iladi (matnlar `textContent` — HTML sifatida talqin qilinmaydi) */
function popupContent(orgs: PassportOrg[], hrefOf: ((org: PassportOrg) => string) | undefined, open: (href: string) => void): HTMLElement {
  const root = el('div', 'org-popup');
  for (const org of orgs) {
    const item = el('div', 'org-popup-item');
    item.append(el('div', 'org-popup-name', org.shortName));
    if (org.address) item.append(el('div', 'org-popup-address', org.address));
    const links = el('div', 'org-popup-links');
    if (hrefOf) {
      const href = hrefOf(org);
      const a = el('a', 'org-popup-link', 'Pasportni ochish');
      a.href = href;
      a.addEventListener('click', (e) => {
        if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
        e.preventDefault();
        open(href);
      });
      links.append(a);
    }
    const external = mapLink(org);
    if (external) {
      const a = el('a', 'org-popup-link', 'Xaritada ochish ↗');
      a.href = external;
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      links.append(a);
    }
    item.append(links);
    root.append(item);
  }
  return root;
}

/** Ustma-ust tushgan yozuvlardan faqat birinchisi ko'rinadi (qolgani — nuqtaga olib borilganda yoki yaqinlashtirilganda) */
function thinLabels(root: HTMLElement) {
  const placed: DOMRect[] = [];
  for (const label of root.querySelectorAll<HTMLElement>('.org-label')) {
    label.classList.remove('is-hidden');
    const r = label.getBoundingClientRect();
    if (placed.some((p) => r.left < p.right && r.right > p.left && r.top < p.bottom && r.bottom > p.top)) label.classList.add('is-hidden');
    else placed.push(r);
  }
}

export function OrgMap({
  orgs,
  regionCode,
  hrefOf,
  onOpen,
  focus,
  labels = true,
  className,
}: {
  orgs: PassportOrg[];
  /** chegarasi chiziladigan viloyat (geo fayldagi kod) */
  regionCode?: string;
  hrefOf?: (org: PassportOrg) => string;
  onOpen?: (href: string) => void;
  /** ro'yxatdan tanlangan AKM: xarita unga yaqinlashadi; `at` — takroriy bosish ham ishlashi uchun */
  focus?: { id: string; at: number } | null;
  /** nomlar doim ko'rinadi; `false` — butun respublika: kichik nuqtalar, nomi ustiga borilganda */
  labels?: boolean;
  className?: string;
}) {
  const box = useRef<HTMLDivElement>(null);
  const [ready, setReady] = useState<{ L: typeof Leaflet; map: Leaflet.Map } | null>(null);
  const [failed, setFailed] = useState(false);
  const markers = useRef(new Map<string, Leaflet.Marker>());
  const handlers = useRef({ hrefOf, onOpen });
  useEffect(() => {
    handlers.current = { hrefOf, onOpen };
  }, [hrefOf, onOpen]);

  useEffect(() => {
    let alive = true;
    let map: Leaflet.Map | null = null;
    let resize: ResizeObserver | null = null;
    // leaflet `window` ga tayanadi — faqat brauzerda yuklanadi
    import('leaflet')
      .then((module) => {
        const node = box.current;
        if (!alive || !node) return;
        const L = (module as unknown as { default?: typeof Leaflet }).default ?? module;
        map = L.map(node, { scrollWheelZoom: false, zoomSnap: 0.5, attributionControl: true });
        map.attributionControl.setPrefix(false);
        map.fitBounds(HOME);
        L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
          maxZoom: 19,
          attribution: '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">OpenStreetMap</a>',
        }).addTo(map);
        // g'ildirak sahifani aylantiradi; xaritani kattalashtirish — xarita bosilgandan keyin
        const current = map;
        current.on('click focus popupopen', () => current.scrollWheelZoom.enable());
        node.addEventListener('mouseleave', () => current.scrollWheelZoom.disable());
        current.on('zoomend moveend', () => thinLabels(node));
        // yaqindan qaralganda viloyat foni kerak emas (butun xaritani bo'yab qo'yadi)
        current.on('zoomend', () => node.classList.toggle('is-close', current.getZoom() >= 11));
        resize = new ResizeObserver(() => current.invalidateSize());
        resize.observe(node);
        setReady({ L, map });
      })
      .catch(() => alive && setFailed(true));
    return () => {
      alive = false;
      resize?.disconnect();
      map?.remove();
    };
  }, []);

  // viloyat chegarasi
  useEffect(() => {
    if (!ready || !regionCode) return;
    let layer: Leaflet.GeoJSON | null = null;
    let alive = true;
    loadGeo().then((features) => {
      const feature = features?.find((f) => f.properties.id === regionCode);
      if (!alive || !feature) return;
      layer = ready.L.geoJSON({ type: 'Feature', ...feature } as unknown as GeoJSON.Feature, { interactive: false, style: { className: 'org-region' } }).addTo(ready.map);
      if (!markers.current.size) ready.map.fitBounds(layer.getBounds(), { padding: [16, 16] });
    });
    return () => {
      alive = false;
      layer?.remove();
    };
  }, [ready, regionCode]);

  // nuqtalar
  useEffect(() => {
    if (!ready) return;
    const { L, map } = ready;
    const registry = markers.current;
    const layer = L.layerGroup().addTo(map);
    const groups = groupByLocation(orgs);
    for (const { lat, lng, orgs: here } of groups) {
      const main = here.some((o) => o.level === 'region');
      const icon = L.divIcon({
        className: '',
        html: `<span class="${labels ? 'org-pin' : 'org-dot'}${main ? ' is-main' : ''}">${here.length > 1 && labels ? `<b>${here.length}</b>` : ''}</span>`,
        ...(labels ? { iconSize: [30, 38], iconAnchor: [15, 37], popupAnchor: [0, -34] } : { iconSize: [18, 18], iconAnchor: [9, 9], popupAnchor: [0, -6] }),
      });
      const title = here.map((o) => o.shortName).join(', ');
      const marker = L.marker([lat, lng], { icon, alt: title, riseOnHover: true, zIndexOffset: main ? 1000 : 0 })
        .bindPopup(() => popupContent(here, handlers.current.hrefOf, (href) => handlers.current.onOpen?.(href)), { maxWidth: 320, minWidth: 220 })
        .addTo(layer);
      marker.bindTooltip(el('span', '', title), { permanent: labels, direction: 'right', offset: labels ? [12, -20] : [8, 0], className: cn('org-label', main && 'is-main') });
      for (const o of here) registry.set(o.id, marker);
    }
    if (groups.length) map.fitBounds(L.latLngBounds(groups.map((g) => [g.lat, g.lng])), { padding: [48, 48], maxZoom: 15, animate: false });
    if (box.current) thinLabels(box.current);
    return () => {
      registry.clear();
      layer.remove();
    };
  }, [ready, orgs, labels]);

  useEffect(() => {
    if (!ready || !focus) return;
    const marker = markers.current.get(focus.id);
    if (!marker) return;
    ready.map.setView(marker.getLatLng(), Math.max(ready.map.getZoom(), 14), { animate: false });
    marker.openPopup();
  }, [ready, focus]);

  return (
    <div className={cn('relative isolate overflow-hidden bg-secondary', className)}>
      <div ref={box} role="region" aria-label="AKMlar xaritasi" className="org-map size-full" />
      {failed && <div className="absolute inset-0 flex items-center justify-center p-6 text-center text-[14px] text-muted-foreground">Xarita yuklanmadi — sahifani yangilab ko&apos;ring</div>}
    </div>
  );
}
