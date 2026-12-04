'use client';

// ReportGrid — AKM hisobot jadvali muharriri.
// Guruhlangan ko'p qatorli sarlavhalar, sticky kod/nom ustunlari, qator daraxti, klaviatura
// (Enter/Tab/strelkalar, Excel'dan paste, Ctrl+Z), katak holatlari, hover tooltip, o'ng tugma menyusi.

import { memo, useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent as ReactKeyboardEvent } from 'react';
import { ChevronDown, ChevronRight, FileText, History, Lock, MessageSquarePlus, Minus, Paperclip, Plus, Sigma, Trash2, Undo2 } from 'lucide-react';
import type { Attachment, CellComment, CellValue, Finding, ReportTemplate, RowNode, ValueGrid } from '@/types';
import { cn } from '@/lib/utils';
import type { ScoreImpacts } from '@/lib/scoring';
import {
  cellKind,
  cellValueType,
  formatValue,
  isEmpty,
  isNumericType,
  isPair,
  num,
  parseInput,
  pctChange,
  valueToInput,
  type CellKind,
  type FlatRow,
  type LeafColumn,
  type TemplateModel,
} from '@/lib/validation';
import { toast } from 'sonner';
import { ContextMenu, ContextMenuContent, ContextMenuItem, ContextMenuSeparator, ContextMenuTrigger } from '@/components/ui/context-menu';
import { SeverityIcon } from '@/components/common/badges';
import { fmtNum } from '@/lib/format';

export interface CellPatch {
  row: string;
  col: string;
  value: CellValue;
}

export type ContextAction = 'na' | 'comment' | 'copy_prev' | 'history' | 'clear';

export interface ReportGridProps {
  template: ReportTemplate;
  model: TemplateModel;
  /** kiritilgan qiymatlar */
  values: ValueGrid;
  /** samarali (hisoblangan) qiymatlar */
  resolved: ValueGrid;
  findings: Finding[];
  comments?: CellComment[];
  justifiedKeys?: Set<string>;
  /** ballga haqiqiy ta'sir (qoida bo'yicha cheklovlar bilan) — katak tooltip'idagi ayirmalar uchun */
  impacts?: ScoreImpacts | null;
  attachments?: Attachment[];
  prev?: { label: string; values: ValueGrid } | null;
  showPrev?: boolean;
  readOnly?: boolean;
  /** katakka izoh qo'shish mumkinmi (rahbar — yo'q) */
  canComment?: boolean;
  highlight?: Set<string>;
  focus?: { row: string; col: string; nonce: number } | null;
  onChange?: (patches: CellPatch[]) => void;
  onUndo?: () => void;
  onContextAction?: (action: ContextAction, row: string, col: string) => void;
  onAddRow?: (parentCode: string) => void;
  onRemoveRow?: (code: string) => void;
  onRenameRow?: (code: string, label: string) => void;
  onOpenLongText?: (row: string, col: string) => void;
  onAttach?: (row: string) => void;
  onSelect?: (row: string, col: string) => void;
  /** konstruktor: katakni bosish (Shift — bir nechta) */
  onCellClick?: (row: string, col: string, shift: boolean) => void;
  className?: string;
  maxHeight?: string;
}

// Muzlatilgan ustunlar kengligi ekran o'lchamiga moslashadi (CSS o'zgaruvchilari — konteynerda)
const CODE_W = 'var(--grid-code-w)';
const NAME_W = 'var(--grid-name-w)';
const HEADER_H = 36;

/** Aniq tenglik (tahrir "o'zgarmagan"mi) */
function sameCell(a: CellValue | undefined, b: CellValue | undefined): boolean {
  if (isEmpty(a) && isEmpty(b)) return true;
  if (isPair(a) && isPair(b)) return a.a === b.a && a.b === b.b;
  return a === b;
}

