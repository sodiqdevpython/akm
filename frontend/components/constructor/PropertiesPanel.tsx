'use client';

// O'ng panel — tanlangan qator/ustun/katak xususiyatlari.

import { useMemo, useState } from 'react';
import { AlertCircle, CheckCircle2, Lock, MousePointerClick, Square, SquareDashed } from 'lucide-react';
import { toast } from 'sonner';
import type { ColumnNode, ReportTemplate, RowNode, ValueGrid, ValueType } from '@/types';
import { cn } from '@/lib/utils';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Switch } from '@/components/ui/switch';
import { Textarea } from '@/components/ui/textarea';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { checkExpr, evalExpr, formatValue, resolveColumnIdent, exprIdentifiers, type TemplateModel } from '@/lib/validation';
import { ruleExpression } from '@/lib/validation/describe';
import { byColPath, byRowCode } from './treeOps';
import type { Selection } from './StructureTree';

const VALUE_TYPES: { v: ValueType | 'default'; l: string }[] = [
  { v: 'default', l: 'Butun son (standart)' },
  { v: 'decimal', l: "O'nli son" },
  { v: 'pair', l: 'Juftlik (nomda / adabiyot)' },
  { v: 'text', l: 'Matn' },
  { v: 'longtext', l: 'Uzun matn' },
  { v: 'url', l: 'Havola' },
  { v: 'date', l: 'Sana' },
  { v: 'enum', l: 'Tanlov' },
  { v: 'file', l: 'Fayl' },
];

interface Props {
  template: ReportTemplate;
  model: TemplateModel;
  selection: Selection;
  readOnly?: boolean;
  testValues: ValueGrid;
  onRow: (code: string, fn: (r: RowNode) => void) => void;
  onRenameRow: (from: string, to: string) => void;
  /** ustun kalitini o'zgartirish (havolalar ham yangilanadi) */
  onRenameCol: (path: string, key: string) => void;
  onCol: (path: string, fn: (c: ColumnNode) => void) => void;
  onToggleDisabled: (cells: string[], disabled: boolean) => void;
}

export function PropertiesPanel(p: Props) {
  const { selection } = p;
  if (!selection)
    return (
      <div className="flex flex-col items-center gap-2.5 px-6 py-12 text-center">
        <span className="flex size-11 items-center justify-center rounded-full bg-[var(--color-primary-soft)] text-[var(--color-primary-hex)]">
          <MousePointerClick className="size-5" />
        </span>
        <div className="text-[14px] font-medium">Element tanlanmagan</div>
        <p className="max-w-[240px] text-[13px] text-muted-foreground">Chapdagi daraxtdan qator/ustun yoki markazdagi jadvaldan katakni tanlang</p>
      </div>
    );
  if (selection.kind === 'row') {
    const row = byRowCode(selection.id)(p.template.rows)?.node;
    return row ? <RowProps key={row.code} row={row} {...p} /> : null;
  }
  if (selection.kind === 'col') {
    const col = byColPath(selection.id)(p.template.columns)?.node;
    return col ? <ColProps key={selection.id} col={col} path={selection.id} {...p} /> : null;
  }
  return <CellProps cells={selection.cells} {...p} />;
}

function Field({ label, children, hint }: { label: string; children: React.ReactNode; hint?: React.ReactNode }) {
  return (
    <div className="min-w-0 space-y-1.5">
      <Label className="text-[13px] font-medium">{label}</Label>
      {children}
      {hint && <div className="text-[12px] leading-4 text-muted-foreground">{hint}</div>}
    </div>
  );
}

/** Xususiyatlar guruhi: sarlavha + izoh, ostida maydonlar */
function Group({ title, description, children }: { title: string; description?: string; children: React.ReactNode }) {
  return (
    <section className="space-y-3.5 p-4">
      <div>
        <h3 className="text-[14px] leading-5 font-semibold text-foreground">{title}</h3>
        {description && <p className="text-[12.5px] leading-4 text-muted-foreground">{description}</p>}
      </div>
      {children}
    </section>
  );
}

