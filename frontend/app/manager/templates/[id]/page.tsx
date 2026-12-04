'use client';

// B7. Konstruktor muharriri: Tuzilma (3 panel) · Tekshiruv qoidalari · Ball · Sinov · Ko'rinish.

import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from 'react';
import { useParams, useRouter } from 'next/navigation';
import { AlertCircle, ArrowLeft, CopyPlus, FilePen, Grid3x3, History, Lock, Megaphone, Redo2, Save, Undo2 } from 'lucide-react';
import { toast } from 'sonner';
import type { ColumnNode, ReportTemplate, RowNode } from '@/types';
import { cn } from '@/lib/utils';
import { Button } from '@/components/ui/button';
import { Switch } from '@/components/ui/switch';
import { Tabs, TabsContent } from '@/components/ui/tabs';
import { Count, LineTabsList, LineTabsTrigger } from '@/components/common/LineTabs';
import { EmptyState, ErrorState, PageSkeleton } from '@/components/common/states';
import { ReportGrid } from '@/components/grid/ReportGrid';
import { StructureTree, type Selection } from '@/components/constructor/StructureTree';
import { PropertiesPanel } from '@/components/constructor/PropertiesPanel';
import { RulesTab } from '@/components/constructor/RulesTab';
import { PublishDialog, ScoringTab, TestTab } from '@/components/constructor/tabs';
import { testValuesFor } from '@/components/constructor/testData';
import { hasDuplicateKeys, remapReferences } from '@/lib/templates/refactor';
import { ConfirmDialog, useUnsavedChangesGuard } from '@/components/constructor/ConfirmDialog';
import {
  addChild,
  addSibling,
  byColPath,
  byRowCode,
  colChildren,
  indent,
  moveWithin,
  nextRowCode,
  outdent,
  removeNode,
  renumber,
  uniqueKey,
  updateNode,
} from '@/components/constructor/treeOps';
import { buildLeafColumns, buildModel, flattenRows, issuesByRule, newIssues, prepare, templatePrecheck, type PrecheckTarget } from '@/lib/validation';
import { useTemplate, useTemplates } from '@/services/hooks';
import { useDb } from '@/services/store';
import { newVersionState, templatesApi } from '@/services/api';
import { fmtDateTime } from '@/lib/format';

// chiziq pastki chegaraga yopishadi (gorizontal aylantirishda vertikal skroll paydo bo'lmasligi uchun)
const TAB_CLS = 'group-data-horizontal/tabs:after:bottom-0';
const STATUS_LABEL = { draft: 'Qoralama', published: "E'lon qilingan", archived: 'Arxiv' } as const;
const STATUS_CHIP = {
  draft: 'bg-[var(--tone-sky-bg)] text-[var(--tone-sky-fg)]',
  published: 'bg-[var(--tone-green-bg)] text-[var(--tone-green-fg)]',
  archived: 'bg-[var(--tone-slate-bg)] text-[var(--tone-slate-fg)]',
} as const;
const STATUS_DOT_CLS = { draft: 'bg-[#33b5e5]', published: 'bg-[#2bb596]', archived: 'bg-[#a4acb9]' } as const;

/** Qoralama mazmuni bir xilmi (updatedAt va undefined maydonlar hisobga olinmaydi) */
function sameContent(a: unknown, b: unknown, top = true): boolean {
  if (a === b) return true;
  if (typeof a !== 'object' || typeof b !== 'object' || a === null || b === null) return false;
  if (Array.isArray(a) !== Array.isArray(b)) return false;
  if (Array.isArray(a)) return a.length === (b as unknown[]).length && a.every((x, i) => sameContent(x, (b as unknown[])[i], false));
  const ao = a as Record<string, unknown>;
  const bo = b as Record<string, unknown>;
  const keys = new Set([...Object.keys(ao), ...Object.keys(bo)]);
  for (const k of keys) {
    if (top && k === 'updatedAt') continue;
    if (ao[k] === undefined && bo[k] === undefined) continue;
    if (!sameContent(ao[k], bo[k], false)) return false;
  }
  return true;
}

const HISTORY_LIMIT = 100;
/** shu oraliqdagi ketma-ket o'zgarishlar (masalan nom yozish) bitta «ortga» qadami bo'ladi */
const COALESCE_MS = 600;

