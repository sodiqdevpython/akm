'use client';

// Bitta AKM sahifasi: birinchi tab — «Pasport» (to'liq kenglikda), qolgan tablarda qo'shimcha ma'lumotlar.

import { useMemo, useState } from 'react';
import Link from 'next/link';
import { Archive, ArchiveRestore, Award, ExternalLink, History, Images, KeyRound, MapPin, MoreHorizontal, MoveRight, Pencil, Users } from 'lucide-react';
import { toast } from 'sonner';
import { Button } from '@/components/ui/button';
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from '@/components/ui/dropdown-menu';
import { Tabs, TabsContent } from '@/components/ui/tabs';
import { ScoreBadge, StatusBadge } from '@/components/common/badges';
import { Count, LineTabsList, LineTabsTrigger } from '@/components/common/LineTabs';
import { Section } from '@/components/common/PageHeader';
import { EmptyState, ErrorState, PageSkeleton } from '@/components/common/states';
import { StoredImg } from '@/components/common/StoredImg';
import { Bar, OrgAvatar, ProgressRing } from '@/components/common/visual';
import { OrgMap } from '@/components/map/OrgMap';
import { PassportSheet } from '@/components/passport/PassportSheet';
import { usePassport, usePassportEditor } from '@/components/passport/usePassport';
import { ProfileEditor, SECTIONS, type SectionId } from '@/components/profile/ProfileEditor';
import { fmtDateTime } from '@/lib/format';
import { mapLink } from '@/lib/passport';
import { profileCompleteness } from '@/lib/profile';
import { periodShort } from '@/lib/periods';
import { orgsApi } from '@/services/api';
import { orgCampaignResult, subScore } from '@/services/evaluation';
import { useAllOrgSubmissions, useCampaigns, useCurrentOrg, useOrg, useSource } from '@/services/hooks';
import { confirmOrganization } from '@/services/passports';
import { useDb } from '@/services/store';
import { AccuracyStatus, useAccuracyConfirm } from './Accuracy';
import type { OrgLinks } from './AreaPassport';
import { Chip, Crumbs, FullscreenButton, LEVEL_LABEL, OrgStatusPill, Sigla, type Crumb } from './parts';

/** Profil bo'limlari sahifaning o'z tablari sifatida chiqadi — suratlar va bino ma'lumoti ichkarida yashirinib qolmasin */
const PROFILE_TABS: SectionId[] = ['photos', 'building', 'basic', 'director', 'address', 'contacts', 'social', 'points'];
/** hamma tab bitta qatorga sig'ishi uchun qisqa nomlar */
const SHORT: Partial<Record<SectionId, string>> = { address: 'Manzil', contacts: 'Aloqa', history: "O'zgarishlar" };
const label = (id: SectionId) => SHORT[id] ?? SECTIONS.find((s) => s.id === id)?.label;
/** ochib ko'rish mumkin bo'lgan (yuborilgan) hisobotlar */
const SENT = ['submitted', 'in_review', 'accepted'];
const isProfileTab = (tab: string): tab is SectionId => SECTIONS.some((s) => s.id === tab);

/** Yuborilgan hisobot qayerda ochiladi */
const REPORT_PATH = { manager: '/manager/review', leader: '/leader/reports', akm: '/akm/reports' } as const;

/**
 * `viewer`: boshqaruvchi — tahrir va amallar; rahbar — faqat o'qish; AKM — o'z tashkilotini tasdiqlab tahrirlaydi, viloyat AKM
 * tumaninikini faqat o'qiydi. Ball va foydalanuvchilar AKMga ko'rsatilmaydi.
 */