export function ReportGrid(props: ReportGridProps) {
  const { model, template, values, resolved, findings, readOnly, onChange } = props;
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());
  // tanlov qator kodi bo'yicha saqlanadi — yig'ish/ochish yoki dinamik qator qo'shilganda boshqa qatorga "sakramaydi"
  const [selPos, setSelPos] = useState<{ row: string; c: number } | null>(null);
  const [editing, setEditing] = useState<{ r: number; c: number; initial: string } | null>(null);
  const [hover, setHover] = useState<{ row: string; col: string; rect: DOMRect } | null>(null);
  const [ctxCell, setCtxCell] = useState<{ row: string; col: string } | null>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  // muharrir hali fokus olmagan paytdagi tugmalar (tez yozish) shu yerda yig'iladi
  const editRef = useRef<{ r: number; c: number; initial: string } | null>(null);
  const hoverTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const isPlanFact = template.kind === 'plan_fact';
  const columns = useMemo(() => model.leafColumns.filter((c) => !(isPlanFact && c.key === 'name')), [model, isPlanFact]);
  const headerRows = useMemo(() => (isPlanFact ? model.headerRows.map((hr) => hr.filter((h) => h.path !== 'name')) : model.headerRows), [model, isPlanFact]);

  const visibleRows = useMemo(() => {
    const out: FlatRow[] = [];
    const hidden = new Set<string>();
    for (const r of model.rows) {
      if (r.parentCode && (hidden.has(r.parentCode) || collapsed.has(r.parentCode))) {
        hidden.add(r.code);
        continue;
      }
      out.push(r);
    }
    return out;
  }, [model, collapsed]);

  const sel = useMemo(() => {
    if (!selPos) return null;
    const r = visibleRows.findIndex((x) => x.code === selPos.row);
    return r < 0 ? null : { r, c: Math.max(0, Math.min(columns.length - 1, selPos.c)) };
  }, [selPos, visibleRows, columns.length]);
  const setSel = useCallback((next: { r: number; c: number } | null) => setSelPos(next && visibleRows[next.r] ? { row: visibleRows[next.r].code, c: next.c } : null), [visibleRows]);

  // asosiy katak (xato rangi) va ishtirokchi kataklar (faqat tooltip)
  const { findingsByCell, relatedByCell } = useMemo(() => {
    const primary = new Map<string, Finding[]>();
    const related = new Map<string, Finding[]>();
    const own = (ref: string) => ref.startsWith(`${template.code}:`);
    for (const f of findings) {
      const ownCells = f.cells.filter(own).map((ref) => ref.slice(ref.indexOf(':') + 1));
      const main = f.where.includes('/') && ownCells.includes(f.where) ? f.where : ownCells[0];
      if (!main) continue;
      (primary.get(main) ?? primary.set(main, []).get(main)!).push(f);
      for (const k of ownCells) if (k !== main) (related.get(k) ?? related.set(k, []).get(k)!).push(f);
    }
    return { findingsByCell: primary, relatedByCell: related };
  }, [findings, template.code]);

  const commentsByCell = useMemo(() => {
    const m = new Map<string, CellComment[]>();
    for (const c of props.comments ?? []) (m.get(c.cell) ?? m.set(c.cell, []).get(c.cell)!).push(c);
    return m;
  }, [props.comments]);

  const attachmentsByRow = useMemo(() => {
    const m = new Map<string, number>();
    for (const a of props.attachments ?? []) if (a.rowCode) m.set(a.rowCode, (m.get(a.rowCode) ?? 0) + 1);
    return m;
  }, [props.attachments]);

  const kinds = useMemo(() => {
    const m = new Map<string, CellKind>();
    for (const r of model.rows) for (const c of columns) m.set(`${r.code}/${c.path}`, cellKind(model, r.code, c.path));
    return m;
  }, [model, columns]);

  const editable = useCallback(
    (row: string, col: string) => !readOnly && kinds.get(`${row}/${col}`) === 'input',
    [readOnly, kinds],
  );

  // tashqaridan fokus (topilmaga o'tish, piramida) — har bir buyruq (nonce) faqat bir marta bajariladi
  const handledNonce = useRef<number | null>(null);
  useEffect(() => {
    if (!props.focus || handledNonce.current === props.focus.nonce) return;
    const rowIdx = model.rows.findIndex((r) => r.code === props.focus!.row);
    if (rowIdx < 0) return;
    handledNonce.current = props.focus.nonce;
    const focusCol = columns.findIndex((c) => c.path === props.focus!.col);
    // yig'ilgan ota qatorlarni ochish (tashqi fokus buyrug'iga javob)
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setCollapsed((prev) => {
      const next = new Set(prev);
      let p = model.rows[rowIdx].parentCode;
      while (p) {
        next.delete(p);
        p = model.rowByCode.get(p)?.parentCode ?? null;
      }
      return next;
    });
    requestAnimationFrame(() => {
      const el = containerRef.current?.querySelector<HTMLElement>(`[data-cell="${CSS.escape(`${props.focus!.row}/${props.focus!.col}`)}"]`);
      // inline: 'nearest' + konteynerdagi scroll-padding — katak yopishqoq ustunlar ostida qolmaydi, jadval keraksiz suzmaydi
      el?.scrollIntoView({ block: 'center', inline: 'nearest', behavior: 'smooth' });
      containerRef.current?.focus({ preventScroll: true });
    });
    if (focusCol >= 0) setSelPos({ row: props.focus.row, c: focusCol });
  }, [props.focus, model, columns]);

  const commit = useCallback(
    (r: number, c: number, raw: string) => {
      const row = visibleRows[r];
      const col = columns[c];
      if (!row || !col || !editable(row.code, col.path)) return;
      const t = cellValueType(model, row.code, col.path);
      const res = parseInput(raw, t);
      // o'zgarmagan qiymat tahrir hisoblanmaydi (undo yozuvi, avtosaqlash, holat o'zgarishi bo'lmaydi)
      if (sameCell(values[row.code]?.[col.path], res.value)) return;
      // xato bo'lsa ham matn saqlanadi — dvigatel bloklovchi xato va maslahat ko'rsatadi
      onChange?.([{ row: row.code, col: col.path, value: res.value }]);
    },
    [visibleRows, columns, model, editable, onChange, values],
  );

  const move = useCallback(
    (dr: number, dc: number) => {
      if (!sel) {
        setSel({ r: 0, c: 0 });
        return;
      }
      const r = Math.max(0, Math.min(visibleRows.length - 1, sel.r + dr));
      const c = Math.max(0, Math.min(columns.length - 1, sel.c + dc));
      setSel({ r, c });
      requestAnimationFrame(() => {
        containerRef.current?.querySelector<HTMLElement>(`[data-r="${r}"][data-c="${c}"]`)?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
      });
    },
    [sel, setSel, visibleRows.length, columns.length],
  );

  const onKeyDown = (e: ReactKeyboardEvent<HTMLDivElement>) => {
    // jadval ichidagi boshqa maydonlar (qator nomini tahrirlash, tugmalar) o'z tugmalarini o'zi boshqaradi
    const target = e.target as HTMLElement;
    if (target !== e.currentTarget && !editRef.current && !editing && target.closest('input, textarea, select, button')) return;
    if (editRef.current) {
      const ed = editRef.current;
      if (e.key.length === 1 && !e.ctrlKey && !e.metaKey) {
        e.preventDefault();
        ed.initial += e.key;
        setEditing({ ...ed });
      } else if (e.key === 'Enter' || e.key === 'Tab') {
        e.preventDefault();
        commit(ed.r, ed.c, ed.initial);
        editRef.current = null;
        setEditing(null);
        move(e.key === 'Enter' ? 1 : 0, e.key === 'Tab' ? (e.shiftKey ? -1 : 1) : 0);
      } else if (e.key === 'Escape') {
        editRef.current = null;
        setEditing(null);
      }
      return;
    }
    if (editing) return;
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z') {
      e.preventDefault();
      if (!readOnly) props.onUndo?.();
      return;
    }
    if (!sel) {
      // Tab tanlovsiz — jadvaldan chiqish (klaviatura tuzog'i bo'lmasligi uchun)
      if (['ArrowDown', 'ArrowUp', 'ArrowLeft', 'ArrowRight', 'Enter'].includes(e.key)) {
        e.preventDefault();
        setSel({ r: 0, c: 0 });
      }
      return;
    }
    const row = visibleRows[sel.r];
    const col = columns[sel.c];
    switch (e.key) {
      case 'ArrowDown':
        e.preventDefault();
        move(1, 0);
        return;
      case 'ArrowUp':
        e.preventDefault();
        move(-1, 0);
        return;
      case 'ArrowLeft':
        e.preventDefault();
        move(0, -1);
        return;
      case 'ArrowRight':
        e.preventDefault();
        move(0, 1);
        return;
      case 'Tab':
        // chekka ustunda Tab fokusni jadvaldan tashqariga chiqaradi
        if ((e.shiftKey && sel.c === 0) || (!e.shiftKey && sel.c === columns.length - 1)) {
          setSel(null);
          return;
        }
        e.preventDefault();
        move(0, e.shiftKey ? -1 : 1);
        return;
      case 'Enter':
      case 'F2':
        e.preventDefault();
        if (row && col) startEdit(sel.r, sel.c, null);
        return;
      case 'Delete':
      case 'Backspace':
        if (row && col && editable(row.code, col.path)) {
          e.preventDefault();
          onChange?.([{ row: row.code, col: col.path, value: null }]);
        }
        return;
      case 'Escape':
        setSel(null);
        return;
    }
    if (e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey && row && col && editable(row.code, col.path)) {
      e.preventDefault();
      startEdit(sel.r, sel.c, e.key);
    }
  };

  const startEdit = (r: number, c: number, firstChar: string | null) => {
    const row = visibleRows[r];
    const col = columns[c];
    if (!row || !col || !editable(row.code, col.path)) return;
    const t = cellValueType(model, row.code, col.path);
    if (t === 'longtext') {
      props.onOpenLongText?.(row.code, col.path);
      return;
    }
    if (t === 'file') {
      props.onAttach?.(row.code);
      return;
    }
    const ed = { r, c, initial: firstChar ?? valueToInput(values[row.code]?.[col.path]) };
    editRef.current = ed;
    setEditing({ ...ed });
  };

  const onPaste = (e: React.ClipboardEvent<HTMLDivElement>) => {
    if (readOnly || !sel || editing) return;
    const target = e.target as HTMLElement;
    if (target !== e.currentTarget && target.closest('input, textarea')) return;
    const text = e.clipboardData.getData('text/plain');
    if (!text) return;
    e.preventDefault();
    const lines = text.replace(/\r/g, '').replace(/\n$/, '').split('\n');
    const patches: CellPatch[] = [];
    let skipped = 0;
    // Excel'dagi ustun shaklning to'liq qatorlar ketma-ketligiga mos keladi — yig'ilgan (yashirin) qatorlar ham hisobga olinadi
    const start = model.rows.findIndex((x) => x.code === visibleRows[sel.r]?.code);
    lines.forEach((line, i) => {
      line.split('\t').forEach((cellText, j) => {
        const row = model.rows[start + i];
        const col = columns[sel.c + j];
        if (!row || !col) return;
        if (!editable(row.code, col.path)) {
          if (cellText.trim()) skipped++;
          return;
        }
        patches.push({ row: row.code, col: col.path, value: parseInput(cellText, cellValueType(model, row.code, col.path)).value });
      });
    });
    if (patches.length) onChange?.(patches);
    if (skipped) toast.info(`${skipped} ta katak o'tkazib yuborildi (hisoblanadigan yoki yopiq)`);
  };

  const onCellEnter = (row: string, col: string, el: HTMLElement) => {
    if (hoverTimer.current) clearTimeout(hoverTimer.current);
    hoverTimer.current = setTimeout(() => setHover({ row, col, rect: el.getBoundingClientRect() }), 350);
  };
  const onCellLeave = () => {
    if (hoverTimer.current) clearTimeout(hoverTimer.current);
    setHover(null);
  };

  const toggle = (code: string) =>
    setCollapsed((prev) => {
      const next = new Set(prev);
      if (next.has(code)) next.delete(code);
      else next.add(code);
      return next;
    });

  const collapseAll = (collapse: boolean) => setCollapsed(collapse ? new Set(model.rows.filter((r) => r.childCodes.length && r.depth === 0).map((r) => r.code)) : new Set());

  const headerDepth = headerRows.length;

  return (
    <div className={cn('relative flex min-h-0 flex-col', props.className)}>
      <div className="mb-2 flex min-w-0 items-center gap-1.5 text-[12px] text-muted-foreground">
        <button className="inline-flex h-7 shrink-0 items-center gap-1 rounded-[8px] border border-input bg-card px-2 font-medium shadow-[var(--shadow-xs)] transition-colors hover:bg-secondary hover:text-foreground" onClick={() => collapseAll(false)}>
          <ChevronDown className="size-3.5" /> Hammasini ochish
        </button>
        <button className="inline-flex h-7 shrink-0 items-center gap-1 rounded-[8px] border border-input bg-card px-2 font-medium shadow-[var(--shadow-xs)] transition-colors hover:bg-secondary hover:text-foreground" onClick={() => collapseAll(true)}>
          <ChevronRight className="size-3.5" /> Yig&apos;ish
        </button>
        {!readOnly && (
          <>
            <span className="ml-1.5 hidden min-w-0 truncate text-[var(--color-text-faint)] 2xl:inline">Enter — tahrirlash, Tab/strelkalar — o&apos;tish, Ctrl+V — Excel&apos;dan qo&apos;yish, Ctrl+Z — bekor qilish, «—» — tatbiq etilmaydi</span>
            {props.onUndo && (
              <button className="ml-auto inline-flex h-7 shrink-0 items-center gap-1 rounded-[8px] px-2 font-medium transition-colors hover:bg-secondary hover:text-foreground" onClick={props.onUndo}>
                <Undo2 className="size-3.5" /> Bekor qilish
              </button>
            )}
          </>
        )}
      </div>
      <ContextMenu
        onOpenChange={(o) => {
          if (!o) setCtxCell(null);
        }}
      >
        <ContextMenuTrigger asChild>
          <div
            ref={containerRef}
            tabIndex={0}
            onKeyDown={onKeyDown}
            onPaste={onPaste}
            onContextMenu={(e) => {
              const el = (e.target as HTMLElement).closest<HTMLElement>('[data-cell]');
              if (!el) {
                e.preventDefault();
                return;
              }
              const [row, ...rest] = el.dataset.cell!.split('/');
              setCtxCell({ row, col: rest.join('/') });
              setSel({ r: Number(el.dataset.r), c: Number(el.dataset.c) });
            }}
            className="relative min-h-0 flex-1 scroll-pl-[calc(var(--grid-code-w)+var(--grid-name-w))] overflow-auto rounded-xl border bg-card outline-none [--grid-code-w:44px] [--grid-name-w:150px] focus-visible:ring-2 focus-visible:ring-ring/40 sm:[--grid-code-w:64px] sm:[--grid-name-w:220px] lg:[--grid-name-w:280px]"
            style={{ maxHeight: props.maxHeight ?? 'calc(100vh - 260px)' }}
            // aylantiriladigan, klaviatura bilan boshqariladigan hudud (ichidagi <table> — oddiy jadval semantikasi)
            role="region"
            aria-label={`${template.title} — jadval (o'qlar bilan katak tanlash)`}
          >
            <table className="border-separate border-spacing-0 text-[13px]" style={{ minWidth: `calc(${CODE_W} + ${NAME_W} + ${columns.length * 96}px)` }}>
              <thead>
                {headerRows.map((hr, level) => (
                  <tr key={level}>
                    {level === 0 && (
                      <>
                        <th
                          rowSpan={headerDepth}
                          className="sticky top-0 left-0 z-30 border-r border-b bg-secondary px-2 text-left text-[12px] font-medium text-muted-foreground"
                          style={{ width: CODE_W, minWidth: CODE_W }}
                        >
                          T/r
                        </th>
                        <th
                          rowSpan={headerDepth}
                          className="sticky top-0 z-30 border-r border-b bg-secondary px-2 text-left text-[12px] font-medium text-muted-foreground"
                          style={{ left: CODE_W, width: NAME_W, minWidth: NAME_W }}
                        >
                          Ko&apos;rsatkich {template.unit && <span className="font-normal">({template.unit})</span>}
                        </th>
                      </>
                    )}
                    {hr.map((h) => {
                      const leaf = h.isLeaf ? model.columnByPath.get(h.path) : undefined;
                      return (
                        <th
                          key={h.path}
                          colSpan={h.colSpan}
                          rowSpan={h.rowSpan}
                          className={cn(
                            'sticky z-20 border-r border-b bg-secondary px-1.5 py-1 text-center align-middle text-[11.5px] leading-tight font-medium text-muted-foreground',
                            h.isLeaf && 'min-w-[88px] font-medium',
                          )}
                          style={{ top: level * HEADER_H, height: HEADER_H }}
                          title={h.node.note ?? h.label}
                        >
                          <span className="line-clamp-2 inline-flex items-center gap-1">
                            {leaf?.computed && <span className="font-serif italic text-muted-foreground">ƒ</span>}
                            {leaf?.historical && <Lock className="size-3 text-muted-foreground" />}
                            {h.label}
                          </span>
                          {leaf?.unit && leaf.unit !== template.unit && <span className="block text-[10px] font-normal text-muted-foreground">{leaf.unit}</span>}
                        </th>
                      );
                    })}
                  </tr>
                ))}
              </thead>
              <tbody>
                {visibleRows.map((row, r) => (
                  <GridRow
                    key={row.code}
                    row={row}
                    r={r}
                    model={model}
                    columns={columns}
                    values={values}
                    resolved={resolved}
                    kinds={kinds}
                    findingsByCell={findingsByCell}
                    commentsByCell={commentsByCell}
                    justifiedKeys={props.justifiedKeys}
                    attachmentsByRow={attachmentsByRow}
                    sel={sel}
                    editing={editing}
                    collapsed={collapsed.has(row.code)}
                    highlight={props.highlight}
                    prev={props.showPrev ? props.prev?.values : undefined}
                    readOnly={readOnly}
                    isPlanFact={isPlanFact}
                    onToggle={toggle}
                    onSelect={(rr, cc, shift) => {
                      if (props.onCellClick) {
                        props.onCellClick(visibleRows[rr].code, columns[cc].path, Boolean(shift));
                        return;
                      }
                      setSel({ r: rr, c: cc });
                      props.onSelect?.(visibleRows[rr].code, columns[cc].path);
                      containerRef.current?.focus({ preventScroll: true });
                    }}
                    onStartEdit={startEdit}
                    onEditorFocus={() => {
                      editRef.current = null;
                    }}
                    onCommitEdit={(rr, cc, raw, dir) => {
                      editRef.current = null;
                      commit(rr, cc, raw);
                      setEditing(null);
                      containerRef.current?.focus({ preventScroll: true });
                      if (dir === 'down') move(1, 0);
                      else if (dir === 'right') move(0, 1);
                      else if (dir === 'left') move(0, -1);
                    }}
                    onCancelEdit={() => {
                      editRef.current = null;
                      setEditing(null);
                      containerRef.current?.focus({ preventScroll: true });
                    }}
                    onCellEnter={onCellEnter}
                    onCellLeave={onCellLeave}
                    onAddRow={props.onAddRow}
                    onRemoveRow={props.onRemoveRow}
                    onRenameRow={props.onRenameRow}
                    onAttach={props.onAttach}
                    onOpenLongText={props.onOpenLongText}
                  />
                ))}
              </tbody>
            </table>
          </div>
        </ContextMenuTrigger>
        <ContextMenuContent className="w-60">
          {ctxCell && (
            <>
              <div className="px-2 py-1 font-mono text-[11px] text-muted-foreground">
                {template.code}:{ctxCell.row}/{ctxCell.col}
              </div>
              <ContextMenuSeparator />
              <ContextMenuItem disabled={!editable(ctxCell.row, ctxCell.col)} onClick={() => props.onContextAction?.('na', ctxCell.row, ctxCell.col)}>
                <Minus /> Tatbiq etilmaydi (—)
              </ContextMenuItem>
              <ContextMenuItem disabled={props.canComment === false} onClick={() => props.onContextAction?.('comment', ctxCell.row, ctxCell.col)}>
                <MessageSquarePlus /> Izoh qo&apos;shish
              </ContextMenuItem>
              <ContextMenuItem
                disabled={!editable(ctxCell.row, ctxCell.col) || !props.prev || isEmpty(props.prev.values[ctxCell.row]?.[ctxCell.col])}
                onClick={() => props.onContextAction?.('copy_prev', ctxCell.row, ctxCell.col)}
              >
                <FileText /> Oldingi davr qiymatini ko&apos;chirish
              </ContextMenuItem>
              <ContextMenuItem onClick={() => props.onContextAction?.('history', ctxCell.row, ctxCell.col)}>
                <History /> Katak tarixi
              </ContextMenuItem>
              <ContextMenuSeparator />
              <ContextMenuItem disabled={!editable(ctxCell.row, ctxCell.col)} onClick={() => props.onContextAction?.('clear', ctxCell.row, ctxCell.col)}>
                <Trash2 /> Tozalash (bo&apos;sh)
              </ContextMenuItem>
            </>
          )}
        </ContextMenuContent>
      </ContextMenu>

      {hover && !editing && <CellTooltip {...props} hover={hover} findings={[...(findingsByCell.get(`${hover.row}/${hover.col}`) ?? []), ...(relatedByCell.get(`${hover.row}/${hover.col}`) ?? [])]} comments={commentsByCell.get(`${hover.row}/${hover.col}`) ?? []} kind={kinds.get(`${hover.row}/${hover.col}`) ?? 'input'} />}
    </div>
  );
}

