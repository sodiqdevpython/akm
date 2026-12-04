'use client';

// B7 / 5.1. Shablonlar katalogi (Trendora «Integrations» kartalar to'ri + jadval ko'rinishi).

import { useMemo, useState } from 'react';
import { useRouter } from 'next/navigation';
import { Archive, CalendarClock, Check, ChevronDown, ChevronRight, ClipboardList, Copy, CopyPlus, Download, FileCheck2, FilePen, FileX2, Grid3x3, LayoutGrid, LayoutTemplate, ListPlus, Megaphone, MoreHorizontal, Plus, Rows3, Search, ShieldCheck, Table2, Target } from 'lucide-react';
import { KpiCard } from '@/components/common/KpiCard';
import { toast } from 'sonner';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Skeleton } from '@/components/ui/skeleton';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuTrigger } from '@/components/ui/dropdown-menu';
import { PageHeader } from '@/components/common/PageHeader';
import { EmptyState, IconHalo } from '@/components/common/states';
import { TONE, type Tone } from '@/components/common/badges';
import { DataTable, type Column } from '@/components/common/DataTable';
import { useCampaigns, useSimulatedLoading, useTemplates } from '@/services/hooks';
import { newVersionState, suggestTemplateCode, templateCodeProblem, templatesApi } from '@/services/api';
import { ConfirmDialog } from '@/components/constructor/ConfirmDialog';
import { fmtDate, fmtDateTime } from '@/lib/format';
import { exportRowsToExcel } from '@/lib/excel/simple';
import { cn } from '@/lib/utils';
import type { Campaign, ReportTemplate } from '@/types';

const KIND = { matrix: 'Matritsa', single_row: 'Bir qatorli', dynamic_list: "Dinamik ro'yxat", plan_fact: 'Reja–fakt', form: 'Forma (anketa)' };
const PER = { quarter: 'Choraklik', half_year: 'Yarim yillik', year: 'Yillik' };
const KIND_ICON: Record<ReportTemplate['kind'], { icon: typeof Grid3x3; tone: Tone }> = {
  matrix: { icon: Grid3x3, tone: 'violet' },
  single_row: { icon: Rows3, tone: 'blue' },
  dynamic_list: { icon: ListPlus, tone: 'green' },
  plan_fact: { icon: Target, tone: 'amber' },
  form: { icon: ClipboardList, tone: 'sky' },
};
const STATUS: Record<ReportTemplate['status'], { label: string; cls: string; dot: string }> = {
  draft: { label: 'Qoralama', cls: TONE.sky, dot: 'bg-[#33b5e5]' },
  published: { label: "E'lon qilingan", cls: TONE.green, dot: 'bg-[#2bb596]' },
  archived: { label: 'Arxiv', cls: TONE.slate, dot: 'bg-[#a4acb9]' },
};
type StatusFilter = 'all' | ReportTemplate['status'];
type View = 'grid' | 'table';
type Row = { t: ReportTemplate; used: Campaign[] };

function StatusPill({ status }: { status: ReportTemplate['status'] }) {
  const s = STATUS[status];
  return (
    <span className={cn('inline-flex h-[22px] shrink-0 items-center gap-1.5 rounded-full px-2 text-[12px] font-medium whitespace-nowrap', s.cls)}>
      <span className={cn('size-1.5 rounded-full', s.dot)} />
      {s.label}
    </span>
  );
}

/** Shakl kodi yozilgan ikonka plitka (Trendora integratsiya logotipi o'rnida) */
function CodeTile({ t, size = 'md' }: { t: ReportTemplate; size?: 'sm' | 'md' }) {
  const K = KIND_ICON[t.kind];
  return (
    <span className={cn('relative inline-flex shrink-0 items-center justify-center rounded-full border bg-secondary', size === 'sm' ? 'size-9' : 'size-11')}>
      <span className={cn('font-mono font-semibold tracking-tight text-foreground', size === 'sm' ? 'text-[11px]' : 'text-[12.5px]')}>{t.code}</span>
      <span className={cn('absolute -right-1 -bottom-1 flex size-5 items-center justify-center rounded-full ring-2 ring-card [&_svg]:size-3', TONE[K.tone])}>
        <K.icon />
      </span>
    </span>
  );
}

