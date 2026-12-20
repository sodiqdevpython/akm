'use client';

// B10. Tashkilotlar reestri (Trendora «Team Members»): jadval ko'rinishi (avatar + nom, daraja/hudud, aloqa,
// holat, oxirgi faollik, «…» menyu, sahifalash) yoki daraxt + karta ko'rinishi.
// CRUD, arxivlash/qayta faollashtirish, boshqa hududga ko'chirish (tarix saqlanadi), moderatsiya.

import { useMemo, useState, type ReactNode } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import {
  Archive,
  ArchiveRestore,
  ArrowRight,
  Award,
  Building2,
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Download,
  Eye,
  FileText,
  History,
  Landmark,
  ListTree,
  Mail,
  MapPin,
  MoreHorizontal,
  MoveRight,
  Phone,
  Plus,
  Search,
  ShieldCheck,
  Table2,
  Users,
  X,
} from 'lucide-react';
import { toast } from 'sonner';
import type { ModerationRequest, Organization } from '@/types';
import { cn } from '@/lib/utils';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Switch } from '@/components/ui/switch';
import { Tabs, TabsContent } from '@/components/ui/tabs';
import { Count, LineTabsList, LineTabsTrigger } from '@/components/common/LineTabs';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuTrigger } from '@/components/ui/dropdown-menu';
import { PageHeader, Section } from '@/components/common/PageHeader';
import { EmptyState, IconHalo } from '@/components/common/states';
import { ScoreBadge, StatusBadge, TONE } from '@/components/common/badges';
import { Bar, Callout, OrgAvatar, ProgressRing } from '@/components/common/visual';
import { DataTable, type Column } from '@/components/common/DataTable';
import { ProfileEditor } from '@/components/profile/ProfileEditor';
import { useAllOrgSubmissions, useCampaigns, useOrgs, useRegions, useSource } from '@/services/hooks';
import { useDb } from '@/services/store';
import { orgsApi } from '@/services/api';
import { orgCampaignResult, subScore } from '@/services/evaluation';
import { fmtDateTime, fmtRelative } from '@/lib/format';
import { periodShort } from '@/lib/periods';
import { profileCompleteness } from '@/lib/profile';

const FIELD_LABEL: Record<ModerationRequest['field'], string> = {
  name: "To'liq nomi",
  shortName: 'Qisqa nomi',
  type: 'Turi',
  parentId: 'Yuqori tashkilot',
  'profile.stir': 'STIR',
  'profile.fullName': "To'liq rasmiy nomi",
};
const LEVEL_LABEL: Record<Organization['level'], string> = { national: 'Respublika', region: 'Viloyat', district: 'Tuman (shahar)' };

type View = 'table' | 'tree';
type LevelFilter = 'all' | 'region' | 'district';
type OrgRow = { o: Organization; region?: string; last?: string; reports: number; users: number };
type DialogState = null | { kind: 'create' } | { kind: 'move'; orgId: string };

function OrgStatusPill({ status }: { status: Organization['status'] }) {
  return status === 'active' ? (
    <span className={cn('inline-flex h-[22px] items-center gap-1.5 rounded-full px-2 text-[12px] font-medium whitespace-nowrap', TONE.green)}>
      <span className="size-1.5 rounded-full bg-[#2bb596]" /> Faol
    </span>
  ) : (
    <span className={cn('inline-flex h-[22px] items-center gap-1.5 rounded-full px-2 text-[12px] font-medium whitespace-nowrap', TONE.slate)}>
      <span className="size-1.5 rounded-full bg-[#a4acb9]" /> Arxivda
    </span>
  );
}