/* ───────────────────────── qator ───────────────────────── */

interface RowProps {
  row: FlatRow;
  r: number;
  model: TemplateModel;
  columns: LeafColumn[];
  values: ValueGrid;
  resolved: ValueGrid;
  kinds: Map<string, CellKind>;
  findingsByCell: Map<string, Finding[]>;
  commentsByCell: Map<string, CellComment[]>;
  justifiedKeys?: Set<string>;
  attachmentsByRow: Map<string, number>;
  sel: { r: number; c: number } | null;
  editing: { r: number; c: number; initial: string } | null;
  collapsed: boolean;
  highlight?: Set<string>;
  prev?: ValueGrid;
  readOnly?: boolean;
  isPlanFact: boolean;
  onToggle: (code: string) => void;
  onSelect: (r: number, c: number, shift?: boolean) => void;
  onStartEdit: (r: number, c: number, firstChar: string | null) => void;
  onCommitEdit: (r: number, c: number, raw: string, dir: 'down' | 'right' | 'left' | 'none') => void;
  onCancelEdit: () => void;
  onEditorFocus: () => void;
  onCellEnter: (row: string, col: string, el: HTMLElement) => void;
  onCellLeave: () => void;
  onAddRow?: (parentCode: string) => void;
  onRemoveRow?: (code: string) => void;
  onRenameRow?: (code: string, label: string) => void;
  onAttach?: (row: string) => void;
  onOpenLongText?: (row: string, col: string) => void;
}