// Dasturiy o'tishda (⌘K palitrasi) saqlanmagan qoralama yo'qolmasligi uchun — sessiya xotirasiga zaxira
const stashKey = (id: string) => `akm:tpl-unsaved:${id}`;
const stashListeners = new Set<() => void>();
const subscribeStash = (cb: () => void) => {
  stashListeners.add(cb);
  return () => void stashListeners.delete(cb);
};
function readStash(id: string): string | null {
  try {
    return sessionStorage.getItem(stashKey(id));
  } catch {
    return null;
  }
}
function writeStash(id: string, value: string | null) {
  try {
    if (value === null) sessionStorage.removeItem(stashKey(id));
    else sessionStorage.setItem(stashKey(id), value);
  } catch {
    /* xotira yopiq — zaxirasiz davom etamiz */
  }
  stashListeners.forEach((f) => f());
}

export default function TemplateEditorPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const stored = useTemplate(id);
  const templates = useTemplates();
  const settings = useDb((s) => s.settings);
  // baseline — do'kondagi (saqlangan) holat; draft — tahrirdagi nusxa
  const [baseline, setBaseline] = useState<ReportTemplate | null>(null);
  const [draft, setDraft] = useState<ReportTemplate | null>(null);
  const [history, setHistory] = useState<{ past: ReportTemplate[]; future: ReportTemplate[] }>({ past: [], future: [] });
  const lastChangeAt = useRef(0);
  const [tab, setTab] = useState('structure');
  const [treeTab, setTreeTab] = useState<'rows' | 'cols'>('rows');
  const [sel, setSel] = useState<Selection>(null);
  const [cellsMap, setCellsMap] = useState(false);
  const [publishing, setPublishing] = useState(false);
  const [removeReq, setRemoveReq] = useState<{ kind: 'row' | 'col'; id: string } | null>(null);
  const [focusRule, setFocusRule] = useState<{ id: string; nonce: number } | null>(null);

  const dirty = useMemo(() => Boolean(draft && baseline && !sameContent(draft, baseline)), [draft, baseline]);

  // do'kondagi versiya o'zgarsa (boshqa shablon, saqlash, e'lon qilish) — saqlanmagan o'zgarish bo'lmasa, qoralamani yangilash
  if (stored && (!baseline || baseline.id !== stored.id || (stored !== baseline && !dirty))) {
    if (!baseline || baseline.id !== stored.id) setHistory({ past: [], future: [] });
    setBaseline(stored);
    setDraft(structuredClone(stored));
  }

  const { dialog: leaveDialog, confirmLeave, discardedRef } = useUnsavedChangesGuard(dirty);

  const model = useMemo(() => (draft ? buildModel(draft) : null), [draft]);
  const resolved = useMemo(() => (draft ? prepare({ template: draft, values: {} }).grid.values : {}), [draft]);
  const sample = useMemo(() => (draft ? testValuesFor(draft) : null), [draft]);
  const testValues = useMemo(() => sample?.values ?? {}, [sample]);
  // e'lon oldi tekshiruvi: buzuq havolalar, formulalar, bo'sh «kimlar to'ldiradi» va h.k.
  const issues = useMemo(
    () => (draft ? templatePrecheck(draft, { templates, settings, values: sample?.values, dynamicRows: sample?.dynamicRows }) : []),
    [draft, templates, settings, sample],
  );
  const ruleIssues = useMemo(() => issuesByRule(issues), [issues]);
  const errorCount = issues.filter((i) => i.level === 'error').length;

  // o'chirish oynasi uchun: tugun, bolalari va o'chirilgach buziladigan havolalar
  const removeInfo = useMemo(() => {
    if (!removeReq || !draft) return null;
    const { kind, id: rid } = removeReq;
    const node = kind === 'row' ? byRowCode(rid)(draft.rows)?.node : byColPath(rid)(draft.columns)?.node;
    if (!node) return null;
    const next = cleanDisabled(kind === 'row' ? { ...draft, rows: removeNode(draft.rows, byRowCode(rid)) } : { ...draft, columns: removeNode(draft.columns, byColPath(rid)) });
    const added = newIssues(templatePrecheck(draft), templatePrecheck(next));
    const ruleIds = Array.from(new Set(added.flatMap((i) => (i.ruleId ? [i.ruleId] : []))));
    const other = added.filter((i) => !i.ruleId);
    const kids = kind === 'row' ? flattenRows((node as RowNode).children ?? []).length : buildLeafColumns((node as ColumnNode).children ?? []).length;
    return { kind, id: rid, label: node.label, kids, ruleIds, other, next };
  }, [removeReq, draft]);

  // dasturiy o'tishda (masalan ⌘K) yo'qolgan qoralama zaxirasi
  const stashRaw = useSyncExternalStore(subscribeStash, () => readStash(id), () => null);
  const stash = useMemo(() => {
    if (!stashRaw || !stored || stored.status !== 'draft') return null;
    try {
      const v = JSON.parse(stashRaw) as { base: string; at: string; draft: ReportTemplate };
      return v.base === stored.updatedAt && v.draft.id === stored.id ? v : null;
    } catch {
      return null;
    }
  }, [stashRaw, stored]);
  const latest = useRef({ draft, baseline, dirty });
  useEffect(() => {
    latest.current = { draft, baseline, dirty };
  });
  useEffect(
    () => () => {
      const l = latest.current;
      if (!l.dirty || !l.draft || !l.baseline || discardedRef.current) return;
      writeStash(l.draft.id, JSON.stringify({ base: l.baseline.updatedAt, at: new Date().toISOString(), draft: l.draft }));
    },
    [discardedRef],
  );

  // klaviatura: Ctrl/⌘+Z — ortga, Shift+Ctrl/⌘+Z (Ctrl+Y) — oldinga, Ctrl/⌘+S — saqlash
  const keys = useRef({ undo: () => {}, redo: () => {}, save: () => {} });
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!(e.metaKey || e.ctrlKey) || e.altKey) return;
      const k = e.key.toLowerCase();
      if (k === 's') {
        e.preventDefault();
        keys.current.save();
        return;
      }
      if (k !== 'z' && k !== 'y') return;
      // matn maydonida — brauzerning o'z matn tahriri; ochiq oynada — tegilmaydi
      const el = e.target as HTMLElement | null;
      if (el?.closest('input, textarea, select, [contenteditable="true"]') || document.querySelector('[role="dialog"]')) return;
      e.preventDefault();
      if (k === 'y' || e.shiftKey) keys.current.redo();
      else keys.current.undo();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  const readOnlyNow = !draft || draft.status !== 'draft';
  const undo = () => {
    if (readOnlyNow || !history.past.length || !draft) return;
    const prev = history.past[history.past.length - 1];
    setHistory({ past: history.past.slice(0, -1), future: [draft, ...history.future] });
    setDraft(prev);
    lastChangeAt.current = 0;
  };
  const redo = () => {
    if (readOnlyNow || !history.future.length || !draft) return;
    const [next, ...rest] = history.future;
    setHistory({ past: [...history.past, draft], future: rest });
    setDraft(next);
    lastChangeAt.current = 0;
  };
  const save = () => {
    if (readOnlyNow || !dirty || !draft) return;
    try {
      templatesApi.save(draft);
    } catch (e) {
      toast.error((e as Error).message);
      return;
    }
    const fresh = useDb.getState().templates[draft.id];
    setBaseline(fresh);
    setDraft(structuredClone(fresh));
    writeStash(draft.id, null);
    toast.success('Qoralama saqlandi');
  };
  useEffect(() => {
    keys.current = { undo, redo, save };
  });

  if (!stored) return id ? <ErrorState title="Shablon topilmadi" /> : <PageSkeleton />;
  if (!draft || !model) return <PageSkeleton />;

  const readOnly = draft.status !== 'draft';
  const change = (next: ReportTemplate) => {
    const now = Date.now();
    const coalesce = now - lastChangeAt.current < COALESCE_MS && history.past.length > 0;
    lastChangeAt.current = now;
    setHistory((h) => ({ past: coalesce ? h.past : [...h.past, draft].slice(-HISTORY_LIMIT), future: [] }));
    setDraft(next);
  };
  const setRows = (rows: RowNode[]) => change({ ...draft, rows });
  const setCols = (columns: ColumnNode[]) => change({ ...draft, columns });

  const onAdd = (kind: 'row' | 'col', parentId: string | null) => {
    if (kind === 'row') {
      const code = nextRowCode(draft.rows, parentId);
      setRows(addChild(draft.rows, parentId ? byRowCode(parentId) : null, { code, label: 'Yangi qator' }));
      setSel({ kind: 'row', id: code });
    } else {
      const siblings = colChildren(draft.columns, parentId);
      const key = uniqueKey(siblings);
      setCols(addChild(draft.columns, parentId ? byColPath(parentId) : null, { key, label: 'Yangi ustun' }));
      setSel({ kind: 'col', id: parentId ? `${parentId}.${key}` : key });
    }
  };
  const onAddSibling = (kind: 'row' | 'col', idv: string) => {
    if (kind === 'row') {
      const parent = byRowCode(idv)(draft.rows)?.parent?.code ?? null;
      const code = nextRowCode(draft.rows, parent);
      setRows(addSibling(draft.rows, byRowCode(idv), { code, label: 'Yangi qator' }));
      setSel({ kind: 'row', id: code });
    } else {
      const parentPath = idv.includes('.') ? idv.slice(0, idv.lastIndexOf('.')) : null;
      const key = uniqueKey(colChildren(draft.columns, parentPath));
      setCols(addSibling(draft.columns, byColPath(idv), { key, label: 'Yangi ustun' }));
      setSel({ kind: 'col', id: parentPath ? `${parentPath}.${key}` : key });
    }
  };
  // o'chirish — avval tasdiqlash oynasi (bolalari va bog'langan qoidalar soni bilan)
  const onRemove = (kind: 'row' | 'col', idv: string) => setRemoveReq({ kind, id: idv });
  const confirmRemove = () => {
    if (!removeInfo) return;
    change(removeInfo.next);
    setSel(null);
    setRemoveReq(null);
    if (removeInfo.ruleIds.length) toast.warning(`${removeInfo.ruleIds.length} ta qoida buzildi — «Tekshiruv qoidalari» bo'limida tuzating yoki Ctrl+Z bilan qaytaring`);
  };
  const jumpTo = (target: PrecheckTarget) => {
    setPublishing(false);
    setTab(target.tab);
    if (target.tab === 'structure' && target.kind) {
      setTreeTab(target.kind === 'row' ? 'rows' : 'cols');
      if (target.id) setSel({ kind: target.kind, id: target.id });
    }
    if (target.tab === 'rules') setFocusRule({ id: target.ruleId, nonce: Date.now() });
  };
  const nv = newVersionState(draft, templates);
  const onIndent = (kind: 'row' | 'col', idv: string, dir: 1 | -1) => {
    if (kind === 'row') {
      const loc = byRowCode(idv)(draft.rows);
      setRows(dir === 1 ? indent(draft.rows, byRowCode(idv)) : loc?.parent ? outdent(draft.rows, byRowCode(idv), byRowCode(loc.parent.code)) : draft.rows);
    } else {
      const parentPath = idv.includes('.') ? idv.slice(0, idv.lastIndexOf('.')) : null;
      let columns: ColumnNode[] | null = null;
      let to = '';
      if (dir === 1) {
        const loc = byColPath(idv)(draft.columns);
        if (!loc || loc.index === 0) return;
        const prevKey = loc.list[loc.index - 1].key;
        columns = indent(draft.columns, byColPath(idv));
        to = `${parentPath ? parentPath + '.' : ''}${prevKey}.${loc.node.key}`;
      } else if (parentPath) {
        columns = outdent(draft.columns, byColPath(idv), byColPath(parentPath));
        const grand = parentPath.includes('.') ? parentPath.slice(0, parentPath.lastIndexOf('.')) : '';
        to = `${grand ? grand + '.' : ''}${idv.slice(idv.lastIndexOf('.') + 1)}`;
      }
      if (!columns) return;
      if (hasDuplicateKeys(columns)) {
        toast.error("Ko'chirib bo'lmaydi: yangi guruhda shu kalitli ustun bor");
        return;
      }
      // ustun yo'li o'zgardi — qoidalar, formulalar va yopiq kataklardagi havolalar ham ko'chadi
      change(remapReferences({ ...draft, columns }, new Map(), new Map([[idv, to]])));
      setSel({ kind: 'col', id: to });
    }
  };
  const onMove = (kind: 'row' | 'col', idv: string, to: number) => {
    if (kind === 'row') setRows(moveWithin(draft.rows, byRowCode(idv), to));
    else setCols(moveWithin(draft.columns, byColPath(idv), to));
  };
  const renameRow = (from: string, to: string) => {
    const rows = updateNode(draft.rows, byRowCode(from), (n) => (n.code = to));
    change(remapReferences({ ...draft, rows }, new Map([[from, to]]), new Map()));
    setSel({ kind: 'row', id: to });
  };
  const renameCol = (path: string, key: string) => {
    const columns = updateNode(draft.columns, byColPath(path), (c) => (c.key = key));
    const to = (path.includes('.') ? path.slice(0, path.lastIndexOf('.') + 1) : '') + key;
    change(remapReferences({ ...draft, columns }, new Map(), new Map([[path, to]])));
    setSel({ kind: 'col', id: to });
  };

  const onCellClick = (row: string, col: string, shift: boolean) => {
    const key = `${row}/${col}`;
    if (cellsMap && !readOnly) {
      const set = new Set(draft.disabledCells ?? []);
      if (set.has(key)) set.delete(key);
      else set.add(key);
      change({ ...draft, disabledCells: [...set] });
      return;
    }
    const prev = sel?.kind === 'cell' ? sel.cells : [];
    setSel({ kind: 'cell', cells: shift ? (prev.includes(key) ? prev.filter((c) => c !== key) : [...prev, key]) : [key] });
  };

  const highlight = new Set<string>(
    sel?.kind === 'cell'
      ? sel.cells
      : sel?.kind === 'row'
        ? model.leafColumns.map((c) => `${sel.id}/${c.path}`)
        : sel?.kind === 'col'
          ? model.rows.flatMap((r) => model.leafColumns.filter((c) => c.path === sel.id || c.path.startsWith(sel.id + '.')).map((c) => `${r.code}/${c.path}`))
          : [],
  );

  return (
    <Tabs value={tab} onValueChange={setTab} className="-m-4 flex h-[calc(100vh-var(--shell-offset))] min-w-0 flex-col gap-0 bg-[var(--color-subtle)] md:-m-6">
      {/* asboblar paneli: sarlavha, holat, versiya, amallar + bo'lim tablari */}
      <div className="shrink-0 border-b bg-card px-4 md:px-6">
        <div className="flex flex-wrap items-center gap-x-3.5 gap-y-3 pt-4 pb-3">
          <Button
            variant="outline"
            size="icon"
            className="size-9 rounded-[10px]"
            onClick={() => confirmLeave(() => router.push('/manager/templates'))}
            aria-label="Orqaga"
            title="Shablonlar katalogiga qaytish"
          >
            <ArrowLeft />
          </Button>
          <span className="flex size-10 shrink-0 items-center justify-center rounded-full border bg-[var(--color-primary-soft)] font-mono text-[12.5px] font-semibold text-[var(--color-primary-hex)]">{draft.code}</span>
          <div className="min-w-0 flex-1 basis-56">
            <h1 className="truncate text-[17px] leading-6 font-semibold tracking-[-0.01em]">{draft.title}</h1>
            <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[12.5px] text-muted-foreground">
              <span className={cn('inline-flex h-[22px] items-center gap-1.5 rounded-full px-2 text-[12px] font-medium', STATUS_CHIP[draft.status])}>
                <span className={cn('size-1.5 rounded-full', STATUS_DOT_CLS[draft.status])} />
                {STATUS_LABEL[draft.status]}
              </span>
              <span className="inline-flex h-[22px] items-center rounded-full border bg-card px-2 font-mono text-[12px] font-medium text-foreground tabular">v{draft.version}</span>
              {dirty && (
                <span className="inline-flex h-[22px] items-center gap-1.5 rounded-full bg-[var(--tone-amber-bg)] px-2 text-[12px] font-medium text-[var(--tone-amber-fg)]">
                  <span className="size-1.5 rounded-full bg-[#f4b342]" /> Saqlanmagan
                </span>
              )}
              {!readOnly && errorCount > 0 && (
                <button
                  type="button"
                  onClick={() => setPublishing(true)}
                  className="inline-flex h-[22px] items-center gap-1 rounded-full bg-[var(--tone-rose-bg)] px-2 text-[12px] font-medium text-[var(--tone-rose-fg)] hover:underline"
                  title="E'lon qilishdan oldin tuzatilishi kerak bo'lgan muammolar"
                >
                  <AlertCircle className="size-3" /> {errorCount} ta muammo
                </button>
              )}
              {readOnly && (
                <span className="inline-flex h-[22px] items-center gap-1 rounded-full bg-secondary px-2 text-[12px] font-medium">
                  <Lock className="size-3" /> Faqat o&apos;qish
                </span>
              )}
              <span className="hidden pl-1 sm:inline">o&apos;zgartirilgan {fmtDateTime(draft.updatedAt)}</span>
            </div>
          </div>
          <div className="flex w-full flex-wrap items-center gap-2.5 sm:w-auto">
            {readOnly ? (
              nv.kind === 'open-draft' ? (
                <Button className="flex-1 sm:flex-none" onClick={() => router.push(`/manager/templates/${nv.draftId}`)}>
                  <FilePen /> Qoralamani ochish
                </Button>
              ) : (
                <Button
                  className="flex-1 sm:flex-none"
                  disabled={nv.kind === 'disabled'}
                  title={nv.kind === 'disabled' ? nv.reason : undefined}
                  onClick={() => {
                    templatesApi
                      .newVersionAsync(draft.id)
                      .then((nid) => {
                        toast.success('Yangi versiya (qoralama) yaratildi');
                        router.push(`/manager/templates/${nid}`);
                      })
                      .catch((e: Error) => toast.error(e.message));
                  }}
                >
                  <CopyPlus /> Yangi versiya
                </Button>
              )
            ) : (
              <>
                <div className="flex items-center gap-1">
                  <Button variant="ghost" size="icon" className="size-9 rounded-[10px]" onClick={undo} disabled={!history.past.length} aria-label="Ortga" title="Ortga (Ctrl/⌘+Z)">
                    <Undo2 />
                  </Button>
                  <Button variant="ghost" size="icon" className="size-9 rounded-[10px]" onClick={redo} disabled={!history.future.length} aria-label="Oldinga" title="Oldinga (Shift+Ctrl/⌘+Z)">
                    <Redo2 />
                  </Button>
                </div>
                <Button variant="outline" className="flex-1 sm:flex-none" onClick={save} disabled={!dirty} title="Saqlash (Ctrl/⌘+S)">
                  <Save /> Saqlash
                </Button>
                <Button className="flex-1 sm:flex-none" onClick={() => setPublishing(true)} disabled={!draft.rows.length || !draft.columns.length}>
                  <Megaphone /> E&apos;lon qilish
                </Button>
              </>
            )}
          </div>
        </div>
        {stash && !dirty && (
          <div className="mb-3 flex flex-wrap items-center gap-x-3 gap-y-2 rounded-[10px] bg-[var(--tone-amber-bg)] px-3 py-2 text-[13px] text-[var(--tone-amber-fg)]">
            <History className="size-4 shrink-0" />
            <span className="min-w-0 flex-1">Oldingi tahrirdan saqlanmagan o&apos;zgarishlar topildi ({fmtDateTime(stash.at)}).</span>
            <Button
              size="sm"
              onClick={() => {
                change({ ...stash.draft, updatedAt: draft.updatedAt });
                writeStash(draft.id, null);
              }}
            >
              Tiklash
            </Button>
            <Button size="sm" variant="outline" onClick={() => writeStash(draft.id, null)}>
              Tashlab yuborish
            </Button>
          </div>
        )}
        <div className="-mx-4 overflow-x-auto px-4 [scrollbar-width:none] md:-mx-6 md:px-6">
          <LineTabsList className="w-max min-w-full border-b-0">
            <LineTabsTrigger value="structure" className={TAB_CLS}>
              Tuzilma
            </LineTabsTrigger>
            <LineTabsTrigger value="rules" className={TAB_CLS}>
              Tekshiruv qoidalari <Count n={draft.rules.length} />
            </LineTabsTrigger>
            <LineTabsTrigger value="scoring" className={TAB_CLS}>
              Umumiy va ball
            </LineTabsTrigger>
            <LineTabsTrigger value="test" className={TAB_CLS}>
              Sinov
            </LineTabsTrigger>
            <LineTabsTrigger value="preview" className={TAB_CLS}>
              Ko&apos;rinish
            </LineTabsTrigger>
          </LineTabsList>
        </div>
      </div>

      <TabsContent value="structure" className="min-h-0 flex-1 overflow-y-auto p-3 md:p-4 xl:overflow-hidden">
        <div className="grid gap-3 md:gap-4 lg:grid-cols-[288px_minmax(0,1fr)] xl:h-full xl:min-h-0 xl:grid-cols-[288px_minmax(0,1fr)_340px] xl:grid-rows-[minmax(0,1fr)]">
          <section className="flex h-[460px] min-h-0 flex-col overflow-hidden rounded-2xl border bg-card shadow-[var(--shadow-card)] lg:h-[72vh] xl:h-auto">
            <StructureTree
              rows={draft.rows}
              columns={draft.columns}
              tab={treeTab}
              onTab={setTreeTab}
              selection={sel}
              onSelect={setSel}
              readOnly={readOnly}
              onAdd={onAdd}
              onAddSibling={onAddSibling}
              onRemove={onRemove}
              onIndent={onIndent}
              onMove={onMove}
              onRenumber={() => {
                const r = renumber(draft.rows);
                change(remapReferences({ ...draft, rows: r.rows }, new Map(Object.entries(r.map)), new Map()));
                if (sel?.kind === 'row') setSel({ kind: 'row', id: r.map[sel.id] ?? sel.id });
                toast.success("Qator kodlari qayta raqamlandi — qoidalar va formulalar yangilandi");
              }}
            />
          </section>
          <section className="flex h-[70vh] min-h-0 min-w-0 flex-col overflow-hidden rounded-2xl border bg-card shadow-[var(--shadow-card)] lg:h-[72vh] xl:h-auto">
            <div className="flex min-h-[56px] flex-wrap items-center gap-x-3 gap-y-2 border-b px-4 py-2.5">
              <div className="min-w-0 flex-1">
                <h2 className="text-[15px] leading-5 font-semibold">Jonli ko&apos;rinish</h2>
                <p className="hidden truncate text-[12.5px] text-muted-foreground sm:block">Katakni bosing — tanlanadi; Shift — bir nechta</p>
              </div>
              <label
                className={cn(
                  'flex h-8 cursor-pointer items-center gap-2 rounded-[8px] border bg-card px-2.5 text-[13px] font-medium shadow-[var(--shadow-xs)] transition',
                  cellsMap && 'border-[var(--color-primary-ghost)] bg-[var(--color-primary-soft)] text-[var(--color-primary-hex)]',
                  readOnly && 'cursor-not-allowed opacity-60',
                )}
              >
                <Grid3x3 className="size-3.5" /> Kataklar xaritasi
                <Switch size="sm" checked={cellsMap} onCheckedChange={setCellsMap} disabled={readOnly} />
              </label>
            </div>
            <div className="flex min-h-0 flex-1 flex-col p-3">
              {cellsMap && (
                <div className="mb-2.5 rounded-[10px] bg-[var(--tone-amber-bg)] px-3 py-2 text-[12.5px] text-[var(--tone-amber-fg)]">
                  Kataklar xaritasi: bosilgan katak dizayn bo&apos;yicha yopiq (shtrix) bo&apos;ladi yoki qayta ochiladi.
                </div>
              )}
              {draft.rows.length && draft.columns.length ? (
                <ReportGrid template={draft} model={model} values={{}} resolved={resolved} findings={[]} readOnly highlight={highlight} onCellClick={onCellClick} maxHeight="100%" className="min-h-0 flex-1" />
              ) : (
                <div className="flex flex-1 flex-col items-center justify-center gap-3 rounded-xl border border-dashed px-6 text-center">
                  <span className="flex size-11 items-center justify-center rounded-full bg-[var(--color-primary-soft)] text-[var(--color-primary-hex)]">
                    <Grid3x3 className="size-5" />
                  </span>
                  <div className="text-[14px] font-medium">Jadval hali bo&apos;sh</div>
                  <p className="max-w-xs text-[13px] text-muted-foreground">Chapdagi «Tuzilma» panelidan qator va ustun qo&apos;shing — jadval shu yerda paydo bo&apos;ladi.</p>
                </div>
              )}
            </div>
          </section>
          <section className="flex min-h-0 flex-col overflow-hidden rounded-2xl border bg-card shadow-[var(--shadow-card)] lg:col-span-2 xl:col-span-1">
            <div className="flex min-h-[56px] items-center gap-2 border-b px-4 py-2.5">
              <div className="min-w-0 flex-1">
                <h2 className="text-[15px] leading-5 font-semibold">Xususiyatlar</h2>
                <p className="truncate text-[12.5px] text-muted-foreground">
                  {sel?.kind === 'row' ? `Qator ${sel.id}` : sel?.kind === 'col' ? `Ustun ${sel.id}` : sel?.kind === 'cell' ? `${sel.cells.length} ta katak` : 'Element tanlanmagan'}
                </p>
              </div>
            </div>
            <div className="min-h-0 flex-1 overflow-y-auto">
              <PropertiesPanel
                template={draft}
                model={model}
                selection={sel}
                readOnly={readOnly}
                testValues={testValues}
                onRow={(code, fn) => setRows(updateNode(draft.rows, byRowCode(code), fn))}
                onRenameRow={renameRow}
                onRenameCol={renameCol}
                onCol={(path, fn) => setCols(updateNode(draft.columns, byColPath(path), fn))}
                onToggleDisabled={(cells, disabled) => {
                  const set = new Set(draft.disabledCells ?? []);
                  cells.forEach((c) => (disabled ? set.add(c) : set.delete(c)));
                  change({ ...draft, disabledCells: [...set] });
                }}
              />
            </div>
          </section>
        </div>
      </TabsContent>
      <TabsContent value="rules" className="min-h-0 flex-1 overflow-y-auto p-3 md:p-4">
        <RulesTab template={draft} onChange={change} readOnly={readOnly} issues={ruleIssues} focus={focusRule} />
      </TabsContent>
      <TabsContent value="scoring" className="min-h-0 flex-1 overflow-y-auto p-3 md:p-4">
        <ScoringTab template={draft} onChange={change} readOnly={readOnly} />
      </TabsContent>
      <TabsContent value="test" className="min-h-0 flex-1 overflow-y-auto p-3 md:p-4 lg:overflow-hidden">
        {draft.rows.length > 0 ? <TestTab template={draft} /> : <EmptyTab />}
      </TabsContent>
      <TabsContent value="preview" className="min-h-0 flex-1 overflow-y-auto p-3 md:p-4 lg:overflow-hidden">
        {draft.rows.length > 0 ? <TestTab template={draft} blank /> : <EmptyTab />}
      </TabsContent>

      {publishing && (
        <PublishDialog
          template={draft}
          issues={issues}
          onClose={() => setPublishing(false)}
          onJump={jumpTo}
          onConfirm={async () => {
            templatesApi.save(draft);
            await templatesApi.publish(draft.id);
            const fresh = useDb.getState().templates[draft.id];
            setBaseline(fresh);
            setDraft(structuredClone(fresh));
            setHistory({ past: [], future: [] });
            writeStash(draft.id, null);
            setPublishing(false);
            toast.success(`${draft.code} v${draft.version} e'lon qilindi — endi hisobot yuborishlarda tanlash mumkin`);
          }}
        />
      )}

      <ConfirmDialog
        open={Boolean(removeInfo)}
        onOpenChange={(o) => !o && setRemoveReq(null)}
        title={removeInfo ? `«${removeInfo.id}. ${removeInfo.label || 'nomsiz'}» ${removeInfo.kind === 'row' ? 'qatori' : 'ustuni'} o'chirilsinmi?` : ''}
        description={removeInfo?.kids ? `Ichidagi ${removeInfo.kids} ta ${removeInfo.kind === 'row' ? 'qator' : 'ustun'} ham o'chadi.` : "Saqlashdan oldin Ctrl/⌘+Z bilan qaytarish mumkin."}
        confirmLabel="O'chirish"
        destructive
        onConfirm={confirmRemove}
      >
        {removeInfo && (removeInfo.ruleIds.length > 0 || removeInfo.other.length > 0) && (
          <div className="space-y-1.5 rounded-xl bg-[var(--tone-rose-bg)] px-3.5 py-3 text-[13px] text-[var(--tone-rose-fg)]">
            {removeInfo.ruleIds.length > 0 && (
              <p className="font-medium">
                {removeInfo.ruleIds.length} ta qoida bu {removeInfo.kind === 'row' ? 'qatorga' : 'ustunga'} bog&apos;langan: <span className="font-mono">{removeInfo.ruleIds.slice(0, 6).join(', ')}{removeInfo.ruleIds.length > 6 ? '…' : ''}</span>
              </p>
            )}
            {removeInfo.other.slice(0, 4).map((i) => (
              <p key={i.key}>{i.message}</p>
            ))}
            <p className="text-[12.5px] opacity-90">O&apos;chirilgach ular «Buzuq» bo&apos;ladi — tuzatilmaguncha shaklni e&apos;lon qilib bo&apos;lmaydi.</p>
          </div>
        )}
      </ConfirmDialog>
      {leaveDialog}
    </Tabs>
  );
}

function EmptyTab() {
  return <EmptyState icon={<Grid3x3 />} title="Shaklda qatorlar yo'q" description="Avval «Tuzilma» bo'limida qator va ustunlar qo'shing — keyin shaklni sinab ko'rish mumkin." />;
}

/** O'chirilgan qator/ustunga tegishli yopiq kataklarni tozalaydi */
function cleanDisabled(t: ReportTemplate): ReportTemplate {
  if (!t.disabledCells?.length) return t;
  const m = buildModel(t);
  return { ...t, disabledCells: t.disabledCells.filter((c) => m.rowByCode.has(c.slice(0, c.indexOf('/'))) && m.columnByPath.has(c.slice(c.indexOf('/') + 1))) };
}
