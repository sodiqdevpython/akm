'use client';

// Viloyat AKM: tuman (shahar) AKMlarining joriy e'lon bo'yicha holati va hudud bo'yicha avtomatik yig'ilgan jami.

import { useMemo, useState } from 'react';
import { AlertTriangle, Award, Building2, CheckCircle2, Download, Info, MapPinned } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { FilterTabs } from '@/components/common/FilterTabs';
import { Switch } from '@/components/ui/switch';
import { PageHeader, Section } from '@/components/common/PageHeader';
import { KpiCard } from '@/components/common/KpiCard';
import { DataTable, type Column } from '@/components/common/DataTable';
import { EmptyState, PageSkeleton, ProgressLine } from '@/components/common/states';
import { ScoreBadge, STATUS_DOT, TONE } from '@/components/common/badges';
import { Bar, Callout, OrgAvatar } from '@/components/common/visual';
import { AggregateView, useAggregate } from '@/components/stats/AggregateView';
import { useCampaignResults, useCurrentOrg, useOrgActiveCampaign, useOrgs, useSource } from '@/services/hooks';
import { effectiveDeadline } from '@/services/api';
import { aggregate } from '@/services/stats';
import { fmtDateTime, fmtNum, fmtPct } from '@/lib/format';
import { periodTitle } from '@/lib/periods';
import { useT } from '@/lib/i18n/react';
import { cn } from '@/lib/utils';
import type { WorkSheet } from 'xlsx';
import type { Organization } from '@/types';
import type { OrgCampaignResult } from '@/services/evaluation';

// xlsx og'ir (~400 KB) — faqat yuklab olish bosilganda yuklanadi
const loadExcel = () => Promise.all([import('@/lib/excel/report'), import('xlsx')]).then(([report, XLSX]) => ({ ...report, XLSX }));

const SENT = ['submitted', 'in_review', 'accepted'];