export default function TemplatesPage() {
  const loading = useSimulatedLoading();
  const router = useRouter();
  const templates = useTemplates();
  const campaigns = useCampaigns();
  const [dialog, setDialog] = useState<null | { mode: 'new' } | { mode: 'copy'; from: ReportTemplate }>(null);
  const [code, setCode] = useState('');
  const [title, setTitle] = useState('');
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('all');
  const [view, setView] = useState<View>('grid');
  const [q, setQ] = useState('');
  const [confirming, setConfirming] = useState<Row | null>(null);

  const rows = useMemo<Row[]>(
    () =>
      [...templates]
        .sort((a, b) => a.code.localeCompare(b.code, 'uz', { numeric: true }) || b.version - a.version)
        .map((t) => ({ t, used: campaigns.filter((c) => c.templateIds.some((x) => x.templateId === t.id)) })),
    [templates, campaigns],
  );

  const open = (t: ReportTemplate) => router.push(`/manager/templates/${t.id}`);
  const newVersion = (t: ReportTemplate) => {
    const st = newVersionState(t, templates);
    if (st.kind === 'open-draft') {
      toast.info("Bu shaklning qoralamasi allaqachon bor — o'sha ochildi");
      router.push(`/manager/templates/${st.draftId}`);
      return;
    }
    templatesApi
      .newVersionAsync(t.id)
      .then((id) => router.push(`/manager/templates/${id}`))
      .catch((e: Error) => toast.error(e.message));
  };
  const copyOf = (t: ReportTemplate) => {
    setCode(suggestTemplateCode(t.code, templates));
    setTitle(`${t.title} (nusxa)`);
    setDialog({ mode: 'copy', from: t });
  };
  const archiveOrRemove = (r: Row) => {
    const { t } = r;
    try {
      if (t.status === 'draft') {
        templatesApi.remove(t.id);
        toast.success("Qoralama o'chirildi");
      } else {
        templatesApi.archive(t.id);
        toast.success("Arxivlandi — mavjud hisobot yuborishlar ta'sirlanmaydi");
      }
    } catch (e) {
      toast.error((e as Error).message);
    }
  };

  const actionsMenu = (r: Row, trigger: React.ReactNode) => {
    const t = r.t;
    const nv = newVersionState(t, templates);
    return (
      <DropdownMenu>
        <DropdownMenuTrigger asChild>{trigger}</DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-52">
          <DropdownMenuItem onClick={() => open(t)}>
            <LayoutTemplate /> Konstruktorda ochish
          </DropdownMenuItem>
          {nv.kind === 'open-draft' ? (
            <DropdownMenuItem onClick={() => newVersion(t)}>
              <FilePen /> Qoralamani ochish
            </DropdownMenuItem>
          ) : (
            <DropdownMenuItem disabled={nv.kind === 'disabled'} onClick={() => newVersion(t)} title={nv.kind === 'disabled' ? nv.reason : undefined}>
              <CopyPlus /> Yangi versiya
            </DropdownMenuItem>
          )}
          <DropdownMenuItem onClick={() => copyOf(t)}>
            <Copy /> Nusxa olish
          </DropdownMenuItem>
          <DropdownMenuSeparator />
          <DropdownMenuItem variant={t.status === 'draft' ? 'destructive' : 'default'} disabled={t.status === 'archived'} onClick={() => setConfirming(r)}>
            {t.status === 'draft' ? <FileX2 /> : <Archive />} {t.status === 'draft' ? "O'chirish" : 'Arxivlash'}
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    );
  };

  const columns: Column<Row>[] = [
    {
      key: 'title',
      header: 'Shakl',
      cell: (r) => (
        <span className="flex min-w-0 items-center gap-3">
          <CodeTile t={r.t} size="sm" />
          <span className="min-w-0">
            <span className="block max-w-[420px] truncate font-medium text-foreground">{r.t.title}</span>
            <span className="block text-[12.5px] text-muted-foreground">
              {KIND[r.t.kind]} · {PER[r.t.periodicity]}
            </span>
          </span>
        </span>
      ),
      sort: (r) => r.t.code,
      exportValue: (r) => r.t.title,
    },
    { key: 'code', header: 'Kod', cell: (r) => r.t.code, exportValue: (r) => r.t.code, className: 'hidden', headClassName: 'hidden' },
    { key: 'kind', header: 'Turi', cell: (r) => KIND[r.t.kind], exportValue: (r) => KIND[r.t.kind], className: 'hidden', headClassName: 'hidden' },
    { key: 'per', header: 'Davriylik', cell: (r) => PER[r.t.periodicity], exportValue: (r) => PER[r.t.periodicity], className: 'hidden', headClassName: 'hidden' },
    {
      key: 'ver',
      header: 'Versiya',
      align: 'center',
      cell: (r) => <span className="inline-flex h-[22px] items-center rounded-full border bg-card px-2 font-mono text-[12px] font-medium tabular">v{r.t.version}</span>,
      sort: (r) => r.t.version,
      exportValue: (r) => r.t.version,
    },
    { key: 'status', header: 'Holat', cell: (r) => <StatusPill status={r.t.status} />, sort: (r) => r.t.status, exportValue: (r) => STATUS[r.t.status].label },
    {
      key: 'rules',
      header: 'Qoidalar',
      align: 'right',
      cell: (r) => (
        <span className="inline-flex items-center gap-1.5 tabular">
          <ShieldCheck className="size-3.5 text-[var(--color-text-faint)]" />
          {r.t.rules.length}
        </span>
      ),
      sort: (r) => r.t.rules.length,
      exportValue: (r) => r.t.rules.length,
      hideBelow: 'sm',
    },
    { key: 'used', header: "Hisobot yuborishlarda", cell: (r) => (r.used.length ? `${r.used.length} ta` : <span className="text-muted-foreground">—</span>), sort: (r) => r.used.length, exportValue: (r) => r.used.map((c) => c.period).join(', '), hideBelow: 'md' },
    { key: 'upd', header: "Oxirgi o'zgarish", cell: (r) => <span className="text-muted-foreground tabular">{fmtDateTime(r.t.updatedAt)}</span>, sort: (r) => r.t.updatedAt, exportValue: (r) => fmtDateTime(r.t.updatedAt), hideBelow: 'lg' },
    {
      key: 'act',
      header: '',
      align: 'right',
      cell: (r) => (
        <div onClick={(e) => e.stopPropagation()}>
          {actionsMenu(
            r,
            <Button variant="ghost" size="icon-sm" aria-label="Amallar">
              <MoreHorizontal />
            </Button>,
          )}
        </div>
      ),
    },
  ];

  // kod arxivlanmagan shakllar orasida yagona bo'lishi kerak (hisobot identifikatorlari va havolalar kodga bog'langan)
  const codeError = code.trim() ? templateCodeProblem(code.trim().toUpperCase(), undefined, templates) : null;
  const create = () => {
    const c = code.trim().toUpperCase();
    if (!c || !title.trim() || codeError) return;
    const made =
      dialog?.mode === 'copy'
        ? templatesApi.duplicateAsync(dialog.from.id, c, title.trim())
        : templatesApi.createAsync({ code: c, title: title.trim(), rows: [], columns: [] });
    made
      .then((id) => {
        setDialog(null);
        router.push(`/manager/templates/${id}`);
      })
      .catch((e: Error) => toast.error(e.message));
  };

  const count = (st: ReportTemplate['status']) => rows.filter((r) => r.t.status === st).length;
  const byStatus = statusFilter === 'all' ? rows : rows.filter((r) => r.t.status === statusFilter);
  const needle = q.trim().toLowerCase();
  const gridRows = needle ? byStatus.filter((r) => `${r.t.code} ${r.t.title}`.toLowerCase().includes(needle)) : byStatus;
  const kpiRing = (st: StatusFilter) => cn(statusFilter === st && 'ring-2 ring-[var(--ring)]/40');

  const doExport = () => {
    const cols = columns.filter((c) => c.exportValue);
    exportRowsToExcel(
      'shablonlar',
      cols.map((c) => (typeof c.header === 'string' ? c.header : c.key)),
      gridRows.map((r) => cols.map((c) => c.exportValue!(r) ?? '')),
    );
  };

  const statusSegment = (
    <div className="inline-flex h-10 max-w-full items-center overflow-x-auto rounded-[10px] border bg-secondary p-1" role="group" aria-label="Holat bo'yicha filtr">
      {(
        [
          ['all', 'Barchasi', rows.length],
          ['published', "E'lon qilingan", count('published')],
          ['draft', 'Qoralama', count('draft')],
          ['archived', 'Arxiv', count('archived')],
        ] as const
      ).map(([v, l, n]) => (
        <button
          key={v}
          type="button"
          onClick={() => setStatusFilter(v)}
          aria-pressed={statusFilter === v}
          className={cn(
            'inline-flex h-full items-center gap-1.5 rounded-[7px] px-3 text-[13px] font-medium whitespace-nowrap transition',
            statusFilter === v ? 'bg-card text-foreground shadow-[var(--shadow-xs)]' : 'text-muted-foreground hover:text-foreground',
          )}
        >
          {l} <span className="text-[12px] text-[var(--color-text-faint)] tabular">{n}</span>
        </button>
      ))}
    </div>
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title="Hisobot shakllari"
        description="E'lon qilingan versiya o'zgarmaydi — tahrir faqat yangi versiyada, hisobot yuborishlar aniq versiyaga bog'lanadi"
        className="mb-0"
      />

      {/* amallar qatori — Trendora: ko'rinish tanlagich chapda, eksport va asosiy tugma o'ngda */}
      <div className="flex flex-wrap items-center gap-2.5">
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="outline" aria-label={view === 'grid' ? "Kartalar ko'rinishi" : "Jadval ko'rinishi"}>
              {view === 'grid' ? <LayoutGrid className="text-[var(--color-primary-hex)]" /> : <Table2 className="text-[var(--color-primary-hex)]" />}
              {/* mobilda faqat ikonka — amallar bir qatorga sig'adi */}
              <span className="hidden sm:inline">{view === 'grid' ? "Kartalar ko'rinishi" : "Jadval ko'rinishi"}</span>
              <ChevronDown className="text-muted-foreground" />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="start" className="w-52">
            {(
              [
                ['grid', "Kartalar ko'rinishi", LayoutGrid],
                ['table', "Jadval ko'rinishi", Table2],
              ] as const
            ).map(([v, l, I]) => (
              <DropdownMenuItem key={v} onClick={() => setView(v)}>
                <I /> {l}
                {view === v && <Check className="ml-auto text-[var(--color-primary-hex)]" />}
              </DropdownMenuItem>
            ))}
          </DropdownMenuContent>
        </DropdownMenu>
        <div className="ml-auto flex flex-wrap items-center gap-2.5">
          {view === 'grid' && (
            <Button variant="outline" onClick={doExport} disabled={!gridRows.length}>
              <Download /> Eksport
            </Button>
          )}
          <Button
            onClick={() => {
              setCode('');
              setTitle('');
              setDialog({ mode: 'new' });
            }}
          >
            <Plus /> Yangi shakl
          </Button>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
        <KpiCard label="E'lon qilingan" value={count('published')} sub="amaldagi shakllar" icon={<FileCheck2 />} accent="green" onClick={() => setStatusFilter(statusFilter === 'published' ? 'all' : 'published')} className={kpiRing('published')} />
        <KpiCard label="Qoralamalar" value={count('draft')} sub="tahrirda" icon={<FilePen />} accent="blue" onClick={() => setStatusFilter(statusFilter === 'draft' ? 'all' : 'draft')} className={kpiRing('draft')} />
        <KpiCard label="Arxiv" value={count('archived')} sub="eski versiyalar" icon={<Archive />} accent="slate" onClick={() => setStatusFilter(statusFilter === 'archived' ? 'all' : 'archived')} className={kpiRing('archived')} />
        <KpiCard label="Qoidalar" value={rows.filter((r) => r.t.status === 'published').reduce((a, r) => a + r.t.rules.length, 0)} sub="qo'lda yozilgan" icon={<ShieldCheck />} accent="violet" />
      </div>

      {view === 'table' ? (
        <DataTable
          rows={byStatus}
          columns={columns}
          rowKey={(r) => r.t.id}
          loading={loading}
          onRowClick={(r) => open(r.t)}
          searchText={(r) => `${r.t.code} ${r.t.title}`}
          searchPlaceholder="Kod yoki nom bo'yicha…"
          exportName="shablonlar"
          pageSize={30}
          rowClassName={(r) => (r.t.status === 'archived' ? 'opacity-70' : undefined)}
          toolbar={statusSegment}
        />
      ) : (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-2.5">
            {statusSegment}
            <div className="relative w-full sm:ml-auto sm:w-64">
              <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
              <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Kod yoki nom bo'yicha…" className="pl-9" aria-label="Shakllarni qidirish" />
            </div>
          </div>
          {loading ? (
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {Array.from({ length: 6 }).map((_, i) => (
                <Skeleton key={i} className="h-[232px] rounded-2xl" />
              ))}
            </div>
          ) : gridRows.length === 0 ? (
            <EmptyState icon={<LayoutTemplate />} title="Shakl topilmadi" description="Filtr yoki qidiruv shartini o'zgartiring yoki yangi shakl yarating." />
          ) : (
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {gridRows.map((r) => (
                <TemplateCard key={r.t.id} row={r} onOpen={() => open(r.t)} menu={actionsMenu(r, <Button variant="ghost" size="icon-sm" aria-label="Amallar" className="text-muted-foreground max-sm:size-10"><MoreHorizontal /></Button>)} />
              ))}
            </div>
          )}
        </div>
      )}

      <Dialog open={Boolean(dialog)} onOpenChange={(o) => !o && setDialog(null)}>
        <DialogContent className="sm:max-w-[440px]">
          <div className="flex flex-col items-center gap-3 pt-1 text-center">
            <IconHalo>{dialog?.mode === 'copy' ? <Copy /> : <LayoutTemplate />}</IconHalo>
            <DialogHeader className="items-center pr-0">
              <DialogTitle className="text-[20px]">{dialog?.mode === 'copy' ? `Nusxa: ${dialog.from.code}` : 'Yangi shakl'}</DialogTitle>
              <DialogDescription>
                {dialog?.mode === 'copy' ? "Tuzilma va qoidalar nusxalanadi — yangi kod bilan qoralama yaratiladi." : "Bo'sh qoralama yaratiladi va konstruktorda ochiladi."}
              </DialogDescription>
            </DialogHeader>
          </div>
          <div className="grid grid-cols-[96px_minmax(0,1fr)] gap-3">
            <div className="space-y-1.5">
              <Label htmlFor="tpl-code">Kod</Label>
              <Input id="tpl-code" value={code} onChange={(e) => setCode(e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, ''))} placeholder="J11" className="font-mono" aria-invalid={Boolean(codeError)} aria-describedby="tpl-code-hint" />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="tpl-title">Nomi</Label>
              <Input id="tpl-title" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Masalan: Kitob fondi harakati" onKeyDown={(e) => e.key === 'Enter' && create()} />
            </div>
          </div>
          {codeError ? (
            <p id="tpl-code-hint" className="-mt-2 text-[12.5px] text-[var(--tone-rose-fg)]">
              {codeError}
            </p>
          ) : (
            <p id="tpl-code-hint" className="-mt-2 text-[12.5px] text-muted-foreground">
              Kod yagona bo&apos;lishi va e&apos;lon qilingandan keyin o&apos;zgarmaydi. Mavjud qoralama (masalan J7, J8) bo&apos;lsa — katalogdan uni oching.
            </p>
          )}
          <DialogFooter className="sm:grid sm:grid-cols-2">
            <Button variant="outline" onClick={() => setDialog(null)}>
              Bekor qilish
            </Button>
            <Button onClick={create} disabled={!code.trim() || !title.trim() || Boolean(codeError)}>
              Yaratish <ChevronRight />
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <ConfirmDialog
        open={confirming !== null}
        onOpenChange={(o) => !o && setConfirming(null)}
        title={confirming ? (confirming.t.status === 'draft' ? `«${confirming.t.code} v${confirming.t.version}» qoralamasi o'chirilsinmi?` : `«${confirming.t.code} v${confirming.t.version}» arxivlansinmi?`) : ''}
        description={
          confirming?.t.status === 'draft'
            ? "Qoralama butunlay o'chiriladi — qaytarib bo'lmaydi."
            : "Arxivdagi versiya yangi hisobot yuborishlarda tanlanmaydi. Mavjud hisobot yuborishlar va ulardagi hisobotlar o'zgarmaydi."
        }
        confirmLabel={confirming?.t.status === 'draft' ? "O'chirish" : 'Arxivlash'}
        destructive
        onConfirm={() => confirming && archiveOrRemove(confirming)}
      >
        {confirming && <UsageNote row={confirming} templates={templates} />}
      </ConfirmDialog>
    </div>
  );
}