export function OrgPage({ id, viewer, links, onMove }: { id: string; viewer: keyof typeof REPORT_PATH; links: Partial<OrgLinks>; onMove?: () => void }) {
  const org = useOrg(id);
  const own = useCurrentOrg();
  const akm = viewer === 'akm';
  const owner = akm && own?.id === id;
  const manager = viewer === 'manager';
  const readOnly = !manager && !owner;
  const src = useSource();
  const users = useDb((s) => s.users);
  const campaigns = useCampaigns();
  const subs = useAllOrgSubmissions(id);
  const { data: passport, error, reload, replace } = usePassport('organization', id);
  const accuracy = useAccuracyConfirm();
  const editor = usePassportEditor(passport, !readOnly && Boolean(passport?.blocks.length), replace, reload, owner ? accuracy.ask : undefined);
  const [confirming, setConfirming] = useState(false);
  const confirmAll = async () => {
    if (!(await accuracy.ask())) return;
    setConfirming(true);
    try {
      await confirmOrganization(id);
      reload();
      toast.success("Ma'lumotlar tasdiqlandi");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Tasdiqlab bo'lmadi", { duration: 8000 });
    } finally {
      setConfirming(false);
    }
  };
  const [tab, setTab] = useState('passport');
  // profil bo'limi bir marta ochilgach joyida turadi: boshqa tabga o'tilganda saqlanmagan tahrir yo'qolmaydi
  const [section, setSection] = useState<SectionId | null>(null);
  const openTab = (next: string) => {
    setTab(next);
    if (isProfileTab(next)) setSection(next);
    // profil yoki bino ma'lumoti boshqa tabda o'zgargan bo'lishi mumkin
    if (next === 'passport') reload();
  };
  const parent = useOrg(org?.parentId);
  const orgUsers = users.filter((u) => u.orgId === id);
  const scores = useMemo(
    () => (akm ? [] : campaigns.filter((c) => subs.some((s) => s.campaignId === c.id)).map((c) => ({ c, r: orgCampaignResult(src, c.id, id) }))),
    [akm, campaigns, subs, src, id],
  );

  if (!org) return <ErrorState title="Tashkilot topilmadi" description="Havola eskirgan bo'lishi mumkin." />;

  const row = passport?.organizations[0];
  const national = org.level === 'national';
  const photos = [...org.profile.photos].sort((a, b) => Number(b.isMain) - Number(a.isMain));
  const completeness = owner ? profileCompleteness(org) : null;
  const crumbs: Crumb[] = links.home ? [{ label: 'Tashkilotlar', href: links.home }] : [];
  if (passport && !national) {
    crumbs.push({ label: passport.region.name, href: links.region?.(passport.region.id) });
    if (passport.district) crumbs.push({ label: passport.district.name, href: links.district?.(passport.district.id) });
  }
  crumbs.push({ label: org.shortName });
  const external = row ? mapLink(row) : null;

  return (
    <div className="space-y-6">
      <header className="flex flex-col gap-4 xl:flex-row xl:items-end">
        <div className="min-w-0 flex-1 space-y-2">
          <Crumbs items={crumbs} />
          <h1 className="text-[24px] leading-tight font-semibold tracking-[-0.02em] md:text-[28px]">{org.name}</h1>
          <div className="flex flex-wrap items-center gap-2">
            {row?.sigla && (
              <span className="inline-flex items-center gap-1.5 text-[13px] text-muted-foreground" title="AKM shu sigla bilan kiradi">
                <KeyRound className="size-3.5" /> Login: <Sigla>{row.sigla}</Sigla>
              </span>
            )}
            {!national && <Chip>{org.type}</Chip>}
            {owner && <Chip>{LEVEL_LABEL[org.level]} darajasi</Chip>}
            {owner && parent && <Chip>Yuqori tashkilot: {parent.shortName}</Chip>}
            {org.status === 'archived' && <OrgStatusPill status="archived" />}
          </div>
        </div>
        {completeness && (
          <div className="flex items-center gap-3">
            <ProgressRing value={completeness.pct / 100} size={56} stroke={6} />
            <div className="min-w-0 text-[14px]">
              <div className="font-semibold">Profil to&apos;liqligi</div>
              <div className="max-w-72 text-muted-foreground">{completeness.missing.length ? `To'ldirilmagan: ${completeness.missing.join(', ')}` : "Barcha asosiy ma'lumotlar kiritilgan"}</div>
            </div>
          </div>
        )}
        <div className="flex flex-wrap items-center gap-2.5">
          <FullscreenButton />
          {manager && !national && (
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="outline" size="icon" aria-label="Boshqa amallar">
                  <MoreHorizontal />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="w-60">
                {org.level === 'district' && (
                  <DropdownMenuItem onClick={onMove}>
                    <MoveRight /> Boshqa hududga ko&apos;chirish
                  </DropdownMenuItem>
                )}
                <DropdownMenuItem
                  onClick={async () => {
                    await orgsApi.setStatus(org.id, org.status === 'active' ? 'archived' : 'active');
                    toast.success(org.status === 'active' ? 'Arxivlandi (tarix saqlanadi)' : 'Qayta faollashtirildi');
                  }}
                >
                  {org.status === 'active' ? <Archive /> : <ArchiveRestore />} {org.status === 'active' ? 'Arxivlash' : 'Faollashtirish'}
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          )}
        </div>
      </header>

      {passport && passport.blocks.length > 0 && !national && <AccuracyStatus value={passport.confirmation} onConfirm={owner ? () => void confirmAll() : undefined} busy={confirming} />}

      <Tabs value={tab} onValueChange={openTab} className="gap-0">
        <div className="overflow-x-auto">
          {/* keng ekranda hamma tab ko'rinadi (sig'masa — ikkinchi qator), telefonda — gorizontal surish */}
          <LineTabsList className="h-auto! w-max min-w-full [&>button]:h-10 md:w-full md:flex-wrap md:gap-x-5">
            <LineTabsTrigger value="passport">Pasport</LineTabsTrigger>
            {PROFILE_TABS.map((id) => (
              <LineTabsTrigger key={id} value={id}>
                {label(id)} {id === 'photos' && <Count n={photos.length} />}
              </LineTabsTrigger>
            ))}
            {!akm && (
              <LineTabsTrigger value="users">
                Foydalanuvchilar <Count n={orgUsers.length} />
              </LineTabsTrigger>
            )}
            <LineTabsTrigger value="reports">
              Hisobotlar tarixi <Count n={subs.length} />
            </LineTabsTrigger>
            {!akm && <LineTabsTrigger value="scores">Ball</LineTabsTrigger>}
            <LineTabsTrigger value="history">{label('history')}</LineTabsTrigger>
          </LineTabsList>
        </div>
        <TabsContent value="passport" className="mt-5 space-y-5">
          {!passport ? (
            error ? (
              <ErrorState description={error} onRetry={reload} />
            ) : (
              <PageSkeleton />
            )
          ) : (
            <>
              <div className="flex items-center justify-between gap-3">
                <h2 className="text-[20px] font-semibold tracking-[-0.01em]">AKM pasporti</h2>
                {editor.canEdit && !editor.editing && (
                  <Button onClick={() => editor.start()}>
                    <Pencil /> Tahrirlash
                  </Button>
                )}
              </div>
              <PassportSheet passport={passport} editor={editor} />
              {photos.length > 0 && (
                <section aria-label="Suratlar" className="rounded-2xl border bg-card p-5 shadow-[var(--shadow-card)]">
                  <div className="mb-4 flex items-center gap-3">
                    <Images className="size-5 shrink-0 text-[var(--color-primary-hex)]" />
                    <h2 className="flex-1 text-[18px] font-semibold tracking-[-0.01em]">Suratlar</h2>
                    <Button variant="outline" onClick={() => openTab('photos')}>
                      Barchasi ({photos.length})
                    </Button>
                  </div>
                  <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
                    {photos.slice(0, 4).map((p) => (
                      <button key={p.id} type="button" onClick={() => openTab('photos')} className="overflow-hidden rounded-xl border outline-none focus-visible:ring-3 focus-visible:ring-ring/50">
                        <StoredImg src={p.url} alt={p.caption || 'AKM surati'} className="aspect-[4/3] w-full object-cover" />
                      </button>
                    ))}
                  </div>
                </section>
              )}
              {row && (row.address || external) && (
                <section aria-label="Manzil" className="overflow-hidden rounded-2xl border bg-card shadow-[var(--shadow-card)]">
                  <div className="flex flex-wrap items-center gap-3 px-5 py-4">
                    <MapPin className="size-5 shrink-0 text-[var(--color-primary-hex)]" />
                    <div className="min-w-0 flex-1 basis-60">
                      <h2 className="text-[18px] font-semibold tracking-[-0.01em]">Manzil</h2>
                      <p className="text-[15px] text-muted-foreground">{row.address || 'Kiritilmagan'}</p>
                    </div>
                    {external && (
                      <Button variant="outline" asChild>
                        <a href={external} target="_blank" rel="noopener noreferrer">
                          <ExternalLink /> Xaritada ochish
                        </a>
                      </Button>
                    )}
                  </div>
                  {row.location && <OrgMap orgs={passport.organizations} className="h-[420px] border-t" />}
                </section>
              )}
            </>
          )}
        </TabsContent>
        {section && (
          <div hidden={tab !== section} role="tabpanel" aria-label={label(section)} className="mt-5">
            <ProfileEditor key={org.id} org={org} readOnly={readOnly} bypassModeration={!akm} section={section} onSection={openTab} confirm={owner ? accuracy.ask : undefined} onSaved={reload} />
          </div>
        )}
        <TabsContent value="users" className="mt-5">
          {orgUsers.length === 0 ? (
            <EmptyState icon={<Users />} title="Foydalanuvchi biriktirilmagan" description="Prototipda foydalanuvchilar demo uchun cheklangan" />
          ) : (
            <Section title="Foydalanuvchilar" description="Tashkilotga biriktirilgan hisoblar" bodyClassName="p-0">
              <ul className="divide-y">
                {orgUsers.map((u) => (
                  <li key={u.id} className="flex items-center gap-3 px-5 py-3.5 text-sm">
                    <OrgAvatar name={u.fullName} />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate font-medium">{u.fullName}</span>
                      <span className="block truncate text-[12.5px] text-muted-foreground">{u.position}</span>
                    </span>
                    <span className="shrink-0 rounded-full bg-secondary px-2.5 py-0.5 font-mono text-[12px]">{u.login}</span>
                  </li>
                ))}
              </ul>
            </Section>
          )}
        </TabsContent>
        <TabsContent value="reports" className="mt-5">
          {subs.length === 0 ? (
            <EmptyState icon={<History />} title="Hisobotlar yo'q" />
          ) : (
            <Section title="Hisobotlar tarixi" description="Oxirgi 60 ta hisobot. Davrni bossangiz, yuborilgan hisobot ochiladi" bodyClassName="p-0">
              <div className="overflow-x-auto px-4 pt-4 pb-2">
                <table className="w-full min-w-[560px] border-separate border-spacing-0 text-sm">
                  <thead>
                    <tr className="[&>th]:h-10 [&>th]:border-y [&>th]:bg-secondary [&>th]:px-3.5 [&>th]:text-[13px] [&>th]:font-medium [&>th]:text-muted-foreground [&>th:first-child]:rounded-l-[10px] [&>th:first-child]:border-l [&>th:last-child]:rounded-r-[10px] [&>th:last-child]:border-r">
                      <th className="text-left">Davr</th>
                      <th className="text-left">Shakl</th>
                      <th className="text-left">Holat</th>
                      <th className="text-left">Yuborilgan</th>
                      {!akm && <th className="text-right">Ball</th>}
                    </tr>
                  </thead>
                  <tbody>
                    {[...subs]
                      .sort((a, b) => (src.campaign(b.campaignId)?.opensAt ?? '').localeCompare(src.campaign(a.campaignId)?.opensAt ?? ''))
                      .slice(0, 60)
                      .map((s) => (
                        <tr key={s.id} className="transition-colors hover:[&>td]:bg-secondary/60 [&>td]:border-b [&>td]:px-3.5 [&>td]:py-3 [&:last-child>td]:border-b-0">
                          <td className="whitespace-nowrap tabular">
                            {owner || SENT.includes(s.status) ? (
                              <Link href={`${REPORT_PATH[viewer]}/${s.id}`} className="font-medium text-[var(--color-primary-hex)] underline-offset-4 hover:underline">
                                {periodShort(src.campaign(s.campaignId)!.period)}
                              </Link>
                            ) : (
                              periodShort(src.campaign(s.campaignId)!.period)
                            )}
                          </td>
                          <td>
                            <span className="inline-flex h-[22px] items-center rounded-full border bg-card px-2 font-mono text-[12px] font-semibold">{src.template(s.templateId)?.code}</span>
                          </td>
                          <td>
                            <StatusBadge status={s.status} />
                          </td>
                          <td className="whitespace-nowrap text-muted-foreground tabular">{fmtDateTime(s.submittedAt)}</td>
                          {!akm && (
                            <td className="text-right">
                              <ScoreBadge score={subScore(src, s)} />
                            </td>
                          )}
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>
            </Section>
          )}
        </TabsContent>
        <TabsContent value="scores" className="mt-5">
          {scores.length === 0 ? (
            <EmptyState icon={<Award />} title="Ball hali yo'q" />
          ) : (
            <Section title="Hisobot yuborishlar bo'yicha ball" bodyClassName="p-0">
              <ul className="divide-y text-sm">
                {scores.map(({ c, r }) => (
                  <li key={c.id} className="flex items-center gap-4 px-5 py-3.5">
                    <span className="min-w-0 flex-1">
                      <span className="block truncate font-medium">{c.title}</span>
                      <span className="block text-[12.5px] text-muted-foreground">{periodShort(c.period)}</span>
                    </span>
                    <Bar value={(r?.score?.total ?? 0) / 100} tone="auto" className="hidden w-36 sm:block" />
                    <ScoreBadge score={r?.score?.total ?? null} />
                  </li>
                ))}
              </ul>
            </Section>
          )}
        </TabsContent>
      </Tabs>
      {editor.dialog}
      {accuracy.dialog}
    </div>
  );
}