export default function RegionPage() {
  const t = useT();
  const org = useCurrentOrg();
  const src = useSource();
  const campaign = useOrgActiveCampaign(org?.id);
  const orgs = useOrgs();
  const [codeSel, setCode] = useState('');
  const [withRegional, setWithRegional] = useState(false);

  const districts = useMemo(() => (org ? orgs.filter((o) => o.parentId === org.id && o.status === 'active').sort((a, b) => a.shortName.localeCompare(b.shortName, 'uz')) : []), [orgs, org]);
  const all = useMemo(() => (org ? [org, ...districts] : []), [org, districts]);
  const { results, ready, progress } = useCampaignResults(campaign?.id, all.map((o) => o.id));
  const aggOrgs = withRegional ? all : districts;
  const codes = useMemo(() => (campaign ? campaign.templateIds.map((x) => src.template(x.templateId)!.code) : []), [campaign, src]);
  // tanlanmagan bo'lsa (yoki shakl e'londa yo'q) — e'londagi birinchi shakl
  const code = codes.includes(codeSel) ? codeSel : (codes[0] ?? '');
  const agg = useAggregate(campaign, code, aggOrgs);

  if (!org) return <PageSkeleton />;
  if (org.level !== 'region') return <EmptyState title="Bu bo'lim faqat viloyat AKM uchun" icon={<MapPinned />} />;
  if (!campaign) return <EmptyState title="Faol hisobot yuborish yo'q" description="Yangi hisobot yuborish chiqqanda tuman AKMlarining holati shu yerda ko'rinadi." icon={<MapPinned />} />;

  type Row = { org: Organization; r: OrgCampaignResult | undefined };
  const codeOrder = (c: string) => {
    const i = codes.indexOf(c);
    return i < 0 ? codes.length : i;
  };
  const rows: Row[] = all.map((o) => ({ org: o, r: results.get(o.id) }));

  // tuman AKMlari bo'yicha qisqa ko'rsatkichlar
  const dRes = districts.map((o) => results.get(o.id)).filter((r): r is OrgCampaignResult => Boolean(r));
  const complete = dRes.filter((r) => r.total > 0 && r.submitted >= r.total).length;
  const lagging = dRes.filter((r) => r.submitted < r.total).length;
  const scoredD = dRes.filter((r) => r.score);
  const avgScore = scoredD.length ? scoredD.reduce((a, r) => a + r.score!.total, 0) / scoredD.length : null;
  const sentForms = dRes.reduce((a, r) => a + r.submitted, 0);
  const totalForms = dRes.reduce((a, r) => a + r.total, 0);

  const columns: Column<Row>[] = [
    {
      key: 'org',
      header: 'Tashkilot',
      cell: (x) => (
        <span className="flex min-w-0 items-center gap-2.5">
          <OrgAvatar name={x.org.shortName} />
          <span className="min-w-0">
            <span className={cn('block truncate font-medium', x.org.id === org.id && 'font-semibold')}>{x.org.shortName}</span>
            <span className="block truncate text-[12.5px] text-muted-foreground">{x.org.id === org.id ? 'viloyat AKM' : x.org.type}</span>
          </span>
        </span>
      ),
      sort: (x) => x.org.shortName,
      exportValue: (x) => x.org.name,
    },
    {
      key: 'forms',
      header: 'Shakllar holati',
      cell: (x) => (
        <div className="flex flex-wrap gap-1">
          {/* hisobot yuborish tartibida (har qatorda bir xil joyda) — ko'z bilan solishtirish oson */}
          {[...(x.r?.parts ?? [])].sort((a, b) => codeOrder(a.code) - codeOrder(b.code)).map((p) => (
            <span key={p.code} className="inline-flex h-5 items-center gap-1 rounded-full border bg-card px-1.5 text-[11px] font-medium tabular" title={`${p.code}: ${t(`status.${p.status}`)}`}>
              <span className={cn('size-1.5 rounded-full', STATUS_DOT[p.status])} />
              {p.code}
            </span>
          ))}
        </div>
      ),
      exportValue: (x) => x.r?.parts.map((p) => `${p.code}:${p.status}`).join(' ') ?? '',
      hideBelow: 'md',
    },
    {
      key: 'sent',
      header: 'Yuborilgan',
      cell: (x) =>
        x.r ? (
          <span className="flex min-w-24 items-center gap-2">
            <Bar value={x.r.total ? x.r.submitted / x.r.total : 0} tone={x.r.submitted >= x.r.total ? 'good' : x.r.submitted / Math.max(1, x.r.total) >= 0.5 ? 'primary' : 'mid'} className="w-16" />
            <span className="text-[13px] tabular">
              {x.r.submitted}/{x.r.total}
            </span>
          </span>
        ) : (
          '—'
        ),
      sort: (x) => (x.r ? x.r.submitted / Math.max(1, x.r.total) : null),
      exportValue: (x) => x.r?.submitted ?? '',
    },
    {
      key: 'fill',
      header: "To'ldirilgan",
      align: 'right',
      cell: (x) => <span className="tabular">{fmtPct((x.r?.completeness ?? 0) * 100, 0)}</span>,
      sort: (x) => x.r?.completeness,
      exportValue: (x) => Math.round((x.r?.completeness ?? 0) * 100),
      hideBelow: 'lg',
    },
    { key: 'score', header: 'Ball', align: 'right', cell: (x) => <ScoreBadge score={x.r?.score?.total ?? null} />, sort: (x) => x.r?.score?.total, exportValue: (x) => x.r?.score?.total ?? '' },
    {
      key: 'deadline',
      header: 'Muddat',
      cell: (x) => <span className="whitespace-nowrap text-muted-foreground tabular">{fmtDateTime(effectiveDeadline(campaign, x.org.id))}</span>,
      hideBelow: 'xl',
      exportValue: (x) => fmtDateTime(effectiveDeadline(campaign, x.org.id)),
    },
  ];

  const download = async () => {
    const { XLSX, buildSheet, downloadWorkbook } = await loadExcel();
    const sheets: { name: string; ws: WorkSheet }[] = [];
    const overview = [['Tashkilot', 'Yuborilgan', 'Jami shakl', 'Ball'], ...rows.map((x) => [x.org.name, x.r?.submitted ?? 0, x.r?.total ?? 0, x.r?.score?.total ?? ''])];
    sheets.push({ name: "Umumiy ko'rinish", ws: XLSX.utils.aoa_to_sheet(overview) });
    for (const c of codes) {
      for (const [label, set] of [
        ['TAKM jami', districts],
        ['Hudud jami', all],
        ['Viloyat AKM', [org]],
      ] as const) {
        const a = aggregate(src, campaign, c, set.map((o) => o.id));
        if (!a.template) continue;
        const { ws } = buildSheet(a.template, a.values, {
          title: `${a.template.code}. ${a.template.title} — ${org.name.replace(' AKM', '')}: ${label}`,
          period: periodTitle(campaign.period),
          subtitle: `Qabul qilingan hisobotlar: ${a.included.length}/${set.length}`,
        });
        sheets.push({ name: `${c} ${label}`, ws });
      }
    }
    downloadWorkbook(sheets, `${org.shortName.replace(/\s+/g, '_')}_AKM_va_TAKMlar_${campaign.period}`);
  };

  // shakllar bo'yicha: nechta tuman AKM yuborgan (Trendora segmentatsiya chiziqlari)
  const formShare = codes.map((c) => {
    const sentN = dRes.filter((r) => r.parts.some((p) => p.code === c && SENT.includes(p.status))).length;
    return { code: c, title: campaign.templateIds.map((x) => src.template(x.templateId)).find((tt) => tt?.code === c)?.title ?? '', sent: sentN, share: districts.length ? sentN / districts.length : 0 };
  });
  // tuman AKMlari reytingi (ball bo'yicha)
  const ranking = districts
    .map((o) => ({ org: o, score: results.get(o.id)?.score?.total ?? null }))
    .filter((x): x is { org: Organization; score: number } => x.score !== null)
    .sort((a, b) => b.score - a.score);

  return (
    <div className="space-y-6">
      <PageHeader
        title={org.name}
        // e'lon nomi odatda davrni o'z ichiga oladi ("2026-yil 1-yarim yillik hisoboti") — takrorlamaymiz
        description={`${campaign.title.includes(periodTitle(campaign.period)) ? campaign.title : `${campaign.title} · ${periodTitle(campaign.period)}`} — ${districts.length} ta tuman (shahar) AKM hisobot topshirish holati va avtomatik yig'ilgan jami.`}
        actions={
          <Button onClick={download} disabled={!ready}>
            <Download /> Excel&apos;da yuklab olish
          </Button>
        }
      />

      <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
        <KpiCard label="Tuman AKMlari" value={districts.length} sub={`${org.shortName} tarkibida`} icon={<Building2 />} />
        <KpiCard
          label="To'liq yuborgan"
          value={ready ? `${complete}/${districts.length}` : '…'}
          sub={ready ? `${sentForms}/${totalForms} ta shakl yuborilgan` : 'hisoblanmoqda…'}
          icon={<CheckCircle2 />}
          accent="green"
          progress={ready && districts.length ? complete / districts.length : null}
        />
        <KpiCard label="Ortda qolayotgan" value={ready ? lagging : '…'} sub={lagging ? "hali to'liq yubormagan" : "hamma o'z vaqtida"} icon={<AlertTriangle />} accent={lagging ? 'amber' : 'slate'} tone={ready && lagging ? 'warn' : undefined} />
        <KpiCard label="O'rtacha ball" value={avgScore === null ? '—' : fmtNum(avgScore, 1)} sub="tuman AKMlari bo'yicha" icon={<Award />} accent="violet" />
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <Section title="Shakllar bo'yicha yuborilganlik" description="Har bir shaklni yuborgan tuman AKMlari ulushi">
          {!ready ? (
            // ro'yxat balandligi oldindan band — hisob tugaganda sahifa sakramaydi
            <div className="min-h-[400px]">
              <ProgressLine value={progress} />
            </div>
          ) : (
            <ul className="space-y-4">
              {formShare.map((f) => (
                <li key={f.code}>
                  <div className="flex items-center justify-between gap-3 text-[14px]">
                    <span className="flex min-w-0 items-center gap-2">
                      <span className="font-medium tabular">{f.code}</span>
                      <span className="truncate text-muted-foreground">{f.title}</span>
                    </span>
                    <span className="shrink-0 text-[13px] text-muted-foreground tabular">
                      {f.sent}/{districts.length}
                    </span>
                  </div>
                  <Bar value={f.share} tone={f.share >= 1 ? 'good' : f.share >= 0.5 ? 'primary' : 'mid'} className="mt-2" />
                </li>
              ))}
            </ul>
          )}
        </Section>
        <Section title="Tuman AKMlari reytingi" description="Joriy hisobot yuborish bo'yicha kutilayotgan ball">
          {!ready ? (
            // ro'yxat balandligi oldindan band — hisob tugaganda sahifa sakramaydi
            <div className="min-h-[400px]">
              <ProgressLine value={progress} />
            </div>
          ) : ranking.length === 0 ? (
            <EmptyState title="Hali ball yo'q" description="Tuman AKMlari hisobot yuborgach reyting shu yerda ko'rinadi." icon={<Award />} className="border-0 py-8" />
          ) : (
            <ol className="space-y-3">
              {ranking.slice(0, 8).map((x, i) => (
                <li key={x.org.id} className="flex items-center gap-3">
                  <span className={cn('flex size-6 shrink-0 items-center justify-center rounded-full text-[12px] font-semibold tabular', i < 3 ? TONE.violet : TONE.slate)}>{i + 1}</span>
                  <OrgAvatar name={x.org.shortName} />
                  <span className="min-w-0 flex-1">
                    <span className="flex items-center justify-between gap-2 text-[14px]">
                      <span className="truncate font-medium">{x.org.shortName}</span>
                      <span className="shrink-0 text-[13px] text-muted-foreground tabular">{fmtNum(x.score, 1)}</span>
                    </span>
                    <Bar value={x.score / 100} tone="auto" className="mt-1.5 h-1.5" />
                  </span>
                </li>
              ))}
              {ranking.length > 8 && <li className="pl-9 text-[12.5px] text-muted-foreground">yana {ranking.length - 8} ta — jadvalda</li>}
            </ol>
          )}
        </Section>
      </div>

      <Section title="Tuman AKMlari holati" description="Har bir tashkilotning shakllari, yuborilganlik ulushi va kutilayotgan bali">
        {!ready && <ProgressLine value={progress} className="mb-3" />}
        <DataTable rows={rows} columns={columns} rowKey={(x) => x.org.id} loading={!ready && results.size === 0} searchText={(x) => x.org.name} exportName="hudud_holati" pageSize={20} />
      </Section>

      <Section
        title="Hudud bo'yicha avtomatik yig'ilgan jami"
        description="Faqat o'qish. Qiymatlar qabul qilingan hisobotlardan yig'iladi — qo'lda kiritilmaydi."
        actions={
          <label className="flex h-8 cursor-pointer items-center gap-2 rounded-[8px] border border-input bg-card px-2.5 text-[13px] font-medium shadow-[var(--shadow-xs)]">
            <Switch checked={withRegional} onCheckedChange={setWithRegional} size="sm" aria-label="Viloyat AKMni ham qo'shish (hudud jami)" />
            <span className="hidden sm:inline">{withRegional ? 'Hudud jami (viloyat AKM + tumanlar)' : 'Tuman AKMlari jami'}</span>
            <span className="sm:hidden">{withRegional ? 'Hudud jami' : 'Tumanlar'}</span>
          </label>
        }
      >
        <FilterTabs
          value={code}
          onValueChange={setCode}
          label="Hisobot shakli"
          className="mb-4 h-auto flex-wrap justify-start"
          itemClassName="h-8 tabular"
          options={codes.map((c) => ({ value: c, label: c }))}
        />
        {agg && (
          <Callout tone={agg.missing.length ? 'warning' : 'info'} icon={agg.missing.length ? <AlertTriangle /> : <Info />} className="mb-3 py-2.5">
            Yig&apos;indiga kirdi: <b className="tabular">{agg.included.length}/{aggOrgs.length}</b> ta tashkilot
            {agg.missing.length > 0 && ` · qabul qilinmagan: ${agg.missing.map((id) => orgs.find((o) => o.id === id)?.shortName).join(', ')}`}
          </Callout>
        )}
        <AggregateView agg={agg} />
      </Section>
    </div>
  );
}
