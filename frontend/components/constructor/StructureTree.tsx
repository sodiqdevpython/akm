'use client';

// Chap panel — Tuzilma: qatorlar va ustunlar daraxti. Drag-and-drop (aka-ukalar ichida),
// Tab / Shift+Tab — ichma-ich joylashtirish, belgilar: Σ ⊂ ƒ 🔒.

import { useEffect, useRef, useState, type KeyboardEvent } from 'react';
import { DndContext, KeyboardSensor, PointerSensor, closestCenter, useSensor, useSensors, type DragEndEvent } from '@dnd-kit/core';
import { SortableContext, sortableKeyboardCoordinates, useSortable, verticalListSortingStrategy } from '@dnd-kit/sortable';
import { CSS } from '@dnd-kit/utilities';
import { ArrowLeftToLine, ArrowRightToLine, ChevronRight, GripVertical, Hash, ListPlus, Lock, Plus, Sigma, Trash2 } from 'lucide-react';
import type { ColumnNode, RowNode } from '@/types';
import { cn } from '@/lib/utils';
import { Button } from '@/components/ui/button';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';

export type Selection = { kind: 'row'; id: string } | { kind: 'col'; id: string } | { kind: 'cell'; cells: string[] } | null;

interface TreeItem {
  id: string;
  label: string;
  sub?: string;
  badges: React.ReactNode;
  children: TreeItem[];
}

function rowItems(rows: RowNode[]): TreeItem[] {
  return rows.map((r) => ({
    id: r.code,
    label: r.label || '(nomsiz)',
    sub: r.code,
    badges: (
      <>
        {r.childrenRelation === 'sum' && (
          <span title={r.aggregateMode === 'auto' ? "Yig'indi (avtomatik)" : "Yig'indi"} className="inline-flex">
            <Sigma className={cn('size-3', r.aggregateMode === 'auto' ? 'text-muted-foreground' : 'text-[var(--color-primary-hex)]')} />
          </span>
        )}
        {/* ⊂ 11px'da «c» harfiga o'xshab qolardi — kattaroq va izohli */}
        {r.childrenRelation === 'subset' && (
          <span title="Shundan (tarkibiy qism)" className="text-[13px] leading-none font-semibold text-[var(--color-primary-hex)]">
            ⊂
          </span>
        )}
        {r.computed && (
          <span title="Hisoblanadigan qator" className="font-serif text-[12px] italic">
            ƒ
          </span>
        )}
        {r.mustEqualRow && (
          <span title={`${r.mustEqualRow}-qatorga teng bo'lishi kerak`} className="font-mono text-[10.5px] text-muted-foreground">
            ={r.mustEqualRow}
          </span>
        )}
        {r.allowDynamicRows && (
          <span title="Dinamik qatorlar" className="inline-flex">
            <ListPlus className="size-3 text-muted-foreground" />
          </span>
        )}
      </>
    ),
    children: r.children ? rowItems(r.children) : [],
  }));
}

function colItems(cols: ColumnNode[], prefix = ''): TreeItem[] {
  return cols.map((c) => {
    const path = prefix ? `${prefix}.${c.key}` : c.key;
    return {
      id: path,
      label: c.label || '(nomsiz)',
      sub: c.key,
      badges: (
        <>
          {c.computed && <span className="font-serif text-[11px] italic">ƒ</span>}
          {c.historical && <Lock className="size-3 text-muted-foreground" />}
          {c.valueType && c.valueType !== 'int' && <span className="text-[9px] text-muted-foreground uppercase">{c.valueType}</span>}
          {c.required && <span className="text-[11px] font-semibold text-[var(--tone-rose-fg)]">*</span>}
        </>
      ),
      children: c.children ? colItems(c.children, path) : [],
    };
  });
}

interface Props {
  rows: RowNode[];
  columns: ColumnNode[];
  tab: 'rows' | 'cols';
  onTab: (t: 'rows' | 'cols') => void;
  selection: Selection;
  onSelect: (s: Selection) => void;
  readOnly?: boolean;
  onAdd: (kind: 'row' | 'col', parentId: string | null) => void;
  onAddSibling: (kind: 'row' | 'col', id: string) => void;
  /** o'chirish so'rovi — chaqiruvchi tasdiqlash oynasini ko'rsatadi */
  onRemove: (kind: 'row' | 'col', id: string) => void;
  onIndent: (kind: 'row' | 'col', id: string, dir: 1 | -1) => void;
  onMove: (kind: 'row' | 'col', id: string, toIndex: number) => void;
  onRenumber: () => void;
}

