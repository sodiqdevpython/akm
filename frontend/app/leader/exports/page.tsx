'use client';

// R5. Tahliliy hisobotlar (Trendora "Export"): amallar qatori (davr + "Eksport"), eksport sozlamalari
// oynasi (2 ustunli tanlovlar), tayyor hisobot kartalari va shu brauzerdagi eksportlar tarixi.

import { useMemo, useState, useSyncExternalStore, type ReactNode } from 'react';
import { Download, FileSpreadsheet, FileText, History, Layers, Loader2, Map as MapIcon, Printer, RotateCcw, Settings2, ShieldCheck, Timer } from 'lucide-react';
import type { PeriodKey } from '@/types';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Label } from '@/components/ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Section, PageTitle } from '@/components/common/PageHeader';
import { IconTile } from '@/components/common/visual';
import { EmptyState } from '@/components/common/states';
import type { Tone } from '@/components/common/badges';
import { cn } from '@/lib/utils';
import { DataFilter, PeriodPicker } from '@/components/leader/PeriodPicker';
import { ProvisionalBadge } from '@/components/leader/DataStatus';
import { useOrgs, useRegions, useSource } from '@/services/hooks';
import { dataFilterLabel, useDataFilter } from '@/services/dataFilter';
import {
  availablePeriods,
  campaignFor,
  codesFor,
  defaultPeriod,
  disciplineFor,
  periodState,
  rankRows,
  ratingRows,
  regionRating,
  scopeData,
  scopeKpis,
  type Src,
} from '@/services/analytics';
import { prepare } from '@/lib/validation';
import { KPIS } from '@/lib/kpi';
import { periodShort, periodTitle } from '@/lib/periods';
import { fmtDateTime, fmtInt, fmtNum } from '@/lib/format';

// xlsx og'ir (~400 KB) — faqat yuklab olish bosilganda yuklanadi
const loadExcel = () => Promise.all([import('@/lib/excel/report'), import('xlsx')]).then(([report, XLSX]) => ({ ...report, XLSX }));

type Kind = 'rep' | 'reg' | 'dis';
type Format = 'XLSX' | 'PDF';

const KINDS: Record<Kind, { title: string; formats: Format[]; hint: string }> = {
  rep: { title: "Respublika yig'masi (barcha shakllar)", formats: ['XLSX', 'PDF'], hint: 'Rasmiy shakllar, respublika bo\'yicha jami' },
  reg: { title: 'Hududlar kesimi (KPI)', formats: ['XLSX'], hint: "14 hudud × barcha KPI" },
  dis: { title: 'Hisobot intizomi', formats: ['XLSX'], hint: "Har bir AKM va hududlar bo'yicha" },
};

/* ───────── eksport tarixi (shu brauzerda, localStorage) ───────── */

interface HistoryItem {
  id: string;
  kind: Kind;
  format: Format;
  period: PeriodKey;
  /** ma'lumotlar filtri (eski yozuvlarda yo'q — qabul qilinganlar) */
  acceptedOnly?: boolean;
  at: string;
}
const HISTORY_KEY = 'akm-exports-history';
const listeners = new Set<() => void>();
function readHistoryRaw(): string | null {
  try {
    return localStorage.getItem(HISTORY_KEY);
  } catch {
    return null;
  }
}
function subscribeHistory(fn: () => void) {
  listeners.add(fn);
  window.addEventListener('storage', fn);
  return () => {
    listeners.delete(fn);
    window.removeEventListener('storage', fn);
  };
}
function writeHistory(items: HistoryItem[]) {
  try {
    localStorage.setItem(HISTORY_KEY, JSON.stringify(items.slice(0, 30)));
  } catch {
    /* saqlab bo'lmasa — tarixsiz davom etamiz */
  }
  listeners.forEach((l) => l());
}
function parseHistory(raw: string | null): HistoryItem[] {
  if (!raw) return [];
  try {
    const v = JSON.parse(raw);
    return Array.isArray(v) ? (v as HistoryItem[]).filter((x) => x && x.kind in KINDS) : [];
  } catch {
    return [];
  }
}

