'use client';

// Tashkilotlar: viloyatlar → hudud pasporti → tuman pasporti → AKM (docs/passport-spec.md, backend). Joriy joy — URL'da
// (`?region=`, `?district=`, `?org=`), shuning uchun «Orqaga» va havolalar ishlaydi. Qo'shimcha sahifalar: `?tab=all` —
// barcha tashkilotlar jadvali (CRUD, arxivlash, ko'chirish, eksport), `?tab=moderation` — profil o'zgarishlari so'rovlari.

import { useEffect, useMemo, useState, type ReactNode } from 'react';
import { usePathname, useRouter, useSearchParams } from 'next/navigation';
import {
  Archive,
  ArchiveRestore,
  ArrowRight,
  Check,
  ChevronLeft,
  ChevronRight,
  Download,
  Eye,
  History,
  MapPin,
  MoreHorizontal,
  MoveRight,
  Plus,
  ShieldCheck,
  Table2,
  X,
} from 'lucide-react';
import { toast } from 'sonner';
import type { ModerationRequest, Organization } from '@/types';
import { cn } from '@/lib/utils';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Switch } from '@/components/ui/switch';
import { Count } from '@/components/common/LineTabs';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuTrigger } from '@/components/ui/dropdown-menu';
import { PageHeader, Section } from '@/components/common/PageHeader';
import { EmptyState, IconHalo } from '@/components/common/states';
import { TONE } from '@/components/common/badges';
import { Callout, OrgAvatar } from '@/components/common/visual';
import { DataTable, type Column } from '@/components/common/DataTable';
import { useOrgs, useRegions } from '@/services/hooks';
import { useDb } from '@/services/store';
import { orgsApi } from '@/services/api';
import { fmtDateTime, fmtRelative } from '@/lib/format';
import { AreaPassport, type OrgLinks } from './AreaPassport';
import { OrgPage } from './OrgPage';
import { RegionLanding } from './RegionLanding';
import { Crumbs, FullscreenButton, LEVEL_LABEL, OrgStatusPill, useFocusModeEffect } from './parts';

const FIELD_LABEL: Record<ModerationRequest['field'], string> = {
  name: "To'liq nomi",
  shortName: 'Qisqa nomi',
  type: 'Turi',
  parentId: 'Yuqori tashkilot',
  'profile.stir': 'STIR',
  'profile.fullName': "To'liq rasmiy nomi",
};
type LevelFilter = 'all' | 'region' | 'district';
type OrgRow = { o: Organization; region?: string; last?: string; reports: number };
type DialogState = null | { kind: 'create' } | { kind: 'move'; orgId: string };