const CAMPAIGN_STATUS: Record<Campaign['status'], string> = { draft: 'qoralama', published: 'faol', closed: 'yopilgan' };

/** Arxivlash/o'chirish oynasi: shakl qaysi e'lonlarda ishlatilgani va oxirgi versiya ogohlantirishi */
function UsageNote({ row, templates }: { row: Row; templates: ReportTemplate[] }) {
  const { t, used } = row;
  const lastPublished = t.status === 'published' && !templates.some((x) => x.familyId === t.familyId && x.id !== t.id && x.status === 'published');
  return (
    <div className="space-y-2.5 text-[13px]">
      {used.length > 0 ? (
        <div className="rounded-xl border">
          <div className="border-b px-3.5 py-2 font-medium">
            {used.length} ta hisobot yuborishda ishlatilgan
          </div>
          <ul className="max-h-44 divide-y overflow-y-auto">
            {used.map((c) => (
              <li key={c.id} className="flex items-center gap-2 px-3.5 py-2">
                <Megaphone className="size-3.5 shrink-0 text-[var(--color-text-faint)]" />
                <span className="min-w-0 flex-1 truncate">{c.title}</span>
                <span className="shrink-0 text-[12px] text-muted-foreground">{CAMPAIGN_STATUS[c.status]}</span>
              </li>
            ))}
          </ul>
        </div>
      ) : (
        <p className="text-muted-foreground">Bu versiya hech bir hisobot yuborishda ishlatilmagan.</p>
      )}
      {lastPublished && (
        <p className="rounded-xl bg-[var(--tone-amber-bg)] px-3.5 py-2.5 text-[var(--tone-amber-fg)]">
          Bu «{t.code}» shaklining amaldagi yagona versiyasi: arxivlangach shakl yangi hisobot yuborishlarda bo&apos;lmaydi.
        </p>
      )}
    </div>
  );
}

