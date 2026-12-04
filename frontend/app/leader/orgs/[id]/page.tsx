'use client';

// R3. AKM kartasi (Trendora) — profil kartasi, asosiy ko'rsatkichlar dinamikasi (silliq grafik), ball tarixi,
// bino/rahbar ma'lumotlari va oxirgi hisobotlar.

import { useMemo } from 'react';
import Link from 'next/link';
import { useParams, useRouter } from 'next/navigation';
import { ArrowDownRight, ArrowLeft, ArrowUpRight, Armchair, Award, Building2, ChevronRight, FileText, Mail, MapPin, Maximize2, Monitor, Phone, Send, UserRound, Wifi } from 'lucide-react';
import { cn } from '@/lib/utils';
import { Button } from '@/components/ui/button';
import { Section } from '@/components/common/PageHeader';
import { EmptyState, ErrorState, PageSkeleton } from '@/components/common/states';
import { ScoreBadge, StatusBadge } from '@/components/common/badges';
import { ProgressRing } from '@/components/common/visual';
import { StoredImg } from '@/components/common/StoredImg';
import { Legend, SERIES } from '@/components/charts/chart-kit';
import { UzMap } from '@/components/map/UzMap';
import { EntityHeader } from '@/components/leader/EntityHeader';
import { SmoothChart } from '@/components/leader/SmoothChartLazy';
import { DeltaPill } from '@/components/leader/DeltaPill';
import { useAllOrgSubmissions, useDeferred, useOrg, useRegions, useSource } from '@/services/hooks';
import { availablePeriods, campaignFor, isCampaignFinal, nowOf, orgGrid, orgQuality, type Src } from '@/services/analytics';
import { subScore } from '@/services/evaluation';
import { scoreTone } from '@/lib/scoring';
import { fmtDate, fmtDateTime, fmtInt, fmtNum } from '@/lib/format';
import { periodicityOf, periodShort } from '@/lib/periods';
import { profileCompleteness } from '@/lib/profile';

const SENT = ['submitted', 'in_review', 'accepted'];
const IND_SERIES = [
  { key: 'users', name: 'Foydalanuvchilar', color: SERIES[0] },
  { key: 'visits', name: 'Tashriflar', color: SERIES[1] },
  { key: 'loans', name: 'Berilgan resurslar', color: SERIES[2], area: false },
];