const GridRow = memo(function GridRow(p: RowProps) {
  const { row, r, columns } = p;
  const node = row.node;
  const hasKids = row.childCodes.length > 0;
  const parent = row.parentCode ? p.model.rowByCode.get(row.parentCode) : null;
  const isSubset = parent?.node.childrenRelation === 'subset';
  const bold = hasKids || row.isFormula;
  const rel = node.childrenRelation;
  const [renaming, setRenaming] = useState(false);
  const rowSelected = p.sel?.r === r;

  return (
    <tr className={cn('group/row', rowSelected && '[&>td]:bg-[color-mix(in_oklab,var(--cell-selected-bg),transparent_60%)]')}>
      <td
        className={cn('sticky left-0 z-10 border-r border-b bg-card px-2 font-mono text-[11px] whitespace-nowrap text-muted-foreground', bold && 'font-semibold text-foreground')}
        style={{ width: CODE_W, minWidth: CODE_W }}
      >
        {node.code}
      </td>
      <td className={cn('sticky z-10 border-r border-b bg-card px-1.5 py-1', bold && 'font-semibold')} style={{ left: CODE_W, width: NAME_W, minWidth: NAME_W, maxWidth: NAME_W }}>
        <div className="flex items-start gap-1" style={{ paddingLeft: row.depth * 12 }}>
          {hasKids ? (
            <button onClick={() => p.onToggle(row.code)} className="mt-0.5 rounded text-muted-foreground hover:bg-muted" aria-label={p.collapsed ? 'Ochish' : "Yig'ish"}>
              {p.collapsed ? <ChevronRight className="size-3.5" /> : <ChevronDown className="size-3.5" />}
            </button>
          ) : (
            <span className="w-3.5 shrink-0" />
          )}
          <span className="min-w-0 flex-1 leading-snug">
            {isSubset && <span className="mr-1 text-[11px] font-normal text-muted-foreground italic">shundan:</span>}
            {renaming && !p.readOnly ? (
              <input
                autoFocus
                defaultValue={node.label}
                className="w-full rounded border px-1 text-[12px] font-normal outline-none focus:ring-1 focus:ring-ring"
                onBlur={(e) => {
                  p.onRenameRow?.(row.code, e.target.value);
                  setRenaming(false);
                }}
                onKeyDown={(e) => {
                  e.stopPropagation();
                  if (e.key === 'Enter') (e.target as HTMLInputElement).blur();
                  if (e.key === 'Escape') setRenaming(false);
                }}
                onPaste={(e) => e.stopPropagation()}
              />
            ) : (
              <span
                className={cn('line-clamp-2 text-[12.5px]', row.dynamic && !p.readOnly && 'cursor-text hover:underline hover:decoration-dotted')}
                title={node.note ? `${node.label}\n\n${node.note}` : node.label}
                onDoubleClick={() => row.dynamic && !p.readOnly && setRenaming(true)}
              >
                {node.label || <span className="text-muted-foreground italic">(nomsiz qator)</span>}
              </span>
            )}
          </span>
          <span className="flex shrink-0 items-center gap-0.5 pt-0.5">
            {rel === 'sum' && <Sigma className={cn('size-3', row.isAuto ? 'text-muted-foreground' : 'text-primary')} aria-label="Yig'indi" />}
            {rel === 'subset' && <span className="text-[13px] leading-none font-semibold text-primary" title="Shundan">⊂</span>}
            {row.isFormula && <span className="font-serif text-[11px] text-muted-foreground italic">ƒ</span>}
            {node.allowDynamicRows && !p.readOnly && p.onAddRow && (
              <button onClick={() => p.onAddRow!(row.code)} className="rounded p-0.5 text-primary opacity-60 hover:bg-muted hover:opacity-100" title="Qator qo'shish">
                <Plus className="size-3" />
              </button>
            )}
            {row.dynamic && !p.readOnly && p.onRemoveRow && (
              <button onClick={() => p.onRemoveRow!(row.code)} className="rounded p-0.5 text-muted-foreground opacity-0 group-hover/row:opacity-60 hover:bg-muted hover:opacity-100" title="Qatorni o'chirish">
                <Trash2 className="size-3" />
              </button>
            )}
          </span>
        </div>
      </td>
      {columns.map((col, c) => (
        <GridCell key={col.path} {...p} col={col} c={c} bold={bold} />
      ))}
    </tr>
  );
});