export function OrgRegistry({ readOnly }: { readOnly?: boolean }) {
  const params = useSearchParams();
  const router = useRouter();
  const orgs = useOrgs();
  const regions = useRegions();
  const moderation = useDb((s) => s.moderation);
  const submissions = useDb((s) => s.submissions);
  const users = useDb((s) => s.users);
  const [q, setQ] = useState('');
  const [showArchived, setShowArchived] = useState(false);
  const paramOrg = params.get('org');
  const regionOf = (id: string | null) => (id ? orgs.find((o) => o.id === id)?.regionId : undefined);
  const [open, setOpen] = useState<Set<string>>(() => new Set([regionOf(paramOrg) ?? 'nm']));
  const [selId, setSelId] = useState<string>(paramOrg ?? 'org-r-nm');
  // ?org= bilan kelinsa (⌘K, reyting) — darhol tashkilot kartasi ochiladi
  const [view, setView] = useState<View>(paramOrg ? 'tree' : 'table');
  const [level, setLevel] = useState<LevelFilter>('all');
  const [regionFilter, setRegionFilter] = useState('all');
  // URL'dagi ?org= o'zgarsa (⌘K, reytingdan o'tish) — tanlov va daraxt shu tashkilotga ko'chadi
  const [seenParam, setSeenParam] = useState(paramOrg);
  if (paramOrg !== seenParam) {
    setSeenParam(paramOrg);
    if (paramOrg) {
      setSelId(paramOrg);
      setView('tree');
      const r = regionOf(paramOrg);
      if (r && !open.has(r)) setOpen(new Set([...open, r]));
    }
  }
  const [dialog, setDialog] = useState<DialogState>(null);
  const tab = params.get('tab') === 'moderation' && !readOnly ? 'moderation' : 'registry';
  const sel = orgs.find((o) => o.id === selId) ?? null;
  const pending = moderation.filter((m) => m.status === 'pending');
  const moveOrg = dialog?.kind === 'move' ? orgs.find((o) => o.id === dialog.orgId) : undefined;

  const tree = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return regions.map((r) => {
      const regional = orgs.find((o) => o.level === 'region' && o.regionId === r.id);
      const kids = orgs
        .filter((o) => o.level === 'district' && o.regionId === r.id && (showArchived || o.status === 'active'))
        .filter((o) => !needle || o.name.toLowerCase().includes(needle) || o.shortName.toLowerCase().includes(needle))
        .sort((a, b) => a.shortName.localeCompare(b.shortName, 'uz'));
      const match = !needle || r.name.toLowerCase().includes(needle) || (regional && regional.name.toLowerCase().includes(needle)) || kids.length > 0;
      return { region: r, regional, kids, match };
    });
  }, [regions, orgs, q, showArchived]);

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
    const userCount = new Map<string, number>();
    for (const u of users) if (u.orgId) userCount.set(u.orgId, (userCount.get(u.orgId) ?? 0) + 1);
    const levelOrder = { national: 0, region: 1, district: 2 } as const;
    return orgs
      .filter((o) => showArchived || o.status === 'active')
      .filter((o) => level === 'all' || o.level === level)
      .filter((o) => regionFilter === 'all' || (o.regionId === regionFilter && o.level !== 'national'))
      .map((o) => {
        const a = activity.get(o.id);
        const hist = o.history.at(-1)?.at;
        const last = [a?.last, hist].filter(Boolean).sort().at(-1);
        return { o, region: o.level === 'national' ? undefined : regionName.get(o.regionId), last, reports: a?.reports ?? 0, users: userCount.get(o.id) ?? 0 };
      })
      .sort((x, y) => (x.region ?? '').localeCompare(y.region ?? '', 'uz') || levelOrder[x.o.level] - levelOrder[y.o.level] || x.o.shortName.localeCompare(y.o.shortName, 'uz'));
  }, [orgs, regions, users, activity, showArchived, level, regionFilter]);

  const totals = { regions: orgs.filter((o) => o.level === 'region' && o.status === 'active').length, districts: orgs.filter((o) => o.level === 'district' && o.status === 'active').length };
  const national = orgs.find((o) => o.level === 'national');

  const openCard = (o: Organization) => {
    setSelId(o.id);
    if (o.regionId && !open.has(o.regionId)) setOpen(new Set([...open, o.regionId]));
    setView('tree');
    // tor ekranda daraxt kartadan yuqorida — kartaga aylantiramiz
    if (window.innerWidth < 1024) setTimeout(() => document.getElementById('org-card')?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 50);
  };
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
              <DropdownMenuItem onClick={() => openCard(r.o)}>
                <Eye /> Kartani ochish
              </DropdownMenuItem>
              {!readOnly && r.o.level !== 'national' && (
                <>
                  <DropdownMenuSeparator />
                  {r.o.level === 'district' && (
                    <DropdownMenuItem onClick={() => setDialog({ kind: 'move', orgId: r.o.id })}>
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

  const viewSwitcher = (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="outline" aria-label={view === 'table' ? "Jadval ko'rinishi" : "Daraxt ko'rinishi"}>
          {view === 'table' ? <Table2 className="text-[var(--color-primary-hex)]" /> : <ListTree className="text-[var(--color-primary-hex)]" />}
          {/* mobilda faqat ikonka — amallar bir qatorga sig'adi */}
          <span className="hidden sm:inline">{view === 'table' ? "Jadval ko'rinishi" : "Daraxt ko'rinishi"}</span>
          <ChevronDown className="text-muted-foreground" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="w-52">
        {(
          [
            ['table', "Jadval ko'rinishi", Table2],
            ['tree', "Daraxt ko'rinishi", ListTree],
          ] as const
        ).map(([v, l, I]) => (
          <DropdownMenuItem key={v} onClick={() => setView(v)}>
            <I /> {l}
            {view === v && <Check className="ml-auto text-[var(--color-primary-hex)]" />}
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  );

  return (
    <div className="space-y-6">
      {/* boshqa sahifalar bilan bir xil ritm: ko'rinadigan sarlavha + izoh */}
      <PageHeader
        title="Tashkilotlar"
        description={`Milliy kutubxona · ${totals.regions} hududiy AKM · ${totals.districts} tuman (shahar) AKM — jami ${totals.regions + totals.districts} monitoring obyekti`}
        className="mb-0"
      />
      <Tabs value={tab} onValueChange={(v) => router.replace(v === 'moderation' ? '?tab=moderation' : '?')} className="gap-0">
        {!readOnly && (
          <LineTabsList className="mb-6">
            <LineTabsTrigger value="registry">
              <Building2 className="size-4" /> Ro&apos;yxat
            </LineTabsTrigger>
            <LineTabsTrigger value="moderation">
              <ShieldCheck className="size-4" /> Moderatsiya
              {pending.length > 0 && <Count n={pending.length} className="bg-[var(--color-primary-soft)] text-[var(--color-primary-hex)]" />}
            </LineTabsTrigger>
          </LineTabsList>
        )}
        <TabsContent value="registry" className="space-y-5">
          {/* amallar qatori (Trendora): ko'rinish tanlagich chapda; eksport va asosiy tugma o'ngda */}
          <div className="flex flex-wrap items-center gap-2.5">
            {viewSwitcher}
            <div className="ml-auto flex flex-wrap items-center gap-2.5">
              <Button variant="outline" onClick={doExport} disabled={!tableRows.length} aria-label="Eksport" className="max-sm:w-10 max-sm:px-0">
                <Download /> <span className="hidden sm:inline">Eksport</span>
              </Button>
              {!readOnly && (
                <Button onClick={() => setDialog({ kind: 'create' })}>
                  <Plus /> Tashkilot qo&apos;shish
                </Button>
              )}
            </div>
          </div>

          {view === 'table' ? (
            <DataTable
              rows={tableRows}
              columns={columns}
              rowKey={(r) => r.o.id}
              searchText={(r) => `${r.o.shortName} ${r.o.name} ${r.region ?? ''}`}
              searchPlaceholder="Tashkilot yoki hudud…"
              pageSize={10}
              onRowClick={(r) => openCard(r.o)}
              rowLabel={(r) => `${r.o.shortName} — kartani ochish`}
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
          ) : (
            <div className="grid gap-5 lg:grid-cols-[320px_minmax(0,1fr)]">
              <div className="min-w-0 self-start overflow-hidden rounded-2xl border bg-card shadow-[var(--shadow-card)] lg:sticky lg:top-4">
                <div className="flex min-h-[60px] items-center justify-between gap-2 border-b px-4 py-3">
                  <h2 className="text-[16px] font-semibold tracking-[-0.01em]">Tuzilma</h2>
                  <span className="inline-flex h-[22px] items-center rounded-full bg-secondary px-2 text-[12px] font-medium text-muted-foreground tabular">{totals.regions + totals.districts + (national ? 1 : 0)}</span>
                </div>
                <div className="space-y-3 border-b p-3">
                  <div className="relative">
                    <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
                    <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Tashkilot yoki hudud…" className="pl-9" aria-label="Daraxtda qidirish" />
                  </div>
                  <label className="flex cursor-pointer items-center justify-between gap-2 px-1 text-[13px] text-muted-foreground">
                    Arxivdagilarni ko&apos;rsatish
                    <Switch checked={showArchived} onCheckedChange={setShowArchived} aria-label="Arxivdagilarni ko'rsatish" />
                  </label>
                </div>
                <div className="max-h-[70vh] overflow-y-auto p-2 text-sm">
                  <button
                    type="button"
                    onClick={() => national && setSelId(national.id)}
                    className={cn('mb-1 flex w-full items-center gap-2.5 rounded-[10px] px-2 py-2 text-left font-semibold transition-colors hover:bg-secondary', sel?.id === national?.id && 'bg-[var(--color-primary-soft)] text-[var(--color-primary-hex)] hover:bg-[var(--color-primary-soft)]')}
                    disabled={!national}
                  >
                    <span className="flex size-7 shrink-0 items-center justify-center rounded-full bg-primary text-white">
                      <Landmark className="size-3.5" />
                    </span>
                    Respublika
                  </button>
                  {tree
                    .filter((t) => t.match)
                    .map(({ region, regional, kids }) => {
                      const isOpen = open.has(region.id) || Boolean(q);
                      const regionSel = sel?.id === regional?.id;
                      return (
                        <div key={region.id} className="mt-0.5">
                          <div className={cn('group flex items-center gap-1 rounded-[10px] pr-1.5 transition-colors', regionSel ? 'bg-[var(--color-primary-soft)]' : 'hover:bg-secondary')}>
                            <button
                              className="rounded-md p-1.5 text-muted-foreground hover:text-foreground"
                              onClick={() =>
                                setOpen((o) => {
                                  const n = new Set(o);
                                  if (n.has(region.id)) n.delete(region.id);
                                  else n.add(region.id);
                                  return n;
                                })
                              }
                              aria-label={isOpen ? 'Yopish' : 'Ochish'}
                              aria-expanded={isOpen}
                            >
                              <ChevronRight className={cn('size-3.5 transition-transform', isOpen && 'rotate-90')} />
                            </button>
                            <button onClick={() => regional && setSelId(regional.id)} className={cn('flex min-w-0 flex-1 items-center gap-2 py-1.5 text-left', regionSel && 'text-[var(--color-primary-hex)]')}>
                              <OrgAvatar name={region.name} size="sm" />
                              <span className={cn('min-w-0 flex-1 truncate text-[13.5px] font-medium', regionSel && 'font-semibold')}>{region.name}</span>
                              <span className="shrink-0 rounded-full bg-secondary px-1.5 text-[11px] font-medium text-muted-foreground tabular">{kids.length}</span>
                            </button>
                          </div>
                          {isOpen && (
                            <ul className="mt-0.5 mb-1 ml-[22px] space-y-px border-l border-dashed pl-2">
                              {kids.map((o) => (
                                <li key={o.id}>
                                  <button
                                    onClick={() => setSelId(o.id)}
                                    className={cn(
                                      'flex w-full items-center gap-2 rounded-[8px] px-2 py-1.5 text-left text-[13px] transition-colors hover:bg-secondary',
                                      sel?.id === o.id && 'bg-[var(--color-primary-soft)] font-medium text-[var(--color-primary-hex)] hover:bg-[var(--color-primary-soft)]',
                                      o.status === 'archived' && 'text-muted-foreground line-through',
                                    )}
                                  >
                                    <span className={cn('size-1.5 shrink-0 rounded-full', o.status === 'archived' ? 'bg-[#a4acb9]' : 'bg-[#2bb596]')} />
                                    <span className="truncate">{o.shortName}</span>
                                  </button>
                                </li>
                              ))}
                              {kids.length === 0 && <li className="px-2 py-1 text-xs text-muted-foreground">Tuman AKM yo&apos;q</li>}
                            </ul>
                          )}
                        </div>
                      );
                    })}
                </div>
              </div>
              {sel ? (
                <OrgCard org={sel} readOnly={readOnly} onMove={() => setDialog({ kind: 'move', orgId: sel.id })} onBack={() => setView('table')} />
              ) : (
                <EmptyState icon={<Building2 />} title="Tashkilotni tanlang" description="Chapdagi daraxtdan tashkilotni tanlang." />
              )}
            </div>
          )}
        </TabsContent>
        <TabsContent value="moderation">
          <ModerationList />
        </TabsContent>
      </Tabs>
      {dialog?.kind === 'create' && (
        <CreateOrgDialog
          onClose={() => setDialog(null)}
          onCreated={(id) => {
            setSelId(id);
            setView('tree');
          }}
        />
      )}
      {moveOrg && <MoveDialog org={moveOrg} onClose={() => setDialog(null)} />}
    </div>
  );
}

function OrgCard({ org, readOnly, onMove, onBack }: { org: Organization; readOnly?: boolean; onMove: () => void; onBack: () => void }) {
  const src = useSource();
  const users = useDb((s) => s.users);
  const campaigns = useCampaigns();
  const subs = useAllOrgSubmissions(org.id);
  const regions = useRegions();
  const completeness = profileCompleteness(org);
  const orgUsers = users.filter((u) => u.orgId === org.id);
  const scores = useMemo(
    () =>
      campaigns
        .filter((c) => subs.some((s) => s.campaignId === c.id))
        .map((c) => ({ c, r: orgCampaignResult(src, c.id, org.id) })),
    [campaigns, subs, src, org.id],
  );
  const lastScore = [...scores].reverse().find((x) => x.r?.score)?.r?.score?.total ?? null;
  const region = regions.find((r) => r.id === org.regionId);
  const email = org.profile.contacts.email ?? org.profile.director.email;
  const phone = org.profile.contacts.phones[0] ?? org.profile.director.phone;

  return (
    <div id="org-card" className="min-w-0 scroll-mt-4 space-y-5">
      <section className="overflow-hidden rounded-2xl border bg-card shadow-[var(--shadow-card)]">
        <div className="flex flex-col gap-4 p-5 md:flex-row md:items-start">
          <div className="flex min-w-0 flex-1 items-start gap-4">
            <OrgAvatar name={org.name} size="lg" />
            <div className="min-w-0">
              <h2 className="text-[18px] leading-snug font-semibold tracking-[-0.01em]">{org.name}</h2>
              <div className="mt-2 flex flex-wrap items-center gap-1.5">
                <OrgStatusPill status={org.status} />
                <Chip>{org.type}</Chip>
                <Chip>{LEVEL_LABEL[org.level]}</Chip>
                {region && (
                  <Chip>
                    <MapPin className="size-3" /> {region.name}
                  </Chip>
                )}
              </div>
              {(email || phone) && (
                <div className="mt-2.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-[13px] text-muted-foreground">
                  {email && (
                    <span className="inline-flex min-w-0 items-center gap-1.5">
                      <Mail className="size-3.5 shrink-0" /> <span className="truncate">{email}</span>
                    </span>
                  )}
                  {phone && (
                    <span className="inline-flex items-center gap-1.5 tabular">
                      <Phone className="size-3.5 shrink-0" /> {phone}
                    </span>
                  )}
                </div>
              )}
            </div>
          </div>
          <div className="flex shrink-0 flex-wrap gap-2">
            <Button variant="outline" size="sm" onClick={onBack}>
              <ChevronLeft /> Jadvalga
            </Button>
            {!readOnly && org.level !== 'national' && (
              <>
                {org.level === 'district' && (
                  <Button variant="outline" size="sm" onClick={onMove}>
                    <MoveRight /> Ko&apos;chirish
                  </Button>
                )}
                <Button
                  variant="outline"
                  size="sm"
                  onClick={async () => {
                    await orgsApi.setStatus(org.id, org.status === 'active' ? 'archived' : 'active');
                    toast.success(org.status === 'active' ? 'Arxivlandi (tarix saqlanadi)' : 'Qayta faollashtirildi');
                  }}
                >
                  {org.status === 'active' ? <Archive /> : <ArchiveRestore />} {org.status === 'active' ? 'Arxivlash' : 'Faollashtirish'}
                </Button>
              </>
            )}
          </div>
        </div>
        <div className="grid grid-cols-2 border-t sm:grid-cols-4">
          <div className="flex items-center gap-3 border-r px-5 py-4">
            <ProgressRing value={completeness.pct / 100} size={40} stroke={4} label={<span className="text-[10px]">{completeness.pct}%</span>} />
            <div className="min-w-0">
              <div className="mono-label">Profil</div>
              <div className="text-[14px] font-medium">{completeness.pct >= 100 ? "to'liq" : "to'ldirilmagan"}</div>
            </div>
          </div>
          <Stat icon={<Users />} label="Foydalanuvchilar" value={orgUsers.length} className="sm:border-r" />
          <Stat icon={<FileText />} label="Hisobotlar" value={subs.length} className="border-t border-r sm:border-t-0" />
          <Stat icon={<Award />} label="Oxirgi ball" value={<ScoreBadge score={lastScore} />} className="border-t sm:border-t-0" />
        </div>
      </section>

      <Tabs defaultValue="profile" className="gap-0">
        <div className="overflow-x-auto [scrollbar-width:none]">
          <LineTabsList className="w-max min-w-full">
            <LineTabsTrigger value="profile">Profil</LineTabsTrigger>
            <LineTabsTrigger value="users">
              Foydalanuvchilar <Count n={orgUsers.length} />
            </LineTabsTrigger>
            <LineTabsTrigger value="reports">
              Hisobotlar tarixi <Count n={subs.length} />
            </LineTabsTrigger>
            <LineTabsTrigger value="scores">Ball</LineTabsTrigger>
          </LineTabsList>
        </div>
        <TabsContent value="profile" className="mt-5">
          <ProfileEditor key={org.id} org={org} readOnly={readOnly} bypassModeration compactNav />
        </TabsContent>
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
            <Section title="Hisobotlar tarixi" description="Oxirgi 60 ta hisobot" bodyClassName="p-0">
              <div className="overflow-x-auto px-4 pt-4 pb-2">
                <table className="w-full min-w-[560px] border-separate border-spacing-0 text-sm">
                  <thead>
                    <tr className="[&>th]:h-10 [&>th]:border-y [&>th]:bg-secondary [&>th]:px-3.5 [&>th]:text-[13px] [&>th]:font-medium [&>th]:text-muted-foreground [&>th:first-child]:rounded-l-[10px] [&>th:first-child]:border-l [&>th:last-child]:rounded-r-[10px] [&>th:last-child]:border-r">
                      <th className="text-left">Davr</th>
                      <th className="text-left">Shakl</th>
                      <th className="text-left">Holat</th>
                      <th className="text-left">Yuborilgan</th>
                      <th className="text-right">Ball</th>
                    </tr>
                  </thead>
                  <tbody>
                    {[...subs]
                      .sort((a, b) => (src.campaign(b.campaignId)?.opensAt ?? '').localeCompare(src.campaign(a.campaignId)?.opensAt ?? ''))
                      .slice(0, 60)
                      .map((s) => (
                        <tr key={s.id} className="transition-colors hover:[&>td]:bg-secondary/60 [&>td]:border-b [&>td]:px-3.5 [&>td]:py-3 [&:last-child>td]:border-b-0">
                          <td className="whitespace-nowrap tabular">{periodShort(src.campaign(s.campaignId)!.period)}</td>
                          <td>
                            <span className="inline-flex h-[22px] items-center rounded-full border bg-card px-2 font-mono text-[12px] font-semibold">{src.template(s.templateId)?.code}</span>
                          </td>
                          <td>
                            <StatusBadge status={s.status} />
                          </td>
                          <td className="whitespace-nowrap text-muted-foreground tabular">{fmtDateTime(s.submittedAt)}</td>
                          <td className="text-right">
                            <ScoreBadge score={subScore(src, s)} />
                          </td>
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
    </div>
  );
}

function Chip({ children, className }: { children: ReactNode; className?: string }) {
  return <span className={cn('inline-flex h-[22px] items-center gap-1 rounded-full border bg-card px-2 text-[12px] font-medium text-muted-foreground', className)}>{children}</span>;
}

function Stat({ icon, label, value, className }: { icon: ReactNode; label: string; value: ReactNode; className?: string }) {
  return (
    <div className={cn('flex items-center gap-3 px-5 py-4', className)}>
      <span className="flex size-9 shrink-0 items-center justify-center rounded-[10px] border bg-card text-muted-foreground shadow-[var(--shadow-xs)] [&_svg]:size-4">{icon}</span>
      <div className="min-w-0">
        <div className="mono-label truncate">{label}</div>
        <div className="text-[16px] font-semibold tabular">{value}</div>
      </div>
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
  const [regionId, setRegionId] = useState('nm');
  const [busy, setBusy] = useState(false);
  const step1Ok = name.trim().length >= 3 && Boolean(shortName.trim());
  const region = regions.find((r) => r.id === regionId);

  const submit = async () => {
    setBusy(true);
    const id = await orgsApi.create({ name: name.trim(), shortName: shortName.trim(), type, level: 'district', parentId: `org-r-${regionId}`, regionId });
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