export default function OrgCardPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const org = useOrg(id);
  const src = useSource() as unknown as Src;
  const regions = useRegions();
  const subs = useAllOrgSubmissions(id);

  const series = useDeferred(() => {
    const qs = availablePeriods(src).filter((p) => p.includes('Q'));
    const ind = qs.map((q) => ({
      period: periodShort(q),
      users: (orgGrid(src, q, id, 'J2', false)?.['1']?.jami as number) ?? null,
      visits: (orgGrid(src, q, id, 'J3', false)?.['1']?.jami as number) ?? null,
      loans: (orgGrid(src, q, id, 'J3', false)?.['2']?.jami as number) ?? null,
    }));
    const scores = availablePeriods(src).map((p) => {
      const c = campaignFor(src, p);
      return { period: periodShort(p), kind: periodicityOf(p), final: c ? isCampaignFinal(c, nowOf(src)) : true, score: c ? orgQuality(src, c, id).score : null };
    });
    return { ind, scores };
  }, [src, id]);

  const latest = useMemo(
    () => [...subs].filter((s) => SENT.includes(s.status)).sort((a, b) => (b.submittedAt ?? '').localeCompare(a.submittedAt ?? '')).slice(0, 10),
    [subs],
  );

  if (!org) return <ErrorState title="Tashkilot topilmadi" />;
  if (!series.value) return <PageSkeleton />;
  const p = org.profile;
  const mainPhoto = p.photos.find((x) => x.isMain) ?? p.photos[0];
  const region = regions.find((r) => r.id === org.regionId);
  const profile = profileCompleteness(org);
  const scored = series.value.scores.filter((s) => s.score !== null);
  const lastScore = scored.at(-1) ?? null;
  // o'zgarish — shu davriylikdagi oldingi e'lon bilan (H1 ↔ H1, chorak ↔ chorak); ochiq e'lon uchun ko'rsatilmaydi
  const prevScore = lastScore && lastScore.final ? scored.filter((s) => s !== lastScore && s.kind === lastScore.kind).at(-1) ?? null : null;
  const scoreDelta = lastScore && prevScore ? lastScore.score! - prevScore.score! : null;
  const sentCount = subs.filter((s) => SENT.includes(s.status)).length;
  const acceptedCount = subs.filter((s) => s.status === 'accepted').length;
  const indWith = series.value.ind.filter((x) => x.users !== null);
  const lastInd = indWith.at(-1) ?? null;
  const prevInd = indWith.at(-2) ?? null;
  const usersDelta = lastInd?.users && prevInd?.users ? (lastInd.users / prevInd.users - 1) * 100 : null;
  const lastScoreIdx = series.value.scores.reduce((acc, s, i) => (s.score !== null ? i : acc), -1);

  return (
    <div className="space-y-6">
      <EntityHeader
        avatarName={org.shortName}
        name={org.name}
        chips={[
          { label: org.type, tone: org.level === 'region' ? 'blue' : 'violet', icon: <Building2 /> },
          ...(region ? [{ label: region.shortName, tone: 'slate' as const, icon: <MapPin /> }] : []),
          { label: `Profil ${profile.pct}%`, tone: profile.pct >= 100 ? ('green' as const) : ('amber' as const) },
        ]}
        meta={[
          { icon: <MapPin />, text: `${p.address.district}, ${p.address.street}` },
          ...(p.contacts.phones[0] ? [{ icon: <Phone />, text: p.contacts.phones.join(', ') }] : []),
          ...(p.contacts.email ? [{ icon: <Mail />, text: p.contacts.email }] : []),
        ]}
        back={
          <Button variant="outline" onClick={() => router.push(`/leader/regions/${org.regionId}`)}>
            <ArrowLeft /> {region?.shortName}
          </Button>
        }
        aside={<ProgressRing value={profile.pct / 100} size={76} stroke={7} sub="profil" tone="primary" />}
        stats={[
          {
            icon: <Award />,
            tone: 'blue',
            label: 'Oxirgi ball',
            value: lastScore ? fmtNum(lastScore.score, 1) : '—',
            sub: lastScore ? `${lastScore.period}${lastScore.final ? '' : ' · dastlabki'}` : "hali baholanmagan",
          },
          {
            icon: scoreDelta !== null && scoreDelta < 0 ? <ArrowDownRight /> : <ArrowUpRight />,
            tone: scoreDelta === null || Math.abs(scoreDelta) < 0.1 ? 'slate' : scoreDelta > 0 ? 'green' : 'rose',
            label: "Ball o'zgarishi",
            value: scoreDelta === null ? '—' : `${scoreDelta > 0 ? '+' : ''}${fmtNum(scoreDelta, 1)}`,
            sub: prevScore ? `${prevScore.period} bilan` : lastScore && !lastScore.final ? "hisobot yuborish yopilgach" : undefined,
          },
          { icon: <Send />, tone: 'violet', label: 'Yuborilgan hisobotlar', value: sentCount, sub: `jami ${subs.length} ta shakldan` },
          { icon: <FileText />, tone: 'green', label: 'Qabul qilingan', value: acceptedCount, sub: sentCount ? `${fmtNum((acceptedCount / sentCount) * 100, 0)}% yuborilganlardan` : undefined },
        ]}
      />

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
        <Section title="Asosiy ko'rsatkichlar dinamikasi" description="Choraklar bo'yicha, yuborilgan hisobotlar asosida">
          <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1">
              <span className="text-[28px] leading-none font-semibold tracking-[-0.02em] tabular">{lastInd?.users === null || lastInd?.users === undefined ? '—' : fmtInt(lastInd.users)}</span>
              {usersDelta !== null && <DeltaPill value={usersDelta} />}
              <span className="text-[13px] text-muted-foreground">foydalanuvchi · {lastInd?.period ?? ''}</span>
            </div>
            <Legend items={IND_SERIES.map((x) => ({ label: x.name, color: x.color }))} />
          </div>
          <SmoothChart data={series.value.ind} xKey="period" series={IND_SERIES} highlight={lastInd?.period ?? null} height={280} format={(v) => fmtInt(v)} />
        </Section>
        <Section title="Ball tarixi" description="Har bir hisobot yuborish bo'yicha umumiy ball (100 dan)">
          <div className="flex h-[300px] items-end gap-2 overflow-x-auto pb-1">
            {series.value.scores.map((s, i) => {
              const tone = s.score === null ? null : scoreTone(s.score);
              const last = i === lastScoreIdx;
              return (
                <div key={s.period} className={cn('flex h-full min-w-11 flex-1 flex-col items-center justify-end gap-2 rounded-xl px-1 pt-2 pb-1.5', last && 'bg-[linear-gradient(180deg,color-mix(in_oklab,var(--brand),transparent_86%),color-mix(in_oklab,var(--brand),transparent_97%))]')}>
                  <ScoreBadge score={s.score} />
                  <div className="flex w-full max-w-9 flex-1 items-end overflow-hidden rounded-[8px] bg-[var(--chart-grid)]">
                    <div
                      className={cn('w-full rounded-[8px] transition-[height] duration-500', tone === 'good' ? 'bg-[var(--status-good)]' : tone === 'mid' ? 'bg-[var(--status-mid)]' : tone === 'bad' ? 'bg-[var(--status-bad)]' : 'bg-transparent')}
                      style={{ height: `${Math.max(0, Math.min(100, s.score ?? 0))}%` }}
                    />
                  </div>
                  <span className={cn('text-[11.5px] whitespace-nowrap', last ? 'font-semibold text-foreground' : 'text-muted-foreground')}>{s.period}</span>
                </div>
              );
            })}
          </div>
        </Section>
      </div>

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.6fr)]">
        <Section title="Profil" description="Bino, rahbar va joylashuv">
          <div className="space-y-4 text-sm">
            {mainPhoto && (
              <StoredImg src={mainPhoto.url} alt={mainPhoto.caption} className="aspect-[16/9] w-full rounded-xl border object-cover" />
            )}
            <div className="flex items-center gap-3 rounded-xl border bg-[var(--color-subtle)] p-3">
              <div className="size-11 shrink-0 overflow-hidden rounded-full border bg-card">
                {p.director.photoUrl ? <StoredImg src={p.director.photoUrl} alt="" className="size-full object-cover" /> : <UserRound className="m-2.5 size-5 text-muted-foreground" />}
              </div>
              <div className="min-w-0">
                <div className="truncate text-[14px] font-medium">{p.director.fullName || '—'}</div>
                <div className="truncate text-[12.5px] text-muted-foreground">
                  {p.director.position}
                  {p.director.appointedAt && ` · ${fmtDate(p.director.appointedAt)} dan`}
                </div>
              </div>
            </div>
            <div className="grid grid-cols-2 gap-2.5">
              {(
                [
                  [Maximize2, 'Maydon', p.building.areaM2 ? `${fmtInt(p.building.areaM2)} m²` : '—'],
                  [Armchair, "O'rindiq", fmtInt(p.building.seats)],
                  [Monitor, 'Kompyuter', fmtInt(p.building.computers)],
                  [Wifi, 'Wi-Fi', p.building.wifi ? 'bor' : "yo'q"],
                ] as const
              ).map(([I, l, v]) => (
                <div key={l} className="min-w-0 rounded-xl border bg-card px-3 py-2.5 shadow-[var(--shadow-xs)]">
                  <div className="flex items-center gap-1.5 text-[var(--color-text-faint)]">
                    <I className="size-3.5 shrink-0" />
                    <span className="mono-label truncate">{l}</span>
                  </div>
                  <div className="mt-1 text-[16px] font-semibold tabular">{v}</div>
                </div>
              ))}
            </div>
            {p.location && (
              <div className="rounded-xl border bg-[var(--color-subtle)] p-2">
                <UzMap regions={regions} focusRegion={org.regionId} fill={(rid) => (rid === org.regionId ? 'var(--color-primary-soft)' : undefined)} labels={false} pins={[{ id: org.id, ...p.location, label: org.shortName }]} height={220} />
              </div>
            )}
          </div>
        </Section>
        <Section title="Oxirgi hisobotlar" description="Faqat o'qish rejimida ochiladi" bodyClassName="p-0">
          {latest.length === 0 ? (
            <div className="p-5">
              <EmptyState title="Yuborilgan hisobot yo'q" icon={<FileText />} className="border-0" />
            </div>
          ) : (
            <ul className="divide-y">
              {latest.map((s) => (
                <li key={s.id}>
                  <Link href={`/leader/reports/${s.id}`} className="group flex items-center gap-3 px-5 py-3 transition-colors hover:bg-secondary/60">
                    <span className="flex h-9 min-w-11 shrink-0 items-center justify-center rounded-[10px] bg-[var(--color-primary-soft)] px-2 text-[12px] font-semibold text-[var(--color-primary-hex)] tabular">{src.template(s.templateId)?.code}</span>
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-[14px] font-medium">{src.template(s.templateId)?.title}</span>
                      <span className="block truncate text-[12.5px] text-muted-foreground">
                        {periodShort(src.campaign(s.campaignId)!.period)} · {fmtDateTime(s.submittedAt)}
                      </span>
                    </span>
                    <span className="hidden sm:inline-flex">
                      <StatusBadge status={s.status} />
                    </span>
                    <ScoreBadge score={subScore(src, s)} />
                    <ChevronRight className="size-4 shrink-0 text-[var(--color-text-faint)] transition group-hover:translate-x-0.5 group-hover:text-foreground" />
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Section>
      </div>
    </div>
  );
}