function GridCell(p: RowProps & { col: LeafColumn; c: number; bold: boolean }) {
  const { row, col, r, c } = p;
  const key = `${row.code}/${col.path}`;
  const kind = p.kinds.get(key) ?? 'input';
  const raw = p.values[row.code]?.[col.path];
  const eff = kind === 'computed' ? p.resolved[row.code]?.[col.path] : raw ?? p.resolved[row.code]?.[col.path];
  const fs = p.findingsByCell.get(key);
  const sevs = fs?.map((f) => f.severity) ?? [];
  const hasError = sevs.includes('block') || sevs.includes('error');
  const hasWarn = !hasError && sevs.includes('warning');
  const justified = fs?.some((f) => p.justifiedKeys?.has(f.key));
  const comments = p.commentsByCell.get(key);
  const managerNote = comments?.some((x) => x.kind === 'manager' && !x.resolved);
  const naReason = comments?.some((x) => x.kind === 'na_reason' || x.kind === 'akm' || x.kind === 'import');
  const selected = p.sel?.r === r && p.sel?.c === c;
  const isEditing = p.editing?.r === r && p.editing?.c === c;
  const vt = cellValueType(p.model, row.code, col.path);
  const numeric = isNumericType(vt);
  const hl = p.highlight?.has(key);
  const prevV = p.prev?.[row.code]?.[col.path];

  let content: React.ReactNode;
  if (vt === 'file') {
    const n = p.attachmentsByRow.get(row.code) ?? 0;
    content =
      kind === 'disabled' ? null : (
        <button
          className={cn('inline-flex items-center gap-1 text-[11px]', n ? 'text-primary' : 'text-muted-foreground')}
          onClick={(e) => {
            e.stopPropagation();
            p.onAttach?.(row.code);
          }}
        >
          <Paperclip className="size-3" /> {n ? `${n} ta fayl` : p.readOnly ? '—' : 'biriktirish'}
        </button>
      );
  } else if (vt === 'longtext' && typeof raw === 'string' && raw) {
    content = <span className="line-clamp-2 text-left text-[11.5px] whitespace-normal">{raw}</span>;
  } else {
    content = formatValue(eff ?? null, col.decimals);
  }

  return (
    <td
      data-cell={key}
      data-r={r}
      data-c={c}
      onMouseDown={(e) => {
        if (e.button === 0) p.onSelect(r, c, e.shiftKey);
      }}
      onDoubleClick={() => p.onStartEdit(r, c, null)}
      onMouseEnter={(e) => p.onCellEnter(row.code, col.path, e.currentTarget)}
      onMouseLeave={p.onCellLeave}
      className={cn(
        'grid-cell relative h-7 border-r border-b px-1.5',
        numeric ? 'text-right whitespace-nowrap' : 'text-left',
        vt === 'longtext' ? 'max-w-[320px] min-w-[240px]' : vt === 'text' || vt === 'url' ? 'max-w-[240px] min-w-[150px] truncate' : '',
        p.bold && 'font-semibold',
        kind === 'computed' && 'cell-computed text-foreground/75',
        kind === 'disabled' && 'cell-disabled',
        kind === 'historical' && 'bg-muted/50 text-foreground/75',
        hasError && 'cell-error cell-corner-error',
        hasWarn && 'cell-warning cell-corner-warning',
        managerNote && 'cell-corner-manager',
        // qorong'i rejimda --cell-highlight-bg (amber) qora fonda zaytun-loyqa ko'rinadi — u yerda ko'k shaffof aralashma
        hl && !hasError && !hasWarn && 'bg-[var(--cell-highlight-bg)] dark:bg-[color-mix(in_oklab,var(--brand),transparent_78%)]',
        selected && 'z-[1] outline-2 -outline-offset-2 outline-[var(--brand)]',
        !p.readOnly && kind === 'input' && 'cursor-cell',
      )}
    >
      {isEditing ? (
        <CellEditor
          key={p.editing!.initial}
          initial={p.editing!.initial}
          options={vt === 'enum' ? col.node.options : undefined}
          numeric={numeric}
          onCommit={(v, dir) => p.onCommitEdit(r, c, v, dir)}
          onCancel={p.onCancelEdit}
          onFocus={p.onEditorFocus}
        />
      ) : (
        <>
          {kind === 'historical' && <Lock className="absolute top-1 left-1 size-2.5 text-muted-foreground/60" />}
          {raw === 'NA' && <span className="text-muted-foreground">—</span>}
          {raw !== 'NA' && content}
          {p.prev && numeric && !isPair(eff) && (
            <PrevLine prev={prevV} cur={eff} />
          )}
          {justified && <span className="absolute bottom-0.5 left-0.5 size-1.5 rounded-full bg-[var(--tone-sky-fg)]" title="Izoh bilan asoslangan" />}
          {naReason && !managerNote && <span className="absolute top-0.5 left-0.5 size-1 rounded-full bg-muted-foreground/60" />}
        </>
      )}
    </td>
  );
}