export function OrgRegistry({ readOnly }: { readOnly?: boolean }) {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const orgs = useOrgs();
  useFocusModeEffect();
  const pending = useDb((s) => s.moderation).filter((m) => m.status === 'pending').length;
  const [dialog, setDialog] = useState<DialogState>(null);
  const moveOrg = dialog?.kind === 'move' ? orgs.find((o) => o.id === dialog.orgId) : undefined;

  const org = params.get('org');
  const district = params.get('district');
  const region = params.get('region');
  const tab = params.get('tab');
  // aylantiriladigan joy — <main>: boshqa pasportga o'tilganda tepadan ko'rinsin (AppShell faqat yo'l o'zgarganda qaytaradi)
  const place = `${org}|${district}|${region}|${tab}`;
  useEffect(() => {
    document.getElementById('app-main')?.scrollTo({ top: 0 });
  }, [place]);

  const links: OrgLinks & { home: string } = {
    home: pathname,
    region: (id) => `${pathname}?region=${id}`,
    district: (id) => `${pathname}?district=${id}`,
    org: (id) => `${pathname}?org=${id}`,
  };
  const open = (href: string) => router.push(href);
  const onMove = (orgId: string) => setDialog({ kind: 'move', orgId });

  let page: ReactNode;
  if (org) page = <OrgPage key={org} id={org} viewer={readOnly ? 'leader' : 'manager'} links={links} onMove={() => onMove(org)} />;
  else if (district) page = <AreaPassport key={`d${district}`} kind="district" id={district} canEdit={!readOnly} links={links} onOpen={open} />;
  else if (region) page = <AreaPassport key={`r${region}`} kind="region" id={region} canEdit={!readOnly} links={links} onOpen={open} />;
  else if (tab === 'moderation' && !readOnly)
    page = (
      <div className="space-y-6">
        <SubHeader title="Moderatsiya" home={links.home} />
        <ModerationList />
      </div>
    );
  else if (tab === 'all')
    page = <OrgTable readOnly={readOnly} home={links.home} onOpen={(o) => open(links.org(o.id))} onMove={onMove} onCreate={() => setDialog({ kind: 'create' })} />;
  else
    page = (
      <RegionLanding
        regionHref={links.region}
        orgHref={links.org}
        onOpen={open}
        actions={
          <>
            <FullscreenButton exitOnly />
            {!readOnly && pending > 0 && (
              <Button variant="outline" className="h-12" onClick={() => open(`${pathname}?tab=moderation`)}>
                <ShieldCheck /> Moderatsiya <Count n={pending} className="ml-0 bg-[var(--color-primary-soft)] text-[var(--color-primary-hex)]" />
              </Button>
            )}
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="outline" size="icon" className="size-12" aria-label="Boshqa amallar">
                  <MoreHorizontal />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="w-60">
                <DropdownMenuItem onClick={() => open(`${pathname}?tab=all`)}>
                  <Table2 /> Barcha tashkilotlar jadvali
                </DropdownMenuItem>
                {!readOnly && (
                  <>
                    <DropdownMenuItem onClick={() => open(`${pathname}?tab=moderation`)}>
                      <ShieldCheck /> Moderatsiya
                    </DropdownMenuItem>
                    <DropdownMenuSeparator />
                    <DropdownMenuItem onClick={() => setDialog({ kind: 'create' })}>
                      <Plus /> Tashkilot qo&apos;shish
                    </DropdownMenuItem>
                  </>
                )}
              </DropdownMenuContent>
            </DropdownMenu>
          </>
        }
      />
    );

  return (
    <>
      {page}
      {dialog?.kind === 'create' && <CreateOrgDialog onClose={() => setDialog(null)} onCreated={(id) => open(links.org(id))} />}
      {moveOrg && <MoveDialog org={moveOrg} onClose={() => setDialog(null)} />}
    </>
  );
}

function SubHeader({ title, home, description, actions }: { title: string; home: string; description?: string; actions?: ReactNode }) {
  return (
    <div className="space-y-2">
      <Crumbs items={[{ label: 'Tashkilotlar', href: home }, { label: title }]} />
      <PageHeader title={title} description={description} actions={<><FullscreenButton exitOnly />{actions}</>} className="mb-0" />
    </div>
  );
}