export function StructureTree(p: Props) {
  const selectedId = p.selection && p.selection.kind !== 'cell' ? p.selection.id : null;
  const kind = p.tab === 'rows' ? 'row' : 'col';

  const onKey = (e: KeyboardEvent) => {
    // faqat daraxt konteynerining o'zi fokusda bo'lsa (sudrash tutqichi / ▾ tugmasidagi Enter emas)
    if (e.target !== e.currentTarget || !selectedId || p.readOnly) return;
    if (e.key === 'Escape') {
      // tanlov bekor qilinadi — keyin Tab fokusni daraxtdan chiqaradi
      p.onSelect(null);
    } else if (e.key === 'Tab') {
      e.preventDefault();
      p.onIndent(kind, selectedId, e.shiftKey ? -1 : 1);
    } else if (e.key === 'Delete') {
      // tasdiqlash oynasini chaqiruvchi (muharrir) ko'rsatadi — bog'langan qoidalar soni bilan
      p.onRemove(kind, selectedId);
    } else if (e.key === 'Enter') {
      e.preventDefault();
      p.onAddSibling(kind, selectedId);
    }
  };

  const items = p.tab === 'rows' ? rowItems(p.rows) : colItems(p.columns);

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex min-h-[56px] items-center gap-3 border-b px-4 py-2.5">
        <div className="min-w-0 flex-1">
          <h2 className="text-[15px] leading-5 font-semibold">Tuzilma</h2>
          <p className="truncate text-[12.5px] text-muted-foreground">{kind === 'row' ? 'Qatorlar daraxti' : 'Ustunlar daraxti'}</p>
        </div>
        <Tabs value={p.tab} onValueChange={(v) => p.onTab(v as 'rows' | 'cols')} className="gap-0">
          <TabsList className="h-9! p-0.5">
            <TabsTrigger value="rows" className="px-2.5 text-[13px]">
              Qatorlar
            </TabsTrigger>
            <TabsTrigger value="cols" className="px-2.5 text-[13px]">
              Ustunlar
            </TabsTrigger>
          </TabsList>
          <TabsContent value={p.tab} />
        </Tabs>
      </div>
      {!p.readOnly && (
        <div className="flex flex-wrap items-center gap-1.5 border-b bg-[var(--color-subtle)] px-3 py-2">
          <Button size="sm" variant="outline" onClick={() => p.onAdd(kind, null)}>
            <Plus /> {kind === 'row' ? 'Qator' : 'Ustun'}
          </Button>
          <Button size="sm" variant="outline" disabled={!selectedId} onClick={() => selectedId && p.onAdd(kind, selectedId)} title="Tanlangan tugunga bola qo'shish">
            <ListPlus /> Bola
          </Button>
          <span className="mx-0.5 h-5 w-px bg-border" aria-hidden />
          <Button size="icon-sm" variant="ghost" disabled={!selectedId} onClick={() => selectedId && p.onIndent(kind, selectedId, 1)} title="Ichkariga (Tab)" aria-label="Ichkariga">
            <ArrowRightToLine />
          </Button>
          <Button size="icon-sm" variant="ghost" disabled={!selectedId} onClick={() => selectedId && p.onIndent(kind, selectedId, -1)} title="Tashqariga (Shift+Tab)" aria-label="Tashqariga">
            <ArrowLeftToLine />
          </Button>
          <Button size="icon-sm" variant="ghost" className="hover:bg-[var(--tone-rose-bg)] hover:text-[var(--tone-rose-fg)]" disabled={!selectedId} onClick={() => selectedId && p.onRemove(kind, selectedId)} title="O'chirish (Delete)" aria-label="O'chirish">
            <Trash2 />
          </Button>
          {kind === 'row' && (
            <Button size="icon-sm" variant="ghost" onClick={p.onRenumber} title="Kodlarni joylashuv bo'yicha qayta raqamlash (1, 1.1, 1.1.1)" aria-label="Qayta raqamlash">
              <Hash />
            </Button>
          )}
        </div>
      )}
      <div className="min-h-0 flex-1 overflow-y-auto p-2 outline-none focus-visible:ring-2 focus-visible:ring-ring/30 focus-visible:ring-inset" tabIndex={0} onKeyDown={onKey} role="tree" aria-label={kind === 'row' ? 'Qatorlar daraxti' : 'Ustunlar daraxti'}>
        {items.length === 0 ? (
          <div className="flex flex-col items-center gap-2 px-4 py-10 text-center">
            <span className="flex size-10 items-center justify-center rounded-full bg-[var(--color-primary-soft)] text-[var(--color-primary-hex)]">
              <ListPlus className="size-[18px]" />
            </span>
            <div className="text-[13px] text-muted-foreground">{kind === 'row' ? "Qatorlar yo'q — «+ Qator» bilan qo'shing" : "Ustunlar yo'q — «+ Ustun» bilan qo'shing"}</div>
          </div>
        ) : (
          <Level items={items} depth={0} kind={kind} selectedId={selectedId} onSelect={(id) => p.onSelect({ kind, id })} onMove={p.onMove} readOnly={p.readOnly} />
        )}
      </div>
      {/* tahrir yorliqlari faqat tahrirlash mumkin bo'lganda (e'lon qilingan versiyada foydasiz shovqin) */}
      {!p.readOnly && (
        <div className="border-t px-4 py-2 text-[11.5px] leading-4 text-[var(--color-text-faint)]">
        <kbd className="font-sans font-medium text-muted-foreground">Tab</kbd> ichkariga · <kbd className="font-sans font-medium text-muted-foreground">Shift+Tab</kbd> tashqariga · <kbd className="font-sans font-medium text-muted-foreground">Enter</kbd> yonma-yon · <kbd className="font-sans font-medium text-muted-foreground">Delete</kbd> o&apos;chirish · <kbd className="font-sans font-medium text-muted-foreground">Esc</kbd> bekor · sudrab tartiblash
        </div>
      )}
    </div>
  );
}