function PrevLine({ prev, cur }: { prev: CellValue | undefined; cur: CellValue | undefined }) {
  const p = num(prev ?? null);
  const c = num(cur ?? null);
  if (p === null) return <span className="block text-[10px] leading-none text-muted-foreground">—</span>;
  const ch = c !== null ? pctChange(c, p) : null;
  return (
    <span className="block text-[10px] leading-none text-muted-foreground">
      {formatValue(p)}
      {ch !== null && Math.abs(ch) > 0.0005 && (
        <span className={cn('ml-1', Math.abs(ch) > 0.1 ? 'text-[var(--tone-amber-fg)]' : '')}>
          {ch > 0 ? '+' : ''}
          {fmtNum(ch * 100, 0)}%
        </span>
      )}
    </span>
  );
}

function CellEditor({
  initial,
  numeric,
  options,
  onCommit,
  onCancel,
  onFocus,
}: {
  initial: string;
  numeric: boolean;
  options?: string[];
  onCommit: (v: string, dir: 'down' | 'right' | 'left' | 'none') => void;
  onCancel: () => void;
  onFocus: () => void;
}) {
  const ref = useRef<HTMLInputElement>(null);
  const done = useRef(false);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.focus();
    const len = el.value.length;
    el.setSelectionRange(len, len);
  }, []);
  const finish = (v: string, dir: 'down' | 'right' | 'left' | 'none') => {
    if (done.current) return;
    done.current = true;
    onCommit(v, dir);
  };
  return (
    <>
      <input
        ref={ref}
        defaultValue={initial}
        list={options ? 'enum-options' : undefined}
        inputMode={numeric ? 'decimal' : 'text'}
        className={cn('absolute inset-0 z-10 w-full min-w-[120px] bg-card px-1.5 outline-2 -outline-offset-2 outline-[var(--brand)]', numeric ? 'text-right tabular' : 'text-left')}
        onFocus={onFocus}
        onKeyDown={(e) => {
          e.stopPropagation();
          if (e.key === 'Enter') {
            e.preventDefault();
            finish(e.currentTarget.value, 'down');
          } else if (e.key === 'Tab') {
            e.preventDefault();
            finish(e.currentTarget.value, e.shiftKey ? 'left' : 'right');
          } else if (e.key === 'Escape') {
            e.preventDefault();
            done.current = true;
            onCancel();
          }
        }}
        onBlur={(e) => finish(e.currentTarget.value, 'none')}
      />
      {options && (
        <datalist id="enum-options">
          {options.map((o) => (
            <option key={o} value={o} />
          ))}
        </datalist>
      )}
    </>
  );
}