function TemplateCard({ row, onOpen, menu }: { row: Row; onOpen: () => void; menu: React.ReactNode }) {
  const { t, used } = row;
  const description = t.description?.trim() || `${KIND[t.kind]} shakl, ${PER[t.periodicity].toLowerCase()} to'ldiriladi. ${t.rows.length} ta qator, ${t.rules.length} ta tekshiruv qoidasi.`;
  return (
    <article
      className={cn(
        'group flex min-w-0 flex-col rounded-2xl border bg-card shadow-[var(--shadow-card)] transition hover:border-[var(--color-primary-ghost)] hover:shadow-[var(--shadow-card-hover)]',
        t.status === 'archived' && 'opacity-75',
      )}
    >
      <button type="button" onClick={onOpen} className="flex min-w-0 flex-1 flex-col p-5 pb-4 text-left outline-none focus-visible:ring-3 focus-visible:ring-ring/30 rounded-t-2xl">
        <div className="flex items-start justify-between gap-3">
          <CodeTile t={t} />
          <StatusPill status={t.status} />
        </div>
        <h3 className="mt-4 line-clamp-1 text-[16px] leading-6 font-semibold tracking-[-0.01em] text-foreground">{t.title}</h3>
        <p className="mt-1.5 line-clamp-2 min-h-[40px] text-[13.5px] leading-5 text-muted-foreground">{description}</p>
        <div className="mt-3.5 flex flex-wrap items-center gap-x-3 gap-y-1.5 text-[12.5px] text-muted-foreground">
          <span className="inline-flex items-center gap-1">
            <CalendarClock className="size-3.5 text-[var(--color-text-faint)]" />
            {PER[t.periodicity]}
          </span>
          <span className="inline-flex items-center gap-1">
            <ShieldCheck className="size-3.5 text-[var(--color-text-faint)]" />
            {t.rules.length} qoida
          </span>
          <span className="inline-flex items-center gap-1">
            <Megaphone className="size-3.5 text-[var(--color-text-faint)]" />
            {used.length ? `${used.length} ta hisobot yuborishda` : "hisobot yuborishlarda yo'q"}
          </span>
        </div>
      </button>
      <div className="flex items-center gap-2 border-t px-5 py-3">
        <Button variant="outline" size="sm" onClick={onOpen}>
          Konstruktor <ChevronRight />
        </Button>
        <span className="ml-auto inline-flex h-[22px] items-center rounded-full border bg-card px-2 font-mono text-[12px] font-medium tabular">v{t.version}</span>
        <span className="hidden text-[12px] text-[var(--color-text-faint)] tabular min-[420px]:inline">{fmtDate(t.updatedAt)}</span>
        {menu}
      </div>
    </article>
  );
}