export default function ExportsPage() {
  const src = useSource() as unknown as Src;
  const orgs = useOrgs();
  const regions = useRegions();
  const periods = useMemo(() => availablePeriods(src), [src]);
  const [period, setPeriod] = useState<PeriodKey | null>(null);
  const defP = useMemo(() => defaultPeriod(src, periods) ?? periods.at(-1)!, [src, periods]);
  const p = period ?? defP;
  const isProvisional = useMemo(() => (x: PeriodKey) => !periodState(src, x).final, [src]);
  // umumiy filtr — rahbar paneli va statistika bilan bir xil (standart: faqat qabul qilinganlar)
  const [acceptedOnly, setAcceptedOnly] = useDataFilter();
  const [busy, setBusy] = useState<string | null>(null);
  const monitored = useMemo(() => orgs.filter((o) => o.level !== 'national' && o.status === 'active'), [orgs]);
  const historyRaw = useSyncExternalStore(subscribeHistory, readHistoryRaw, () => null);
  const history = useMemo(() => parseHistory(historyRaw), [historyRaw]);

  // eksport sozlamalari oynasi
  const [dlg, setDlg] = useState<{ kind: Kind; format: Format; period: PeriodKey; acceptedOnly: boolean } | null>(null);

  /** Har bir varaq sarlavhasi uchun: filtr, qamrov va ma'lumot holati */
  const sourceLine = (per: PeriodKey, acc: boolean, cov?: { included: number; expected: number }) => {
    const st = periodState(src, per);
    const c = cov ?? { included: acc ? st.accepted : st.sent, expected: st.total };
    return [
      `Ma'lumotlar: ${dataFilterLabel(acc)}`,
      `Qamrov: ${fmtInt(c.included)}/${fmtInt(c.expected)} hisobot`,
      st.final ? "Yakuniy ma'lumot" : `Dastlabki ma'lumot — hisobot yuborish yopilmagan (${fmtInt(acc ? st.accepted : st.sent)}/${fmtInt(st.total)})`,
    ].join(' · ');
  };

  const republic = async (per: PeriodKey, acc: boolean) => {
    const { buildSheet, downloadWorkbook } = await loadExcel();
    const sheets = codesFor(src, per)
      .map((c) => {
        const sd = scopeData(src, per, monitored.map((o) => o.id), acc, [c]);
        const id = [...src.indexes.byOrgPeriodCode.entries()].find(([k]) => k.endsWith(`|${per}|${c}`))?.[1];
        const t = id ? src.template(src.submission(id)!.templateId) : undefined;
        if (!t) return null;
        return { name: c, ws: buildSheet(t, prepare({ template: t, values: sd.data[c] ?? {} }).grid.values, { title: `${c}. ${t.title}`, orgName: 'Respublika bo\'yicha jami', period: periodTitle(per), subtitle: sourceLine(per, acc, sd.coverage) }).ws };
      })
      .filter((x): x is NonNullable<typeof x> => Boolean(x));
    downloadWorkbook(sheets, `Respublika_yigmasi_${per}`);
  };

  const byRegions = async (per: PeriodKey, acc: boolean) => {
    const { XLSX, downloadWorkbook } = await loadExcel();
    const head = ['Hudud', 'Qamrov (hisobot)', ...KPIS.map((k) => `${k.name} (${k.unit})`)];
    let inc = 0;
    let exp = 0;
    const rows = regions.map((r) => {
      const res = scopeKpis(src, per, monitored.filter((o) => o.regionId === r.id), r.population, acc);
      inc += res.coverage.included;
      exp += res.coverage.expected;
      return [r.name, `${res.coverage.included}/${res.coverage.expected}`, ...KPIS.map((d) => (res.kpis[d.code] === null ? '' : Math.round(res.kpis[d.code]! * 100) / 100))];
    });
    const ws = XLSX.utils.aoa_to_sheet([[`Hududlar kesimi — ${periodTitle(per)}`], [sourceLine(per, acc, { included: inc, expected: exp })], [], head, ...rows]);
    downloadWorkbook([{ name: 'Hududlar', ws }], `Hududlar_kesimi_${per}`);
  };

  const discipline = async (per: PeriodKey, acc: boolean) => {
    const { XLSX, downloadWorkbook } = await loadExcel();
    const c = campaignFor(src, per);
    const head = ['Hudud', 'Tashkilot', 'Kutilgan', "O'z vaqtida", 'Intizom %', 'Ball', 'Sifat indeksi'];
    const rr = c ? ratingRows(src, c, monitored) : [];
    const rows = monitored.map((o) => {
      const d = disciplineFor(src, per, [o.id]);
      const r = rr.find((x) => x.org.id === o.id);
      return [regions.find((x) => x.id === o.regionId)?.shortName ?? '', o.name, d.expected, d.onTime, d.expected ? Math.round((d.onTime / d.expected) * 1000) / 10 : '', r?.score ?? '', r?.qi === null || r?.qi === undefined ? '' : Math.round(r.qi * 10) / 10];
    });
    const regionRows = rankRows(regionRating(rr, regions)).map((x) => [
      x.qi === null ? '' : `${x.tied ? '=' : ''}${x.rank}`,
      x.region.name,
      x.orgs,
      x.score === null ? '' : Math.round(x.score * 10) / 10,
      x.qi === null ? '' : Math.round(x.qi * 10) / 10,
      x.onTimePct === null ? '' : Math.round(x.onTimePct),
    ]);
    const note = "Intizom = o'z vaqtida ÷ (yuborilgan + muddati o'tib yuborilmagan); muddati kelmaganlar hisobga olinmaydi";
    downloadWorkbook(
      [
        { name: 'Tashkilotlar', ws: XLSX.utils.aoa_to_sheet([[`Hisobot intizomi — ${periodTitle(per)}`], [sourceLine(per, acc)], [note], [], head, ...rows]) },
        { name: 'Hududlar', ws: XLSX.utils.aoa_to_sheet([[`Hududlar reytingi — ${periodTitle(per)}`], [sourceLine(per, acc)], [], ['#', 'Hudud', 'AKMlar', "O'rtacha ball", 'Sifat indeksi', "O'z vaqtida %"], ...regionRows]) },
      ],
      `Hisobot_intizomi_${per}`,
    );
  };

  const pdf = (per: PeriodKey, acc: boolean) => {
    const all = scopeKpis(src, per, monitored, regions.reduce((a, r) => a + r.population, 0), acc);
    const k = all.kpis;
    const rows = regions.map((r) => ({ r, k: scopeKpis(src, per, monitored.filter((o) => o.regionId === r.id), r.population, acc).kpis }));
    const w = window.open('', '_blank');
    if (!w) return;
    w.document.write(`<!doctype html><html lang="uz"><head><meta charset="utf-8"><title>Respublika yig'masi ${per}</title>
      <style>body{font:12px Inter,Arial,sans-serif;color:#0d0d12;margin:24px}h1{font-size:18px;color:#2563eb}table{border-collapse:collapse;width:100%;margin-top:12px}th,td{border:1px solid #dfe1e7;padding:4px 6px;text-align:right}th:first-child,td:first-child{text-align:left}th{background:#f6f8fa}.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:8px}.k{border:1px solid #e6e8ee;padding:8px;border-radius:8px}.k b{display:block;font-size:16px}</style></head><body>
      <h1>AKM MONITORING — Respublika yig'masi</h1><div>${periodTitle(per)} · ${new Date().toLocaleDateString('ru-RU')}</div><div>${sourceLine(per, acc, all.coverage)}</div>
      <h3>Asosiy ko'rsatkichlar</h3><div class="kpis">${KPIS.map((d) => `<div class="k">${d.name}<b>${k[d.code] === null ? '—' : fmtNum(k[d.code], d.decimals)}${d.unit === '%' ? '%' : ''}</b></div>`).join('')}</div>
      <h3>Hududlar kesimi</h3><table><tr><th>Hudud</th><th>Foydalanuvchilar</th><th>Tashriflar</th><th>Fond</th><th>Aholi qamrovi %</th><th>Sifat indeksi</th></tr>
      ${rows.map(({ r, k: x }) => `<tr><td>${r.name}</td><td>${fmtNum(x.users, 0)}</td><td>${fmtNum(x.visits, 0)}</td><td>${fmtNum(x.fund, 0)}</td><td>${fmtNum(x.coverage, 2)}</td><td>${fmtNum(x.quality, 1)}</td></tr>`).join('')}</table>
      <script>setTimeout(()=>window.print(),300)</script></body></html>`);
    w.document.close();
  };

  const exec = async (kind: Kind, format: Format, per: PeriodKey, acc: boolean) => {
    if (kind === 'rep') await (format === 'PDF' ? pdf : republic)(per, acc);
    else if (kind === 'reg') await byRegions(per, acc);
    else await discipline(per, acc);
  };

  const run = async (key: string, kind: Kind, format: Format, per: PeriodKey, acc = acceptedOnly) => {
    setBusy(key);
    await new Promise((r) => setTimeout(r, 30));
    try {
      await exec(kind, format, per, acc);
      writeHistory([{ id: `${Date.now()}`, kind, format, period: per, acceptedOnly: acc, at: new Date().toISOString() }, ...history]);
    } finally {
      setBusy(null);
    }
  };

  const items: { key: string; kind: Kind; icon: typeof FileText; tone: Tone; format: Format; title: string; desc: string; contents: string[] }[] = [
    {
      key: 'rep',
      kind: 'rep',
      icon: Layers,
      tone: 'blue',
      format: 'XLSX',
      title: "Respublika yig'masi (barcha shakllar, rasmiy format)",
      desc: "Amaldagi Excel ko'rinishida: sarlavhalar, T/r, A-B-D harflari. Filtr va qamrov har varaq sarlavhasida.",
      contents: ['Har bir shakl — alohida varaq', 'Respublika bo\'yicha jami'],
    },
    {
      key: 'reg',
      kind: 'reg',
      icon: MapIcon,
      tone: 'violet',
      format: 'XLSX',
      title: 'Hududlar kesimi (KPI)',
      desc: "14 hudud × barcha KPI — nisbiy ko'rsatkichlar yig'indidan qayta hisoblangan.",
      contents: ['14 qator × barcha KPI', 'Birliklar sarlavhada'],
    },
    {
      key: 'dis',
      kind: 'dis',
      icon: Timer,
      tone: 'green',
      format: 'XLSX',
      title: 'Hisobot intizomi',
      desc: "Har bir AKM: kutilgan/o'z vaqtida, ball, sifat indeksi; hududlar bo'yicha jamlanma.",
      contents: ['Tashkilotlar varag\'i', 'Hududlar varag\'i'],
    },
    {
      key: 'pdf',
      kind: 'rep',
      icon: Printer,
      tone: 'amber',
      format: 'PDF',
      title: "Respublika yig'masi (PDF)",
      desc: 'Chop etish oynasi orqali PDF sifatida saqlash.',
      contents: ["Asosiy ko'rsatkichlar", 'Hududlar kesimi jadvali'],
    },
  ];

  return (
    <div className="space-y-6">
      <PageTitle>Tahliliy hisobotlar</PageTitle>
      {/* ── amallar qatori ── */}
      <div className="flex flex-wrap items-center gap-2.5">
        <PeriodPicker periods={periods} value={p} onChange={setPeriod} provisional={isProvisional} />
        <ProvisionalBadge state={periodState(src, p)} acceptedOnly={acceptedOnly} />
        <span className="hidden items-center gap-1.5 text-[13px] text-muted-foreground md:inline-flex">
          <ShieldCheck className="size-4 text-[var(--tone-green-fg)]" />
          {acceptedOnly ? (
            <>
              Faqat <b className="font-semibold text-foreground">qabul qilingan</b> ma&apos;lumotlar asosida
            </>
          ) : (
            <>
              <b className="font-semibold text-foreground">Barcha yuborilgan</b> hisobotlar asosida
            </>
          )}
        </span>
        <div className="ml-auto flex flex-wrap items-center gap-2.5">
          <DataFilter acceptedOnly={acceptedOnly} onAcceptedOnly={setAcceptedOnly} />
          <Button onClick={() => setDlg({ kind: 'rep', format: 'XLSX', period: p, acceptedOnly })} disabled={busy !== null}>
            <Download /> Eksport
          </Button>
        </div>
      </div>

      {/* ── tayyor hisobotlar ── */}
      <div className="grid gap-4 md:grid-cols-2">
        {items.map((it) => (
          <div key={it.key} className="card-interactive fade-in-up flex min-w-0 flex-col rounded-2xl border bg-card shadow-[var(--shadow-card)]">
            <div className="flex items-start justify-between gap-3 p-5 pb-0">
              <IconTile icon={<it.icon />} tone={it.tone} size="lg" />
              <FormatPill format={it.format} />
            </div>
            <div className="px-5 pt-4">
              <div className="text-[16px] leading-snug font-semibold tracking-[-0.01em]">{it.title}</div>
              <p className="mt-1 line-clamp-2 text-[13.5px] text-muted-foreground">{it.desc}</p>
              <ul className="mt-3 flex flex-wrap gap-1.5">
                {it.contents.map((c) => (
                  <li key={c} className="inline-flex h-[22px] items-center rounded-full bg-secondary px-2 text-[12px] text-muted-foreground">
                    {c}
                  </li>
                ))}
              </ul>
            </div>
            <div className="mt-auto flex items-center justify-between gap-3 px-5 pt-5 pb-5">
              <span className="truncate text-[13px] text-[var(--color-text-faint)]">{periodTitle(p)}</span>
              <span className="flex shrink-0 items-center gap-2">
                <Button size="sm" variant="outline" onClick={() => setDlg({ kind: it.kind, format: it.format, period: p, acceptedOnly })} disabled={busy !== null}>
                  <Settings2 /> Sozlash
                </Button>
                <Button size="sm" disabled={busy !== null} onClick={() => run(it.key, it.kind, it.format, p)}>
                  {busy === it.key ? <Loader2 className="animate-spin" /> : it.format === 'PDF' ? <Printer /> : <Download />} {it.format === 'PDF' ? 'PDF' : 'Yuklab olish'}
                </Button>
              </span>
            </div>
          </div>
        ))}
      </div>

      {/* ── eksport tarixi ── */}
      <Section
        title="Eksport tarixi"
        description="Shu brauzerda yuklab olingan hisobotlar"
        bodyClassName="p-0"
        actions={
          history.length > 0 ? (
            <Button variant="outline" size="sm" onClick={() => writeHistory([])}>
              Tarixni tozalash
            </Button>
          ) : undefined
        }
      >
        {history.length === 0 ? (
          <div className="p-5">
            <EmptyState icon={<History />} title="Hali eksport qilinmagan" description="Yuqoridagi kartalardan birini yuklab oling — u shu ro'yxatda paydo bo'ladi va bir bosishda qayta yuklanadi." className="border-0" />
          </div>
        ) : (
          <div className="overflow-x-auto px-4 pt-4 pb-2">
            <table className="w-full border-separate border-spacing-0 text-[14px]">
              <thead>
                <tr className="[&>th]:h-10 [&>th]:border-y [&>th]:bg-secondary [&>th]:px-3.5 [&>th]:text-[13px] [&>th]:font-medium [&>th]:whitespace-nowrap [&>th]:text-muted-foreground [&>th:first-child]:rounded-l-[10px] [&>th:first-child]:border-l [&>th:last-child]:rounded-r-[10px] [&>th:last-child]:border-r">
                  <th className="text-left">Hisobot</th>
                  <th className="hidden text-left sm:table-cell">Format</th>
                  <th className="text-left">Davr</th>
                  <th className="hidden text-left md:table-cell">Sana</th>
                  <th className="w-12 text-right">
                    <span className="sr-only">Amal</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {history.map((h) => (
                  <tr key={h.id} className="transition-colors hover:[&>td]:bg-secondary/60 [&>td]:border-b [&>td]:px-3.5 [&>td]:py-3 [&:last-child>td]:border-b-0">
                    <td className="max-w-0 min-w-44">
                      <span className="flex min-w-0 items-center gap-2.5">
                        <span className={cn('flex size-8 shrink-0 items-center justify-center rounded-[8px] [&_svg]:size-4', h.format === 'PDF' ? 'bg-[var(--tone-amber-bg)] text-[var(--tone-amber-fg)]' : 'bg-[var(--tone-green-bg)] text-[var(--tone-green-fg)]')}>
                          {h.format === 'PDF' ? <FileText /> : <FileSpreadsheet />}
                        </span>
                        <span className="min-w-0">
                          <span className="block truncate font-medium">{KINDS[h.kind].title}</span>
                          <span className="block truncate text-[12px] text-muted-foreground md:hidden">{fmtDateTime(h.at)}</span>
                        </span>
                      </span>
                    </td>
                    <td className="hidden sm:table-cell">
                      <FormatPill format={h.format} />
                    </td>
                    <td className="whitespace-nowrap">
                      {periodShort(h.period)}
                      <span className="block text-[12px] text-muted-foreground">{h.acceptedOnly === false ? 'yuborilganlar' : 'qabul qilinganlar'}</span>
                    </td>
                    <td className="hidden whitespace-nowrap text-muted-foreground md:table-cell">{fmtDateTime(h.at)}</td>
                    <td className="text-right">
                      <Button variant="outline" size="icon-sm" aria-label="Qayta yuklab olish" title="Qayta yuklab olish" disabled={busy !== null || !periods.includes(h.period)} onClick={() => run(`h-${h.id}`, h.kind, h.format, h.period, h.acceptedOnly ?? true)}>
                        {busy === `h-${h.id}` ? <Loader2 className="animate-spin" /> : <RotateCcw />}
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Section>

      {/* ── eksport sozlamalari oynasi (Trendora "Export Settings") ── */}
      <Dialog open={dlg !== null} onOpenChange={(o) => !o && setDlg(null)}>
        <DialogContent className="sm:max-w-[680px]">
          <DialogHeader>
            <DialogTitle>Eksport sozlamalari</DialogTitle>
            <DialogDescription>Hisobot turi, davr va formatni tanlang.</DialogDescription>
          </DialogHeader>
          {dlg && (
            <div className="-mx-6 grid gap-x-4 gap-y-5 border-t px-6 pt-5 sm:grid-cols-2">
              <Field label="Hisobot turi" hint={KINDS[dlg.kind].hint}>
                <Select value={dlg.kind} onValueChange={(v) => setDlg({ ...dlg, kind: v as Kind, format: KINDS[v as Kind].formats.includes(dlg.format) ? dlg.format : 'XLSX' })}>
                  <SelectTrigger className="h-12 w-full" aria-label="Hisobot turi">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {(Object.keys(KINDS) as Kind[]).map((k) => (
                      <SelectItem key={k} value={k}>
                        {KINDS[k].title}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </Field>
              <Field label="Davr" hint="Yuborilgan hisobot davrlari">
                <Select value={dlg.period} onValueChange={(v) => setDlg({ ...dlg, period: v as PeriodKey })}>
                  <SelectTrigger className="h-12 w-full" aria-label="Davr">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {[...periods].reverse().map((x) => (
                      <SelectItem key={x} value={x}>
                        {periodTitle(x)}
                        {isProvisional(x) && <span className="ml-1 text-[12px] text-[var(--tone-amber-fg)]">· dastlabki</span>}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </Field>
              <Field label="Format" hint={dlg.format === 'PDF' ? 'Chop etish oynasi orqali PDF' : 'Microsoft Excel ish kitobi'}>
                <Select value={dlg.format} onValueChange={(v) => setDlg({ ...dlg, format: v as Format })}>
                  <SelectTrigger className="h-12 w-full" aria-label="Format">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {KINDS[dlg.kind].formats.map((f) => (
                      <SelectItem key={f} value={f}>
                        {f === 'PDF' ? 'PDF (chop etish)' : 'Excel (.xlsx)'}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </Field>
              <Field label="Ma'lumotlar manbai" hint="Rasmiy raqamlar — faqat qabul qilinganlar. Filtr va qamrov har bir varaq sarlavhasiga yoziladi.">
                <Select value={dlg.acceptedOnly ? 'accepted' : 'sent'} onValueChange={(v) => setDlg({ ...dlg, acceptedOnly: v === 'accepted' })}>
                  <SelectTrigger className="h-12 w-full" aria-label="Ma'lumotlar manbai">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="accepted">Faqat qabul qilinganlar</SelectItem>
                    <SelectItem value="sent">Barcha yuborilganlar</SelectItem>
                  </SelectContent>
                </Select>
              </Field>
            </div>
          )}
          <DialogFooter>
            <Button variant="outline" onClick={() => setDlg(null)}>
              Bekor qilish
            </Button>
            <Button
              disabled={!dlg || busy !== null}
              onClick={() => {
                if (!dlg) return;
                const d = dlg;
                setDlg(null);
                run('dlg', d.kind, d.format, d.period, d.acceptedOnly);
              }}
            >
              <Download /> Eksport qilish
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}

function FormatPill({ format }: { format: Format }) {
  return (
    <span
      className={cn(
        'inline-flex h-[22px] shrink-0 items-center gap-1.5 rounded-full px-2 text-[12px] font-medium',
        format === 'PDF' ? 'bg-[var(--tone-amber-bg)] text-[var(--tone-amber-fg)]' : 'bg-[var(--tone-green-bg)] text-[var(--tone-green-fg)]',
      )}
    >
      <span className={cn('size-1.5 rounded-full', format === 'PDF' ? 'bg-[var(--status-mid)]' : 'bg-[var(--status-good)]')} />
      {format}
    </span>
  );
}

function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <div className="min-w-0 space-y-1.5">
      <Label className="text-[13px] font-medium text-muted-foreground">{label}</Label>
      {children}
      {hint && <p className="text-[12.5px] text-[var(--color-text-faint)]">{hint}</p>}
    </div>
  );
}