function Level({ items, depth, kind, selectedId, onSelect, onMove, readOnly }: { items: TreeItem[]; depth: number; kind: 'row' | 'col'; selectedId: string | null; onSelect: (id: string) => void; onMove: Props['onMove']; readOnly?: boolean }) {
  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 4 } }), useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }));
  const onDragEnd = (e: DragEndEvent) => {
    if (!e.over || e.active.id === e.over.id) return;
    const to = items.findIndex((i) => i.id === e.over!.id);
    onMove(kind, String(e.active.id), to);
  };
  return (
    <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={onDragEnd}>
      <SortableContext items={items.map((i) => i.id)} strategy={verticalListSortingStrategy}>
        <ul>
          {items.map((it) => (
            <SortableNode key={it.id} it={it} depth={depth} kind={kind} selectedId={selectedId} onSelect={onSelect} onMove={onMove} readOnly={readOnly} />
          ))}
        </ul>
      </SortableContext>
    </DndContext>
  );
}

function SortableNode({ it, depth, kind, selectedId, onSelect, onMove, readOnly }: { it: TreeItem; depth: number; kind: 'row' | 'col'; selectedId: string | null; onSelect: (id: string) => void; onMove: Props['onMove']; readOnly?: boolean }) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({ id: it.id, disabled: readOnly });
  const [open, setOpen] = useState(true);
  // tanlangan tugun (masalan, yangi qo'shilgan qator ro'yxat oxirida) ko'rinadigan joyga suriladi
  const rowRef = useRef<HTMLDivElement>(null);
  const selected = selectedId === it.id;
  useEffect(() => {
    if (selected) rowRef.current?.scrollIntoView({ block: 'nearest' });
  }, [selected]);
  return (
    <li ref={setNodeRef} style={{ transform: CSS.Transform.toString(transform), transition }} className={cn(isDragging && 'z-10 opacity-70')}>
      <div
        ref={rowRef}
        className={cn(
          'group flex min-h-8 cursor-pointer items-center gap-1.5 rounded-[8px] py-1 pr-2 text-[13px] transition-colors',
          selectedId === it.id ? 'bg-[var(--color-primary-soft)] font-medium text-[var(--color-primary-hex)]' : 'text-foreground hover:bg-secondary',
        )}
        style={{ paddingLeft: 6 + depth * 16 }}
        onClick={() => onSelect(it.id)}
      >
        {!readOnly && (
          <span {...attributes} {...listeners} className="cursor-grab text-[var(--color-text-faint)] opacity-40 transition group-hover:opacity-100" aria-label="Sudrash">
            <GripVertical className="size-3.5" />
          </span>
        )}
        {it.children.length ? (
          <button
            onClick={(e) => {
              e.stopPropagation();
              setOpen((o) => !o);
            }}
            className="flex size-4 shrink-0 items-center justify-center rounded text-muted-foreground hover:bg-card hover:text-foreground"
            aria-label={open ? 'Yopish' : 'Ochish'}
            aria-expanded={open}
          >
            <ChevronRight className={cn('size-3.5 transition-transform', open && 'rotate-90')} />
          </button>
        ) : (
          <span className="w-4 shrink-0" />
        )}
        <span className={cn('shrink-0 rounded-[5px] px-1 font-mono text-[11px] tabular', selectedId === it.id ? 'bg-card text-[var(--color-primary-hex)]' : 'bg-secondary text-muted-foreground')}>{it.sub}</span>
        <span className="min-w-0 flex-1 truncate">{it.label}</span>
        <span className="flex shrink-0 items-center gap-1">{it.badges}</span>
      </div>
      {open && it.children.length > 0 && <Level items={it.children} depth={depth + 1} kind={kind} selectedId={selectedId} onSelect={onSelect} onMove={onMove} readOnly={readOnly} />}
    </li>
  );
}