/* ───────────────────────── tooltip ───────────────────────── */

function CellTooltip(
  props: ReportGridProps & {
    hover: { row: string; col: string; rect: DOMRect };
    findings: Finding[];
    comments: CellComment[];
    kind: CellKind;
  },
) {
  const { hover, model } = props;
  const col = model.columnByPath.get(hover.col);
  const row = model.rowByCode.get(hover.row);
  const cur = props.resolved[hover.row]?.[hover.col] ?? null;
  const prevV = props.prev?.values[hover.row]?.[hover.col] ?? null;
  const ch = num(cur) !== null && num(prevV) !== null ? pctChange(num(cur)!, num(prevV)!) : null;
  const hasContent = props.findings.length || props.comments.length || props.prev || props.kind !== 'input';
  if (!hasContent || !row || !col) return null;
  const top = hover.rect.bottom + 6;
  const left = Math.min(window.innerWidth - 340, Math.max(8, hover.rect.left));
  return (
    <div className="pointer-events-none fixed z-50 w-80 rounded-xl border bg-popover p-3 text-xs shadow-[var(--shadow-pop)]" style={{ top: top + 180 > window.innerHeight ? hover.rect.top - 8 : top, left, transform: top + 180 > window.innerHeight ? 'translateY(-100%)' : undefined }}>
      <div className="mb-1 font-mono text-[10px] text-muted-foreground">
        {props.template.code}:{hover.row}/{hover.col}
      </div>
      <div className="mb-1.5 font-medium">
        {row.node.label} · {col.labels.join(' › ')}
      </div>
      {props.kind === 'computed' && (
        <div className="mb-1 text-muted-foreground">
          ƒ Hisoblanadi{col.computed ? `: ${col.computed}` : row.node.computed ? `: ${row.node.computed}` : row.isAuto ? ": bolalar yig'indisi" : ''}
        </div>
      )}
      {props.kind === 'disabled' && <div className="mb-1 text-muted-foreground">Dizayn bo&apos;yicha yopiq katak</div>}
      {props.kind === 'historical' && (
        <div className="mb-1 flex items-center gap-1 text-muted-foreground">
          <Lock className="size-3 shrink-0" /> Oldingi davr hisobotlaridan to&apos;ldirilgan (faqat o&apos;qish)
        </div>
      )}
      {props.prev && (
        <div className="mb-1.5 flex justify-between rounded-[8px] bg-secondary px-2 py-1">
          <span className="text-muted-foreground">{props.prev.label}:</span>
          <span className="tabular">
            {formatValue(prevV) || '—'}
            {ch !== null && (
              <span className={cn('ml-2 font-medium', Math.abs(ch) > 0.1 ? 'text-[var(--tone-amber-fg)]' : 'text-muted-foreground')}>
                {ch > 0 ? '+' : ''}
                {fmtNum(ch * 100, 1)}%
              </span>
            )}
          </span>
        </div>
      )}
      {props.findings.map((f) => {
        const imp = props.impacts?.byKey.get(f.key);
        const pen = imp ? imp.penalty : f.penalty;
        return (
          <div key={f.key} className="mb-1 flex gap-1.5">
            <SeverityIcon severity={f.severity} className="mt-0.5" />
            <span>
              {f.message}
              {pen > 0 && (
                <span className="ml-1 text-muted-foreground">
                  (−{pen}
                  {imp?.capped ? `, qoida bo'yicha maks −${imp.cap}` : ''})
                </span>
              )}
              {props.justifiedKeys?.has(f.key) && <span className="ml-1 text-[var(--tone-sky-fg)]">· asoslangan</span>}
            </span>
          </div>
        );
      })}
      {props.comments.map((c) => (
        <div key={c.id} className={cn('mt-1 rounded border-l-2 pl-2', c.kind === 'manager' ? 'border-[var(--series-1)]' : 'border-[var(--chart-grid)]')}>
          <span className="font-medium">{c.kind === 'manager' ? 'Boshqaruvchi' : c.kind === 'import' ? 'Import' : c.author}:</span> {c.text}
        </div>
      ))}
    </div>
  );
}

export type { RowNode };