/** Barcha tashkilotlar jadvali: filtrlar, eksport, ko'chirish va arxivlash */
function OrgTable({ readOnly, home, onOpen, onMove, onCreate }: { readOnly?: boolean; home: string; onOpen: (o: Organization) => void; onMove: (orgId: string) => void; onCreate: () => void }) {
  const orgs = useOrgs();
  const regions = useRegions();
  const submissions = useDb((s) => s.submissions);
  const [showArchived, setShowArchived] = useState(false);
  const [level, setLevel] = useState<LevelFilter>('all');
  const [regionFilter, setRegionFilter] = useState('all');

  // oxirgi faollik (yuborilgan/yangilangan hisobot yoki profil o'zgarishi) va hisobotlar soni
  const activity = useMemo(() => {
    const m = new Map<string, { last?: string; reports: number }>();
    for (const sub of Object.values(submissions)) {
      const e = m.get(sub.orgId) ?? { reports: 0 };
      e.reports++;
      const at = sub.submittedAt ?? (sub.status !== 'not_started' ? sub.updatedAt : undefined);
      if (at && (!e.last || at > e.last)) e.last = at;
      m.set(sub.orgId, e);
    }
    return m;
  }, [submissions]);

  const tableRows = useMemo<OrgRow[]>(() => {
    const regionName = new Map(regions.map((r) => [r.id, r.name]));
    const levelOrder = { national: 0, region: 1, district: 2 } as const;
    return orgs
      .filter((o) => showArchived || o.status === 'active')
      .filter((o) => level === 'all' || o.level === level)
      .filter((o) => regionFilter === 'all' || (o.regionId === regionFilter && o.level !== 'national'))
      .map((o) => {
        const a = activity.get(o.id);
        const hist = o.history.at(-1)?.at;
        const last = [a?.last, hist].filter(Boolean).sort().at(-1);
        return { o, region: o.level === 'national' ? undefined : regionName.get(o.regionId), last, reports: a?.reports ?? 0 };
      })
      .sort((x, y) => (x.region ?? '').localeCompare(y.region ?? '', 'uz') || levelOrder[x.o.level] - levelOrder[y.o.level] || x.o.shortName.localeCompare(y.o.shortName, 'uz'));
  }, [orgs, regions, activity, showArchived, level, regionFilter]);

  const totals = { regions: orgs.filter((o) => o.level === 'region' && o.status === 'active').length, districts: orgs.filter((o) => o.level === 'district' && o.status === 'active').length };

  const toggleStatus = async (o: Organization) => {
    await orgsApi.setStatus(o.id, o.status === 'active' ? 'archived' : 'active');
    toast.success(o.status === 'active' ? 'Arxivlandi (tarix saqlanadi)' : 'Qayta faollashtirildi');
  };

  const contactOf = (o: Organization) => ({ email: o.profile.contacts.email ?? o.profile.director.email, phone: o.profile.contacts.phones[0] ?? o.profile.director.phone });

  // xlsx og'ir — faqat eksport bosilganda yuklanadi
  const doExport = async () => {
    const { exportRowsToExcel } = await import('@/lib/excel/simple');
    exportRowsToExcel(
      'tashkilotlar',
      ['Qisqa nomi', "To'liq nomi", 'Turi', 'Daraja', 'Hudud', 'E-mail', 'Telefon', 'Holat', 'Hisobotlar', 'Oxirgi faollik'],
      tableRows.map((r) => {
        const c = contactOf(r.o);
        return [r.o.shortName, r.o.name, r.o.type, LEVEL_LABEL[r.o.level], r.region ?? '—', c.email ?? '', c.phone ?? '', r.o.status === 'active' ? 'Faol' : 'Arxivda', r.reports, r.last ? fmtDateTime(r.last) : ''];
      }),
    );
  };

  const columns: Column<OrgRow>[] = [
    {
      key: 'name',
      header: 'Tashkilot',
      cell: (r) => (
        <span className="flex min-w-0 items-center gap-3">
          <OrgAvatar name={r.o.name} />
          <span className="min-w-0">
            <span className={cn('block max-w-[260px] truncate font-medium text-foreground', r.o.status === 'archived' && 'text-muted-foreground')}>{r.o.shortName}</span>
            <span className="block max-w-[260px] truncate text-[12.5px] text-muted-foreground">{r.o.name}</span>
          </span>
        </span>
      ),
      sort: (r) => r.o.shortName,
    },
    {
      key: 'level',
      header: 'Daraja / hudud',
      cell: (r) => (
        <span className="block min-w-0">
          <span className="block whitespace-nowrap text-foreground">{r.o.type}</span>
          <span className="block max-w-[200px] truncate text-[12.5px] text-muted-foreground">{r.region ?? LEVEL_LABEL[r.o.level]}</span>
        </span>
      ),
      sort: (r) => `${r.region ?? ''}${r.o.level}`,
      hideBelow: 'sm',
    },
    {
      key: 'contact',
      header: 'Aloqa',
      cell: (r) => {
        const c = contactOf(r.o);
        if (!c.email && !c.phone) return <span className="text-muted-foreground">—</span>;
        return (
          <span className="block min-w-0 text-[13px]">
            {c.email && <span className="block max-w-[220px] truncate text-foreground">{c.email}</span>}
            {c.phone && <span className="block whitespace-nowrap text-[12.5px] text-muted-foreground tabular">{c.phone}</span>}
          </span>
        );
      },
      hideBelow: 'lg',
    },
    { key: 'status', header: 'Holat', cell: (r) => <OrgStatusPill status={r.o.status} />, sort: (r) => r.o.status, hideBelow: 'md' },
    { key: 'reports', header: 'Hisobotlar', align: 'right', cell: (r) => r.reports || <span className="text-muted-foreground">—</span>, sort: (r) => r.reports, hideBelow: 'xl' },
    {
      key: 'last',
      header: 'Oxirgi faollik',
      cell: (r) => (r.last ? <span className="whitespace-nowrap text-muted-foreground" title={fmtDateTime(r.last)}>{fmtRelative(r.last)}</span> : <span className="text-muted-foreground">—</span>),
      sort: (r) => r.last ?? '',
      hideBelow: 'md',
    },
    {
      key: 'act',
      header: <span className="sr-only">Amallar</span>,
      align: 'right',
      cell: (r) => (
        <div onClick={(e) => e.stopPropagation()}>
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="ghost" size="icon-sm" aria-label="Amallar" className="text-muted-foreground">
                <MoreHorizontal />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-56">
              <DropdownMenuItem onClick={() => onOpen(r.o)}>
                <Eye /> Pasportni ochish
              </DropdownMenuItem>
              {!readOnly && r.o.level !== 'national' && (
                <>
                  <DropdownMenuSeparator />
                  {r.o.level === 'district' && (
                    <DropdownMenuItem onClick={() => onMove(r.o.id)}>
                      <MoveRight /> Boshqa hududga ko&apos;chirish
                    </DropdownMenuItem>
                  )}
                  <DropdownMenuItem onClick={() => toggleStatus(r.o)}>
                    {r.o.status === 'active' ? <Archive /> : <ArchiveRestore />} {r.o.status === 'active' ? 'Arxivlash' : 'Faollashtirish'}
                  </DropdownMenuItem>
                </>
              )}
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <SubHeader
        title="Barcha tashkilotlar"
        home={home}
        description={`Milliy kutubxona · ${totals.regions} hududiy AKM · ${totals.districts} tuman (shahar) AKM`}
        actions={
          <>
            <Button variant="outline" onClick={doExport} disabled={!tableRows.length}>
              <Download /> Eksport
            </Button>
            {!readOnly && (
              <Button onClick={onCreate}>
                <Plus /> Tashkilot qo&apos;shish
              </Button>
            )}
          </>
        }
      />
      <DataTable
        rows={tableRows}
        columns={columns}
        rowKey={(r) => r.o.id}
        searchText={(r) => `${r.o.shortName} ${r.o.name} ${r.region ?? ''}`}
        searchPlaceholder="Tashkilot yoki hudud…"
        pageSize={20}
        onRowClick={(r) => onOpen(r.o)}
        rowLabel={(r) => `${r.o.shortName} — pasportni ochish`}
        rowClassName={(r) => (r.o.status === 'archived' ? 'opacity-70' : undefined)}
        emptyTitle="Tashkilot topilmadi"
        emptyDescription="Filtrlarni o'zgartirib ko'ring."
        toolbar={
          <div className="flex w-full flex-wrap items-center gap-2.5 sm:w-auto">
            <div className="inline-flex h-10 items-center rounded-[10px] border bg-secondary p-1" role="group" aria-label="Daraja bo'yicha filtr">
              {(
                [
                  ['all', 'Barchasi'],
                  ['region', 'Viloyat'],
                  ['district', 'Tuman'],
                ] as const
              ).map(([v, l]) => (
                <button
                  key={v}
                  type="button"
                  aria-pressed={level === v}
                  onClick={() => setLevel(v)}
                  className={cn('inline-flex h-full items-center rounded-[7px] px-3 text-[13px] font-medium transition', level === v ? 'bg-card text-foreground shadow-[var(--shadow-xs)]' : 'text-muted-foreground hover:text-foreground')}
                >
                  {l}
                </button>
              ))}
            </div>
            <Select value={regionFilter} onValueChange={setRegionFilter}>
              <SelectTrigger className="w-full min-w-0 sm:w-52" aria-label="Hudud">
                <MapPin className="text-muted-foreground" />
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">Barcha hududlar</SelectItem>
                {regions.map((r) => (
                  <SelectItem key={r.id} value={r.id}>
                    {r.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <label className="flex h-10 cursor-pointer items-center gap-2 rounded-[10px] border bg-card px-3 text-[13px] font-medium whitespace-nowrap text-muted-foreground shadow-[var(--shadow-xs)]">
              <Switch checked={showArchived} onCheckedChange={setShowArchived} aria-label="Arxivdagilarni ko'rsatish" /> Arxivdagilar
            </label>
          </div>
        }
      />
    </div>
  );
}

function ModerationList() {
  const moderation = useDb((s) => s.moderation);
  const orgs = useDb((s) => s.orgs);
  const [note, setNote] = useState<Record<string, string>>({});
  const list = [...moderation].sort((a, b) => (a.status === 'pending' ? -1 : 1) - (b.status === 'pending' ? -1 : 1) || b.requestedAt.localeCompare(a.requestedAt));
  if (!list.length) return <EmptyState icon={<ShieldCheck />} title="So'rovlar yo'q" description="AKM profilidagi muhim maydonlar (nom, STIR, tur) o'zgartirilganda so'rov shu yerga tushadi." />;
  const pending = list.filter((m) => m.status === 'pending');
  const decided = list.filter((m) => m.status !== 'pending');
  const show = (v: unknown, field: ModerationRequest['field']) => {
    if (v === null || v === undefined || v === '') return '—';
    if (field === 'parentId') return orgs[String(v)]?.shortName ?? String(v);
    return String(v);
  };

  return (
    <div className="space-y-6">
      <Callout tone="info">AKM profilidagi muhim maydonlar o&apos;zgarishi boshqaruvchi tasdig&apos;idan keyin kuchga kiradi. Oldingi va yangi qiymatni solishtirib qaror qiling.</Callout>
      <section className="space-y-3">
        <h3 className="flex items-center gap-2 text-[16px] font-semibold tracking-[-0.01em]">
          Ko&apos;rib chiqish kerak <Count n={pending.length} className={cn('ml-0', pending.length > 0 && 'bg-[var(--color-primary-soft)] text-[var(--color-primary-hex)]')} />
        </h3>
        {pending.length === 0 ? (
          <EmptyState icon={<Check />} title="Barcha so'rovlar ko'rib chiqilgan" />
        ) : (
          <ul className="grid gap-4 xl:grid-cols-2">
            {pending.map((m) => {
              const o = orgs[m.orgId];
              return (
                <li key={m.id} className="flex min-w-0 flex-col overflow-hidden rounded-2xl border bg-card shadow-[var(--shadow-card)]">
                  <div className="flex flex-wrap items-center gap-3 border-b px-5 py-4">
                    <OrgAvatar name={o?.name ?? '?'} />
                    <div className="min-w-0 flex-1">
                      <div className="truncate text-[15px] font-semibold">{o?.shortName}</div>
                      <div className="truncate text-[12.5px] text-muted-foreground">
                        {m.requestedBy} · <span title={fmtDateTime(m.requestedAt)}>{fmtRelative(m.requestedAt)}</span>
                      </div>
                    </div>
                    <span className={cn('inline-flex h-[22px] items-center rounded-full px-2 text-[12px] font-medium', TONE.violet)}>{FIELD_LABEL[m.field] ?? m.field}</span>
                  </div>
                  <div className="flex-1 px-5 py-4">
                    <Diff from={show(m.from, m.field)} to={show(m.to, m.field)} />
                  </div>
                  <div className="flex flex-col gap-2.5 border-t bg-[var(--color-subtle)] px-5 py-3.5 sm:flex-row sm:items-center">
                    <Input className="sm:max-w-xs" placeholder="Izoh (ixtiyoriy)" value={note[m.id] ?? ''} onChange={(e) => setNote({ ...note, [m.id]: e.target.value })} aria-label="Izoh" />
                    <div className="flex gap-2.5 sm:ml-auto">
                      <Button
                        variant="outline"
                        className="flex-1 hover:border-[color-mix(in_oklab,var(--tone-rose-fg),transparent_60%)] hover:bg-[var(--tone-rose-bg)] hover:text-[var(--tone-rose-fg)] sm:flex-none"
                        onClick={async () => {
                          await orgsApi.decideModeration(m.id, false, note[m.id]);
                          toast.success('Rad etildi');
                        }}
                      >
                        <X /> Rad etish
                      </Button>
                      <Button
                        className="flex-1 sm:flex-none"
                        onClick={async () => {
                          await orgsApi.decideModeration(m.id, true, note[m.id]);
                          toast.success('Tasdiqlandi');
                        }}
                      >
                        <Check /> Tasdiqlash
                      </Button>
                    </div>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </section>

      {decided.length > 0 && (
        <Section
          title="Tarix"
          description="Ko'rib chiqilgan so'rovlar"
          icon={<History />}
          actions={<span className="inline-flex h-[22px] items-center rounded-full bg-secondary px-2 text-[12px] font-medium text-muted-foreground tabular">{decided.length}</span>}
          bodyClassName="p-0"
        >
          <ul className="divide-y">
            {decided.map((m) => {
              const o = orgs[m.orgId];
              return (
                <li key={m.id} className="flex flex-wrap items-center gap-3 px-5 py-3.5 text-sm">
                  <OrgAvatar name={o?.name ?? '?'} size="sm" />
                  <div className="min-w-0 flex-1">
                    <div className="truncate">
                      <b className="font-medium">{o?.shortName}</b> <span className="text-muted-foreground">· {FIELD_LABEL[m.field] ?? m.field}</span>
                    </div>
                    <div className="flex min-w-0 items-center gap-1.5 text-[12.5px] text-muted-foreground">
                      <span className="truncate line-through">{show(m.from, m.field)}</span>
                      <ArrowRight className="size-3 shrink-0" />
                      <span className="truncate text-foreground">{show(m.to, m.field)}</span>
                    </div>
                    <div className="text-[12px] text-[var(--color-text-faint)]">
                      {m.decidedBy}, {fmtDateTime(m.decidedAt)}
                      {m.note && ` · «${m.note}»`}
                    </div>
                  </div>
                  <span className={cn('inline-flex h-[22px] items-center gap-1.5 rounded-full px-2 text-[12px] font-medium', m.status === 'approved' ? TONE.green : TONE.rose)}>
                    <span className={cn('size-1.5 rounded-full', m.status === 'approved' ? 'bg-[#2bb596]' : 'bg-[#df1c41]')} />
                    {m.status === 'approved' ? 'Tasdiqlangan' : 'Rad etilgan'}
                  </span>
                </li>
              );
            })}
          </ul>
        </Section>
      )}
    </div>
  );
}

function Diff({ from, to }: { from: string; to: string }) {
  return (
    <div className="grid items-stretch gap-2 sm:grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)]">
      <div className="min-w-0 rounded-xl border px-3.5 py-2.5">
        <div className="mono-label">Hozirgi</div>
        <div className="mt-0.5 text-sm break-words text-muted-foreground line-through decoration-1">{from}</div>
      </div>
      <div className="flex items-center justify-center text-[var(--color-text-faint)]">
        <span className="flex size-7 items-center justify-center rounded-full border bg-card shadow-[var(--shadow-xs)]">
          <ArrowRight className="size-3.5 rotate-90 sm:rotate-0" />
        </span>
      </div>
      <div className="min-w-0 rounded-xl border border-[var(--color-primary-ghost)] bg-[var(--color-primary-soft)] px-3.5 py-2.5">
        <div className="mono-label text-[var(--color-primary-hex)]!">Yangi</div>
        <div className="mt-0.5 text-sm font-medium break-words text-foreground">{to}</div>
      </div>
    </div>
  );
}

/** Trendora «Add New Member» stepper: raqamli doiralar, oralarida shtrix chiziq */
function Stepper({ steps, current }: { steps: string[]; current: number }) {
  return (
    <ol className="flex items-center gap-2 overflow-x-auto [scrollbar-width:none]">
      {steps.map((s, i) => (
        <li key={s} className="flex shrink-0 items-center gap-2">
          {i > 0 && <span className="h-px w-6 border-t border-dashed border-[var(--color-text-faint)] sm:w-10" aria-hidden />}
          <span className={cn('flex size-6 items-center justify-center rounded-full text-[12px] font-semibold tabular', i <= current ? 'bg-primary text-white' : 'bg-[var(--chart-grid)] text-muted-foreground')}>
            {i < current ? <Check className="size-3.5" strokeWidth={3} /> : i + 1}
          </span>
          <span className={cn('text-[13.5px] font-medium', i <= current ? 'text-foreground' : 'text-muted-foreground')}>{s}</span>
        </li>
      ))}
    </ol>
  );
}

function CreateOrgDialog({ onClose, onCreated }: { onClose: () => void; onCreated: (id: string) => void }) {
  const regions = useRegions();
  const [step, setStep] = useState(0);
  const [name, setName] = useState('');
  const [shortName, setShortName] = useState('');
  const [type, setType] = useState<Organization['type']>('Tuman AKM');
  const orgs = useOrgs();
  const [regionId, setRegionId] = useState(regions[0]?.id ?? '');
  const [busy, setBusy] = useState(false);
  const step1Ok = name.trim().length >= 3 && Boolean(shortName.trim());
  const region = regions.find((r) => r.id === regionId);

  const submit = async () => {
    setBusy(true);
    const id = await orgsApi.create({ name: name.trim(), shortName: shortName.trim(), type, level: 'district', parentId: orgs.find((o) => o.level === 'region' && o.regionId === regionId)?.id ?? null, regionId });
    setBusy(false);
    toast.success("Tashkilot qo'shildi — kod o'zgartirmasdan keyingi hisobot yuborishlarga kiradi");
    onCreated(id);
    onClose();
  };

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="gap-0 overflow-hidden p-0 sm:max-w-[600px]">
        <DialogHeader className="border-b px-6 py-5 pr-16">
          <DialogTitle>Yangi tashkilot</DialogTitle>
          <DialogDescription>Tuman (shahar) AKM ro&apos;yxatga qo&apos;shiladi va keyingi hisobot yuborishlarda qatnashadi.</DialogDescription>
        </DialogHeader>
        <div className="border-b bg-[var(--color-subtle)] px-6 py-3.5">
          <Stepper steps={['Nomlanishi', 'Turi va hudud']} current={step} />
        </div>
        <div className="space-y-4 p-6">
          {step === 0 ? (
            <>
              <div className="space-y-1.5">
                <Label htmlFor="org-name">To&apos;liq nomi</Label>
                <Input id="org-name" autoFocus value={name} onChange={(e) => setName(e.target.value)} placeholder="Masalan: Chust tumani axborot-kutubxona markazi" />
                <p className="text-[12.5px] text-muted-foreground">Rasmiy hujjatlardagi nom (kamida 3 belgi).</p>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="org-short">Qisqa nomi</Label>
                <Input id="org-short" value={shortName} onChange={(e) => setShortName(e.target.value)} placeholder="Masalan: Chust tumani AKM" onKeyDown={(e) => e.key === 'Enter' && step1Ok && setStep(1)} />
                <p className="text-[12.5px] text-muted-foreground">Jadval, reyting va hisobotlarda shu nom ko&apos;rinadi.</p>
              </div>
            </>
          ) : (
            <>
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <Label>Turi</Label>
                  <Select value={type} onValueChange={(v) => setType(v as Organization['type'])}>
                    <SelectTrigger className="w-full">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="Tuman AKM">Tuman AKM</SelectItem>
                      <SelectItem value="Shahar AKM">Shahar AKM</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-1.5">
                  <Label>Hudud</Label>
                  <Select value={regionId} onValueChange={setRegionId}>
                    <SelectTrigger className="w-full">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {regions.map((r) => (
                        <SelectItem key={r.id} value={r.id}>
                          {r.shortName}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
              </div>
              <div className="flex items-center gap-3 rounded-xl border bg-[var(--color-subtle)] p-3.5">
                <OrgAvatar name={name || '?'} />
                <div className="min-w-0 flex-1">
                  <div className="truncate text-[14px] font-medium">{shortName || '—'}</div>
                  <div className="truncate text-[12.5px] text-muted-foreground">
                    {type} · {region?.name}
                  </div>
                </div>
                <OrgStatusPill status="active" />
              </div>
            </>
          )}
        </div>
        <DialogFooter className="mx-0 mb-0">
          {step === 0 ? (
            <>
              <Button variant="outline" onClick={onClose}>
                Bekor qilish
              </Button>
              <Button disabled={!step1Ok} onClick={() => setStep(1)}>
                Davom etish <ChevronRight />
              </Button>
            </>
          ) : (
            <>
              <Button variant="outline" onClick={() => setStep(0)}>
                <ChevronLeft /> Orqaga
              </Button>
              <Button disabled={!step1Ok || busy} onClick={submit}>
                <Plus /> Qo&apos;shish
              </Button>
            </>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function MoveDialog({ org, onClose }: { org: Organization; onClose: () => void }) {
  const regions = useRegions();
  const [regionId, setRegionId] = useState(org.regionId);
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="sm:max-w-[440px]">
        <div className="flex flex-col items-center gap-3 pt-1 text-center">
          <IconHalo>
            <MoveRight />
          </IconHalo>
          <DialogHeader className="items-center pr-0">
            <DialogTitle className="text-[20px]">Boshqa hududga ko&apos;chirish</DialogTitle>
            <DialogDescription>
              <b className="font-medium text-foreground">{org.shortName}</b> — o&apos;tgan davrlar hisobotlari tarixda saqlanadi; yangi hisobot yuborishlarda yangi hudud bo&apos;yicha yig&apos;iladi.
            </DialogDescription>
          </DialogHeader>
        </div>
        <div className="space-y-1.5">
          <Label>Yangi hudud</Label>
          <Select value={regionId} onValueChange={setRegionId}>
            <SelectTrigger className="w-full">
              <MapPin className="text-muted-foreground" />
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {regions.map((r) => (
                <SelectItem key={r.id} value={r.id}>
                  {r.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <DialogFooter className="sm:grid sm:grid-cols-2">
          <Button variant="outline" onClick={onClose}>
            Bekor qilish
          </Button>
          <Button
            disabled={regionId === org.regionId}
            onClick={async () => {
              await orgsApi.move(org.id, regionId);
              toast.success("Ko'chirildi");
              onClose();
            }}
          >
            Ko&apos;chirish
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