/** Switch qatori: yorliq + izoh chapda, almashtirgich o'ngda */
function ToggleRow({ label, hint, checked, onChange, disabled }: { label: React.ReactNode; hint?: string; checked: boolean; onChange: (v: boolean) => void; disabled?: boolean }) {
  return (
    <label className={cn('flex items-center justify-between gap-3 rounded-[10px] border px-3 py-2.5', disabled ? 'cursor-not-allowed' : 'cursor-pointer hover:bg-[var(--color-subtle)]')}>
      <span className="min-w-0">
        <span className="block text-[13px] font-medium">{label}</span>
        {hint && <span className="block text-[12px] leading-4 text-muted-foreground">{hint}</span>}
      </span>
      <Switch disabled={disabled} checked={checked} onCheckedChange={onChange} />
    </label>
  );
}

function RowProps({ row, template, readOnly, onRow, onRenameRow, model }: Props & { row: RowNode }) {
  const [code, setCode] = useState(row.code);
  const hasKids = Boolean(row.children?.length);
  const otherRows = model.rows.filter((r) => r.code !== row.code);
  const upd = (fn: (r: RowNode) => void) => onRow(row.code, fn);
  return (
    <div className="divide-y">
      <Group title="Qator" description="Kod va nom — AKM shaklda ko'radi">
        <div className="grid grid-cols-[90px_minmax(0,1fr)] gap-2.5">
          <Field label="Kod">
            <Input
              disabled={readOnly}
              value={code}
              onChange={(e) => setCode(e.target.value.trim())}
              onKeyDown={(e) => e.key === 'Enter' && (e.target as HTMLInputElement).blur()}
              onBlur={() => {
                if (code === row.code) return;
                if (!code || model.rowByCode.has(code)) {
                  toast.error(!code ? "Qator kodi bo'sh bo'lmasligi kerak" : `«${code}» kodi band`);
                  setCode(row.code);
                  return;
                }
                onRenameRow(row.code, code);
              }}
              className="font-mono"
            />
          </Field>
          <Field label="Nomi">
            <Input disabled={readOnly} value={row.label} onChange={(e) => upd((r) => (r.label = e.target.value))} />
          </Field>
        </div>
      </Group>
      <Group title="Hisoblash" description="Bolalar munosabati, tenglik va formula">
        {hasKids && (
          <>
            <Field label="Bolalar munosabati" hint={row.childrenRelation === 'sum' ? "Ota = Σ bolalar (har bir ustun bo'yicha)" : row.childrenRelation === 'subset' ? '"Shundan": har bir bola ≤ ota' : 'Faqat guruhlash'}>
              <Select disabled={readOnly} value={row.childrenRelation ?? 'none'} onValueChange={(v) => upd((r) => (r.childrenRelation = v as RowNode['childrenRelation']))}>
                <SelectTrigger className="w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="sum">Σ Yig&apos;indi</SelectItem>
                  <SelectItem value="subset">⊂ Shundan</SelectItem>
                  <SelectItem value="none">Mustaqil</SelectItem>
                </SelectContent>
              </Select>
            </Field>
            {row.childrenRelation === 'sum' && (
              <Field label="Yig'indi rejimi">
                <Select disabled={readOnly} value={row.aggregateMode ?? 'validate'} onValueChange={(v) => upd((r) => (r.aggregateMode = v as RowNode['aggregateMode']))}>
                  <SelectTrigger className="w-full">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="validate">AKM kiritadi, tizim tekshiradi</SelectItem>
                    <SelectItem value="auto">Avtomatik hisoblash</SelectItem>
                  </SelectContent>
                </Select>
              </Field>
            )}
          </>
        )}
        <Field label="Teng bo'lishi kerak (qator)">
          <Select disabled={readOnly} value={row.mustEqualRow ?? '—'} onValueChange={(v) => upd((r) => (r.mustEqualRow = v === '—' ? undefined : v))}>
            <SelectTrigger className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="—">—</SelectItem>
              {otherRows.map((r) => (
                <SelectItem key={r.code} value={r.code}>
                  {r.code}. {r.node.label.slice(0, 40)}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </Field>
        <Field label="Qator formulasi (masalan 1 + 2 + 3)" hint="Berilsa — qator hisoblanadi (J6 «Jami» kabi)">
          <Input disabled={readOnly} className="font-mono" value={row.computed ?? ''} onChange={(e) => upd((r) => (r.computed = e.target.value || undefined))} />
        </Field>
      </Group>
      <Group title="Qiymat" description="Birlik, o'lchov turi va qiymat turi">
        <div className="grid grid-cols-2 gap-2.5">
          <Field label="O'lchov birligi">
            <Input disabled={readOnly} value={row.unit ?? ''} onChange={(e) => upd((r) => (r.unit = e.target.value || undefined))} />
          </Field>
          <Field label="Stock / flow">
            <Select disabled={readOnly} value={row.measure ?? '—'} onValueChange={(v) => upd((r) => (r.measure = v === '—' ? undefined : (v as RowNode['measure'])))}>
              <SelectTrigger className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="—">meros</SelectItem>
                <SelectItem value="stock">stock (holatiga)</SelectItem>
                <SelectItem value="flow">flow (davr ichida)</SelectItem>
              </SelectContent>
            </Select>
          </Field>
        </div>
        <Field label="Qiymat turi (qator)">
          <Select disabled={readOnly} value={row.valueType ?? 'default'} onValueChange={(v) => upd((r) => (r.valueType = v === 'default' ? undefined : (v as ValueType)))}>
            <SelectTrigger className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="default">Ustun turi bo&apos;yicha</SelectItem>
              <SelectItem value="pair">Juftlik</SelectItem>
            </SelectContent>
          </Select>
        </Field>
      </Group>
      <Group title="Qo'shimcha">
        <ToggleRow label="Dinamik qatorlar" hint="AKM o'zi qator qo'sha oladi" disabled={readOnly} checked={Boolean(row.allowDynamicRows)} onChange={(v) => upd((r) => (r.allowDynamicRows = v || undefined))} />
        <Field label="Izoh (AKMga ko'rinadi)">
          <Textarea disabled={readOnly} value={row.note ?? ''} onChange={(e) => upd((r) => (r.note = e.target.value || undefined))} className="min-h-16 text-[13px]" />
        </Field>
      </Group>
      <RulesTouching template={template} match={(txt) => txt.includes(`:${row.code}/`) || txt.includes(`(${row.code})`)} />
    </div>
  );
}

function ColProps({ col, path, template, model, readOnly, onCol, onRenameCol, testValues }: Props & { col: ColumnNode; path: string }) {
  const upd = (fn: (c: ColumnNode) => void) => onCol(path, fn);
  // kalit fokus yo'qolganda qo'llanadi — har bir harfda yo'l o'zgarib, boshqa ustun tanlanib qolmasligi uchun
  const [key, setKey] = useState(col.key);
  const isLeaf = !col.children?.length;
  const parentPath = path.includes('.') ? path.slice(0, path.lastIndexOf('.')) : '';
  return (
    <div className="divide-y">
      <Group title={isLeaf ? 'Ustun' : 'Ustun (guruh)'} description="Kalit formulalar va qoidalarda ishlatiladi">
        <div className="grid grid-cols-[110px_minmax(0,1fr)] gap-2.5">
          <Field label="Kalit">
            <Input
              disabled={readOnly}
              className="font-mono"
              value={key}
              onChange={(e) => setKey(e.target.value.replace(/[^A-Za-z0-9_]/g, ''))}
              onKeyDown={(e) => e.key === 'Enter' && (e.target as HTMLInputElement).blur()}
              onBlur={() => {
                if (key === col.key) return;
                const siblings = parentPath ? (byColPath(parentPath)(template.columns)?.node.children ?? []) : template.columns;
                if (!key || siblings.some((c) => c !== col && c.key === key)) {
                  toast.error(!key ? "Kalit bo'sh bo'lmasligi kerak" : `«${key}» kaliti shu guruhda band`);
                  setKey(col.key);
                  return;
                }
                onRenameCol(path, key);
              }}
            />
          </Field>
          <Field label="Nomi">
            <Input disabled={readOnly} value={col.label} onChange={(e) => upd((c) => (c.label = e.target.value))} />
          </Field>
        </div>
        <div className="truncate rounded-[8px] bg-secondary px-2.5 py-1.5 font-mono text-[12px] text-muted-foreground">
          yo&apos;l: {template.code}:*/{path}
        </div>
      </Group>
      <Group title="Qiymat" description="Tur, birlik va aniqlik">
        <Field label="Qiymat turi">
          <Select disabled={readOnly} value={col.valueType ?? 'default'} onValueChange={(v) => upd((c) => (c.valueType = v === 'default' ? undefined : (v as ValueType)))}>
            <SelectTrigger className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {VALUE_TYPES.map((t) => (
                <SelectItem key={t.v} value={t.v}>
                  {t.l}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </Field>
        {col.valueType === 'enum' && (
          <Field label="Tanlov variantlari (vergul bilan)">
            <Input
              disabled={readOnly}
              value={(col.options ?? []).join(', ')}
              onChange={(e) =>
                upd(
                  (c) =>
                    (c.options = e.target.value
                      .split(',')
                      .map((x) => x.trim())
                      .filter(Boolean)),
                )
              }
            />
          </Field>
        )}
        <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 xl:grid-cols-2 2xl:grid-cols-3">
          <Field label="Birlik">
            <Input disabled={readOnly} value={col.unit ?? ''} onChange={(e) => upd((c) => (c.unit = e.target.value || undefined))} />
          </Field>
          <Field label="O'nli xona">
            <Input disabled={readOnly} type="number" min={0} max={4} value={col.decimals ?? ''} onChange={(e) => upd((c) => (c.decimals = e.target.value === '' ? undefined : Number(e.target.value)))} />
          </Field>
          <Field label="Stock/flow">
            <Select disabled={readOnly} value={col.measure ?? '—'} onValueChange={(v) => upd((c) => (c.measure = v === '—' ? undefined : (v as ColumnNode['measure'])))}>
              <SelectTrigger className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="—">meros</SelectItem>
                <SelectItem value="stock">stock</SelectItem>
                <SelectItem value="flow">flow</SelectItem>
              </SelectContent>
            </Select>
          </Field>
        </div>
      </Group>
      <Group title="Qoidalar va formula">
        <ToggleRow label="Majburiy" hint="Bo'sh qolsa ball ayiriladi" disabled={readOnly} checked={Boolean(col.required)} onChange={(v) => upd((c) => (c.required = v || undefined))} />
        <ToggleRow
          label={
            <span className="inline-flex items-center gap-1.5">
              <Lock className="size-3.5 text-muted-foreground" /> Tarixiy
            </span>
          }
          hint="Oldingi davrdan to'ldiriladi"
          disabled={readOnly}
          checked={Boolean(col.historical)}
          onChange={(v) => upd((c) => (c.historical = v || undefined))}
        />
        {isLeaf && <FormulaField value={col.computed ?? ''} readOnly={readOnly} model={model} parentPath={parentPath} testValues={testValues} onChange={(v) => upd((c) => (c.computed = v || undefined))} />}
        <Field label="Izoh">
          <Textarea disabled={readOnly} value={col.note ?? ''} onChange={(e) => upd((c) => (c.note = e.target.value || undefined))} className="min-h-16 text-[13px]" />
        </Field>
      </Group>
      <RulesTouching template={template} match={(txt) => txt.includes(path)} />
    </div>
  );
}

/** Formula maydoni: ustun kalitlarini avtokomplit + natijani darhol tekshirish */
function FormulaField({ value, onChange, readOnly, model, parentPath, testValues }: { value: string; onChange: (v: string) => void; readOnly?: boolean; model: TemplateModel; parentPath: string; testValues: ValueGrid }) {
  const [focused, setFocused] = useState(false);
  const exists = (p: string) => model.columnByPath.has(p);
  const known = (id: string) => resolveColumnIdent(id, parentPath, exists) !== null;
  const check = value ? checkExpr(value, known) : null;
  const token = value.match(/[A-Za-z_][A-Za-z0-9_.]*$/)?.[0] ?? '';
  const suggestions = useMemo(() => {
    const all = model.leafColumns.filter((c) => !c.computed).flatMap((c) => (parentPath && c.path.startsWith(parentPath + '.') ? [c.path.slice(parentPath.length + 1), c.path] : [c.path]));
    return Array.from(new Set(all))
      .filter((s) => !token || s.startsWith(token))
      .slice(0, 8);
  }, [model, parentPath, token]);
  const sample = useMemo(() => {
    if (!value || !check?.ok) return null;
    const row = model.rows.find((r) => Object.keys(testValues[r.code] ?? {}).length);
    if (!row) return null;
    const v = evalExpr(value, (id) => {
      const p = resolveColumnIdent(id, parentPath, exists);
      return p ? testValues[row.code]?.[p] : null;
    });
    return { row: row.code, v: typeof v === 'number' || (v && typeof v === 'object') ? formatValue(v as never) : '—' };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [value, check?.ok, testValues, model, parentPath]);
  return (
    <Field label="ƒ Formula (hisoblanadigan ustun)">
      <div className="relative">
        <Input
          disabled={readOnly}
          className="font-mono text-[13px]"
          placeholder="masalan: erkak + ayol"
          value={value}
          onFocus={() => setFocused(true)}
          onBlur={() => setTimeout(() => setFocused(false), 150)}
          onChange={(e) => onChange(e.target.value)}
        />
        {focused && !readOnly && suggestions.length > 0 && (
          <ul className="absolute z-20 mt-1 max-h-44 w-full overflow-y-auto rounded-[10px] border bg-popover p-1 text-[13px] shadow-[var(--shadow-pop)]">
            {suggestions.map((s) => (
              <li key={s}>
                <button
                  className="w-full rounded-[6px] px-2 py-1.5 text-left font-mono hover:bg-secondary"
                  onMouseDown={(e) => e.preventDefault()}
                  onClick={() => onChange(value.slice(0, value.length - token.length) + s + ' ')}
                >
                  {s}
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
      {check && (
        <div className={cn('flex flex-wrap items-center gap-1 text-[12px]', check.ok ? 'text-[var(--tone-green-fg)]' : 'text-[var(--tone-rose-fg)]')}>
          {check.ok ? <CheckCircle2 className="size-3" /> : <AlertCircle className="size-3" />}
          {check.ok ? `To'g'ri · ${exprIdentifiers(value).length} ta ustun` : check.error}
          {sample && (
            <span className="ml-auto text-muted-foreground">
              sinov: {sample.row}-qator → {sample.v}
            </span>
          )}
        </div>
      )}
    </Field>
  );
}

function CellProps({ cells, template, readOnly, onToggleDisabled }: Props & { cells: string[] }) {
  const disabled = new Set(template.disabledCells ?? []);
  const allDisabled = cells.every((c) => disabled.has(c));
  return (
    <div className="divide-y">
      <Group title={cells.length > 1 ? `Kataklar (${cells.length})` : 'Katak'} description="Shift+bosish — bir nechta katak tanlash">
        <ul className="max-h-44 divide-y overflow-y-auto rounded-[10px] border font-mono text-[12px]">
          {cells.map((c) => (
            <li key={c} className="flex items-center gap-2 px-3 py-1.5">
              {disabled.has(c) ? <SquareDashed className="size-3.5 text-muted-foreground" /> : <Square className="size-3.5 text-muted-foreground" />}
              <span className="truncate">
                {template.code}:{c}
              </span>
              {disabled.has(c) && <span className="ml-auto font-sans text-[11.5px] text-muted-foreground">yopiq</span>}
            </li>
          ))}
        </ul>
        {!readOnly && (
          <Button variant="outline" className="w-full" onClick={() => onToggleDisabled(cells, !allDisabled)}>
            {allDisabled ? <Square /> : <SquareDashed />}
            {allDisabled ? 'Yopiqlikni olib tashlash' : "Dizayn bo'yicha yopiq (shtrix)"}
          </Button>
        )}
        <p className="text-[12px] leading-4 text-muted-foreground">«Kataklar xaritasi» rejimida bosish yopiq/ochiq holatni almashtiradi.</p>
      </Group>
      <RulesTouching template={template} match={(txt) => cells.some((c) => txt.includes(c) || txt.includes(`:${c.split('/')[0]}/*`))} />
    </div>
  );
}

function RulesTouching({ template, match }: { template: ReportTemplate; match: (expr: string) => boolean }) {
  const list = template.rules.filter((r) => match(ruleExpression(r, template.code)));
  if (!list.length) return null;
  return (
    <section className="space-y-2.5 p-4">
      <h3 className="flex items-center gap-2 text-[14px] font-semibold">
        Bog&apos;liq qoidalar
        <span className="inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-secondary px-1.5 text-[11px] font-semibold text-muted-foreground tabular">{list.length}</span>
      </h3>
      <ul className="space-y-1.5">
        {list.map((r) => (
          <li key={r.id} className="rounded-[10px] border bg-[var(--color-subtle)] px-3 py-2 text-[12.5px] leading-4">
            <span className="mb-0.5 block font-mono text-[11.5px] font-medium text-[var(--color-primary-hex)]">{r.id}</span>
            <span className="text-muted-foreground">{r.message}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
