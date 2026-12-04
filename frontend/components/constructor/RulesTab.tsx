'use client';

// Tekshiruv qoidalari: avtomatik (daraxtdan) + qo'lda yozilgan. Vizual qoida quruvchi.

import { useEffect, useMemo, useRef, useState } from 'react';
import { AlertCircle, Crosshair, Pencil, Plus, Trash2 } from 'lucide-react';
import type { CompareOp, ReportTemplate, Rule, RuleType, Severity } from '@/types';
import { cn } from '@/lib/utils';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Switch } from '@/components/ui/switch';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { SeverityIcon } from '@/components/common/badges';
import { ReportGrid } from '@/components/grid/ReportGrid';
import { RULE_TYPE_LABELS, effectivePenalty, effectiveRules, getModel, prepare, validate, type PrecheckIssue } from '@/lib/validation';
import { ruleExpression } from '@/lib/validation/describe';
import { useTemplates } from '@/services/hooks';
import { useDb } from '@/services/store';
import { testValuesFor } from './testData';
import { ConfirmDialog } from './ConfirmDialog';

const SEVERITIES: { v: Severity; l: string }[] = [
  { v: 'block', l: 'Bloklovchi' },
  { v: 'error', l: 'Xato' },
  { v: 'warning', l: 'Ogohlantirish' },
  { v: 'info', l: "Ma'lumot" },
];

const MANUAL_TYPES: RuleType[] = [
  'row_equals',
  'row_compare',
  'row_sum',
  'col_equals',
  'col_compare',
  'col_sum',
  'cross_table',
  'period_cumulative',
  'period_change',
  'period_unchanged',
  'conditional_required',
  'pair_compare',
  'value_type',
  'format',
];

export function RulesTab({
  template,
  onChange,
  readOnly,
  issues,
  focus,
}: {
  template: ReportTemplate;
  onChange: (t: ReportTemplate) => void;
  readOnly?: boolean;
  /** e'lon oldi tekshiruvi: qoida → muammolar («Buzuq» belgisi) */
  issues?: Map<string, PrecheckIssue[]>;
  /** e'lon oynasidagi havoladan o'tilganda — shu qoidani ko'rsatish */
  focus?: { id: string; nonce: number } | null;
}) {
  const settings = useDb((s) => s.settings);
  const [editing, setEditing] = useState<Rule | null>(null);
  const [removing, setRemoving] = useState<Rule | null>(null);
  const rules = useMemo(() => effectiveRules(template), [template]);
  const tableRef = useRef<HTMLTableSectionElement>(null);
  useEffect(() => {
    if (!focus) return;
    const el = tableRef.current?.querySelector<HTMLElement>(`[data-rule-id="${CSS.escape(focus.id)}"]`);
    el?.scrollIntoView({ block: 'center', behavior: 'smooth' });
  }, [focus]);

  const setAuto = (id: string, patch: { penalty?: number; severity?: Severity }) =>
    onChange({ ...template, autoRuleOverrides: { ...template.autoRuleOverrides, [id]: { ...template.autoRuleOverrides?.[id], ...patch } } });
  const setManual = (id: string, fn: (r: Rule) => Rule) => onChange({ ...template, rules: template.rules.map((r) => (r.id === id ? fn(r) : r)) });

  const all = [...rules, ...template.rules.filter((r) => r.enabled === false)];
  const autoCount = rules.filter((r) => r.auto).length;

  return (
    <div className="mx-auto max-w-[1400px] space-y-4">
      <section className="min-w-0 overflow-hidden rounded-2xl border bg-card shadow-[var(--shadow-card)]">
        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-3 border-b px-5 py-4">
          <div className="min-w-0 flex-1 basis-72">
            <h2 className="flex items-center gap-2 text-[16px] leading-6 font-semibold">
              Tekshiruv qoidalari
              <span className="inline-flex h-[22px] items-center rounded-full bg-secondary px-2 text-[12px] font-medium text-muted-foreground tabular">{all.length}</span>
            </h2>
            <p className="text-[13px] text-muted-foreground">
              Σ va «shundan» qoidalari daraxtdan avtomatik yaratiladi ({autoCount} ta) — ballini o&apos;zgartirish mumkin, o&apos;chirib bo&apos;lmaydi.
            </p>
          </div>
          {!readOnly && (
            <Button className="w-full sm:w-auto" onClick={() => setEditing({ id: nextId(template), type: 'row_equals', severity: 'error', message: '', columns: '*', enabled: true })}>
              <Plus /> Qoida qo&apos;shish
            </Button>
          )}
        </div>
        <div className="overflow-x-auto px-4 pt-4 pb-2">
          <table className="w-full min-w-[960px] border-separate border-spacing-0 text-[13px]">
            <thead>
              <tr className="[&>th]:h-10 [&>th]:border-y [&>th]:bg-secondary [&>th]:px-3 [&>th]:text-[13px] [&>th]:font-medium [&>th]:whitespace-nowrap [&>th]:text-muted-foreground [&>th:first-child]:rounded-l-[10px] [&>th:first-child]:border-l [&>th:last-child]:rounded-r-[10px] [&>th:last-child]:border-r">
                <th className="text-left">ID</th>
                <th className="text-left">Turi</th>
                <th className="text-left">Manzil / ifoda</th>
                <th className="text-left">Jiddiylik</th>
                <th className="text-right">Ball</th>
                <th className="text-left">Xabar</th>
                <th className="text-center">Yoqilgan</th>
                <th />
              </tr>
            </thead>
            <tbody ref={tableRef}>
              {rules.length === 0 && (
                <tr>
                  <td colSpan={8} className="px-3 py-10 text-center text-muted-foreground">
                    Qoidalar yo&apos;q
                  </td>
                </tr>
              )}
              {all.map((r) => {
                const manual = !r.auto;
                const pen = effectivePenalty(r, template, settings);
                const problems = issues?.get(r.id) ?? [];
                const broken = problems.some((i) => i.level === 'error') || (r.enabled === false && problems.some((i) => !i.key.endsWith(':msg')));
                const focused = focus?.id === r.id;
                return (
                  <tr
                    key={r.id}
                    data-rule-id={r.id}
                    className={cn(
                      'align-top transition-colors hover:[&>td]:bg-secondary/60 [&>td]:border-b [&>td]:px-3 [&>td]:py-3 [&:last-child>td]:border-b-0',
                      r.enabled === false && !broken && 'opacity-50',
                      focused && '[&>td]:bg-[var(--color-primary-soft)]',
                    )}
                  >
                    <td className="font-mono text-[12.5px] whitespace-nowrap">
                      <span className="font-medium">{r.id}</span>
                      {r.auto && <span className="mt-1 block w-fit rounded-full bg-[var(--tone-violet-bg)] px-1.5 py-px font-sans text-[10.5px] font-medium text-[var(--tone-violet-fg)]">avtomatik</span>}
                      {broken && (
                        <span
                          className="mt-1 flex w-fit items-center gap-1 rounded-full bg-[var(--tone-rose-bg)] px-1.5 py-px font-sans text-[10.5px] font-medium text-[var(--tone-rose-fg)]"
                          title={problems.map((i) => i.message).join('\n')}
                        >
                          <AlertCircle className="size-3" /> Buzuq
                        </span>
                      )}
                    </td>
                    <td className="whitespace-nowrap">{RULE_TYPE_LABELS[r.type]}</td>
                    <td className="max-w-72">
                      <code className="block rounded-[6px] bg-secondary px-2 py-1 font-mono text-[11.5px] leading-4 break-words text-foreground">{ruleExpression(r, template.code)}</code>
                    </td>
                    <td>
                      <Select
                        disabled={readOnly || r.type === 'required'}
                        value={r.severity}
                        onValueChange={(v) => (manual ? setManual(r.id, (x) => ({ ...x, severity: v as Severity })) : setAuto(r.id, { severity: v as Severity }))}
                      >
                        <SelectTrigger size="sm" className="w-36 text-[13px]">
                          <SeverityIcon severity={r.severity} />
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          {SEVERITIES.map((s) => (
                            <SelectItem key={s.v} value={s.v}>
                              {s.l}
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                    </td>
                    <td className="text-right">
                      <Input
                        disabled={readOnly || r.severity === 'block' || r.severity === 'info'}
                        type="number"
                        min={0}
                        className="ml-auto h-8 w-16 rounded-[8px] text-right text-[13px] tabular"
                        value={pen}
                        onChange={(e) => (manual ? setManual(r.id, (x) => ({ ...x, penalty: Number(e.target.value) })) : setAuto(r.id, { penalty: Number(e.target.value) }))}
                        aria-label="Ayiriladigan ball"
                      />
                    </td>
                    <td className="max-w-72 text-muted-foreground">
                      {r.message}
                      {problems.length > 0 && (
                        <ul className="mt-1.5 space-y-0.5 text-[12px] leading-4">
                          {problems.map((i) => (
                            <li key={i.key} className={i.level === 'error' ? 'text-[var(--tone-rose-fg)]' : 'text-[var(--tone-amber-fg)]'}>
                              {i.message.startsWith(`${r.id}: `) ? i.message.slice(r.id.length + 2) : i.message}
                            </li>
                          ))}
                        </ul>
                      )}
                    </td>
                    <td className="text-center">
                      <Switch disabled={readOnly || !manual} checked={r.enabled !== false} onCheckedChange={(v) => setManual(r.id, (x) => ({ ...x, enabled: v }))} aria-label="Yoqilgan" />
                    </td>
                    <td className="text-right whitespace-nowrap">
                      {manual && !readOnly && (
                        <span className="inline-flex gap-1">
                          <Button size="icon-sm" variant="ghost" onClick={() => setEditing(template.rules.find((x) => x.id === r.id) ?? r)} aria-label="Tahrirlash" title="Tahrirlash">
                            <Pencil />
                          </Button>
                          <Button
                            size="icon-sm"
                            variant="ghost"
                            className="hover:bg-[var(--tone-rose-bg)] hover:text-[var(--tone-rose-fg)]"
                            onClick={() => setRemoving(template.rules.find((x) => x.id === r.id) ?? r)}
                            aria-label="O'chirish"
                            title="O'chirish"
                          >
                            <Trash2 />
                          </Button>
                        </span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
      <ConfirmDialog
        open={removing !== null}
        onOpenChange={(o) => !o && setRemoving(null)}
        title={`${removing?.id ?? ''} qoidasi o'chirilsinmi?`}
        description={removing ? `${RULE_TYPE_LABELS[removing.type]}: ${removing.message || ruleExpression(removing, template.code)}. Saqlashdan oldin «Ortga» (Ctrl+Z) bilan qaytarish mumkin.` : undefined}
        confirmLabel="O'chirish"
        destructive
        onConfirm={() => removing && onChange({ ...template, rules: template.rules.filter((x) => x.id !== removing.id) })}
      />
      {editing && (
        <RuleBuilder
          template={template}
          initial={editing}
          onClose={() => setEditing(null)}
          onSave={(rule) => {
            const exists = template.rules.some((r) => r.id === editing.id);
            onChange({ ...template, rules: exists ? template.rules.map((r) => (r.id === editing.id ? rule : r)) : [...template.rules, rule] });
            setEditing(null);
          }}
        />
      )}
    </div>
  );
}

function nextId(t: ReportTemplate) {
  let n = t.rules.length + 1;
  const ids = new Set(t.rules.map((r) => r.id));
  while (ids.has(`${t.code}-R${String(n).padStart(2, '0')}`)) n++;
  return `${t.code}-R${String(n).padStart(2, '0')}`;
}

type Field = 'left' | 'right' | 'target' | 'of' | 'columns' | 'rows' | 'cell' | 'then';

const FIELDS: Partial<Record<RuleType, { field: Field; label: string; pick: 'row' | 'col' | 'ref' | 'rows' | 'cols' | 'expr' }[]>> = {
  row_equals: [
    { field: 'left', label: 'Chap qator', pick: 'row' },
    { field: 'right', label: "O'ng qator", pick: 'row' },
    { field: 'columns', label: 'Ustunlar (* — barchasi)', pick: 'cols' },
  ],
  row_compare: [
    { field: 'left', label: 'Chap qator', pick: 'row' },
    { field: 'right', label: "O'ng qator", pick: 'row' },
    { field: 'columns', label: 'Ustunlar', pick: 'cols' },
  ],
  row_sum: [
    { field: 'target', label: 'Jami qator', pick: 'row' },
    { field: 'of', label: "Qo'shiluvchi qatorlar", pick: 'rows' },
    { field: 'columns', label: 'Ustunlar', pick: 'cols' },
  ],
  col_equals: [
    { field: 'left', label: 'Chap ustun', pick: 'col' },
    { field: 'right', label: "O'ng ustun", pick: 'col' },
    { field: 'rows', label: 'Qatorlar (* — barchasi)', pick: 'rows' },
  ],
  col_compare: [
    { field: 'left', label: 'Chap ustun / ifoda', pick: 'col' },
    { field: 'right', label: "O'ng ustun / ifoda (masalan plan * 3)", pick: 'col' },
    { field: 'rows', label: 'Qatorlar', pick: 'rows' },
  ],
  col_sum: [
    { field: 'target', label: 'Jami ustun', pick: 'col' },
    { field: 'of', label: "Qo'shiluvchi ustunlar (guruh.* mumkin)", pick: 'cols' },
    { field: 'rows', label: 'Qatorlar', pick: 'rows' },
  ],
  cross_table: [
    { field: 'left', label: 'Chap katak (shablon:qator/ustun)', pick: 'ref' },
    { field: 'right', label: "O'ng katak", pick: 'ref' },
  ],
  period_change: [{ field: 'cell', label: 'Katak (* — barcha qatorlar)', pick: 'ref' }],
  period_unchanged: [{ field: 'cell', label: 'Katak', pick: 'ref' }],
  conditional_required: [{ field: 'then', label: "Majburiy ustun (a|b — biri yetarli)", pick: 'col' }],
  pair_compare: [{ field: 'rows', label: 'Juftlik qatorlari', pick: 'rows' }],
  value_type: [
    { field: 'columns', label: 'Ustunlar', pick: 'cols' },
    { field: 'rows', label: 'Qatorlar', pick: 'rows' },
  ],
  format: [{ field: 'columns', label: 'Ustunlar', pick: 'cols' }],
};

const HAS_OP: RuleType[] = ['row_compare', 'col_compare', 'cross_table'];

function RuleBuilder({ template, initial, onClose, onSave }: { template: ReportTemplate; initial: Rule; onClose: () => void; onSave: (r: Rule) => void }) {
  const templates = useTemplates();
  const [r, setR] = useState<Rule>(structuredClone(initial));
  // faol maydon — tanlangan qoida turining birinchi maydoni (jadvaldan bosish shu maydonga yoziladi)
  const [active, setActive] = useState<Field | null>(FIELDS[initial.type]?.[0]?.field ?? null);
  const [pickTemplateId, setPickTemplateId] = useState(template.id);
  const pickTemplate = pickTemplateId === template.id ? template : templates.find((t) => t.id === pickTemplateId) ?? template;
  const pickModel = useMemo(() => getModel(pickTemplate), [pickTemplate]);
  const fields = FIELDS[r.type] ?? [];
  const set = (patch: Partial<Rule>) => setR((x) => ({ ...x, ...patch }));

  const str = (v: unknown) => (Array.isArray(v) ? v.join(', ') : v === undefined ? '' : String(v));
  const parseList = (s: string): string | string[] => {
    const parts = s.split(',').map((x) => x.trim()).filter(Boolean);
    return parts.length === 1 && parts[0] === '*' ? '*' : parts;
  };

  const onCell = (row: string, col: string) => {
    if (!active) return;
    const f = fields.find((x) => x.field === active);
    if (!f) return;
    const ref = `${pickTemplate.code}:${row}/${col}`;
    const toggle = (cur: unknown, v: string) => {
      const arr = Array.isArray(cur) ? cur : cur && cur !== '*' ? [String(cur)] : [];
      return arr.includes(v) ? arr.filter((x) => x !== v) : [...arr, v];
    };
    if (f.pick === 'row') set({ [active]: row } as Partial<Rule>);
    else if (f.pick === 'col' || f.pick === 'expr') set({ [active]: col } as Partial<Rule>);
    else if (f.pick === 'ref') set({ [active]: active === 'cell' && r.cell?.includes('*') ? `${pickTemplate.code}:*/${col}` : ref } as Partial<Rule>);
    else if (f.pick === 'rows') set({ [active]: toggle(r[active as 'rows'], row) } as Partial<Rule>);
    else if (f.pick === 'cols') set({ [active]: toggle(r[active as 'columns'], col) } as Partial<Rule>);
  };

  const test = useMemo(() => {
    try {
      const tv = testValuesFor(template);
      const t2: ReportTemplate = { ...template, rules: [r] };
      const f = validate({ current: { template: t2, values: tv.values, dynamicRows: tv.dynamicRows }, settings: useDb.getState().settings }).findings.filter((x) => x.ruleId === r.id);
      return { count: f.length, sample: f.slice(0, 3).map((x) => x.where) };
    } catch {
      return null;
    }
  }, [r, template]);

  const valid = Boolean(r.message.trim()) && fields.every((f) => {
    const v = r[f.field as keyof Rule];
    return f.field === 'rows' || f.field === 'columns' ? true : Boolean(v && (!Array.isArray(v) || v.length));
  }) && (r.type !== 'conditional_required' || Boolean(r.if));

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="flex max-h-[92vh] max-w-[calc(100%-1.5rem)] flex-col gap-0 overflow-hidden p-0 sm:max-w-6xl">
        <DialogHeader className="border-b px-6 py-5 pr-16">
          <DialogTitle>Qoida: {r.id}</DialogTitle>
          <DialogDescription>Turini tanlang, operandlarni o&apos;ngdagi jadvaldan bosib belgilang — natija sinov ma&apos;lumotida darhol tekshiriladi.</DialogDescription>
        </DialogHeader>
        <div className="grid min-h-0 flex-1 gap-5 overflow-y-auto p-6 lg:grid-cols-[360px_minmax(0,1fr)]">
          <div className="space-y-4">
            <div className="space-y-1.5">
              <StepLabel n={1}>Turi</StepLabel>
              <Select value={r.type} onValueChange={(v) => {
                setActive(FIELDS[v as RuleType]?.[0]?.field ?? null);
                // boshqa shablon faqat cross_table uchun — tur almashsa o'z shabloniga qaytadi
                if (v !== 'cross_table') setPickTemplateId(template.id);
                setR({ id: r.id, type: v as RuleType, severity: r.severity, penalty: r.penalty, message: r.message, enabled: true, columns: v.startsWith('row') ? '*' : undefined, rows: v.startsWith('col') ? '*' : undefined, op: v === 'pair_compare' ? 'a<=b' : HAS_OP.includes(v as RuleType) ? '==' : undefined, format: v === 'format' ? 'url' : undefined, integer: v === 'value_type' ? true : undefined, maxChange: v === 'period_change' ? 0.1 : undefined });
              }}>
                <SelectTrigger className="w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {MANUAL_TYPES.map((t) => (
                    <SelectItem key={t} value={t}>
                      {RULE_TYPE_LABELS[t]}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            {fields.length > 0 && (
              <div className="space-y-0.5">
                <StepLabel n={2}>Operandlar</StepLabel>
                <p className="pl-7 text-[12px] text-muted-foreground">Maydonni tanlab, o&apos;ngdagi jadvaldan katakni bosing</p>
              </div>
            )}
            {fields.map((f) => (
              <div key={f.field} className="space-y-1.5 pl-7">
                <Label className="text-[13px] font-medium">{f.label}</Label>
                <div className="flex gap-1.5">
                  <Input
                    className={cn('font-mono text-[13px]', active === f.field && 'border-[var(--color-primary-hex)] ring-3 ring-[var(--color-primary-hex)]/15')}
                    value={str(r[f.field as keyof Rule])}
                    onFocus={() => setActive(f.field)}
                    onChange={(e) => {
                      const v = e.target.value;
                      set({ [f.field]: f.pick === 'rows' || f.pick === 'cols' ? parseList(v) : v } as Partial<Rule>);
                    }}
                  />
                  <Button size="icon" variant={active === f.field ? 'default' : 'outline'} onClick={() => setActive(f.field)} title="Grid'dan tanlash" aria-label="Jadvaldan tanlash">
                    <Crosshair />
                  </Button>
                </div>
              </div>
            ))}
            {r.type === 'conditional_required' && (
              <div className="space-y-1.5 pl-7">
                <Label className="text-[13px] font-medium">Shart (masalan posts &gt; 0 || subs &gt; 0)</Label>
                <Input className="font-mono text-[13px]" value={r.if ?? ''} onChange={(e) => set({ if: e.target.value })} />
              </div>
            )}
            {r.type === 'period_change' && (
              <div className="space-y-1.5 pl-7">
                <Label className="text-[13px] font-medium">Ruxsat etilgan o&apos;zgarish (%)</Label>
                <Input type="number" value={Math.round((r.maxChange ?? 0.1) * 100)} onChange={(e) => set({ maxChange: Number(e.target.value) / 100 })} />
              </div>
            )}
            {r.type === 'format' && (
              <Select value={r.format ?? 'url'} onValueChange={(v) => set({ format: v as Rule['format'] })}>
                <SelectTrigger className="ml-7 w-[calc(100%-1.75rem)]">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="url">URL (https://…)</SelectItem>
                  <SelectItem value="no_composite">Bitta katakda ikki qiymat taqiqlanadi</SelectItem>
                  <SelectItem value="email">E-mail</SelectItem>
                </SelectContent>
              </Select>
            )}
            {HAS_OP.includes(r.type) && (
              <div className="space-y-1.5">
                <StepLabel n={3}>Operator</StepLabel>
                <Select value={(r.op as string) ?? '=='} onValueChange={(v) => set({ op: v as CompareOp })}>
                  <SelectTrigger className="w-full">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {['==', '!=', '<=', '>=', '<', '>'].map((o) => (
                      <SelectItem key={o} value={o}>
                        {o}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            )}
            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1.5">
                <StepLabel n={4}>Jiddiylik</StepLabel>
                <Select value={r.severity} onValueChange={(v) => set({ severity: v as Severity })}>
                  <SelectTrigger className="w-full">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {SEVERITIES.map((s) => (
                      <SelectItem key={s.v} value={s.v}>
                        {s.l}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1.5">
                <StepLabel n={5}>Ball</StepLabel>
                <Input type="number" min={0} disabled={r.severity === 'block' || r.severity === 'info'} value={r.penalty ?? ''} placeholder="standart" onChange={(e) => set({ penalty: e.target.value === '' ? undefined : Number(e.target.value) })} />
              </div>
            </div>
            <div className="space-y-1.5">
              <StepLabel n={6}>AKM ko&apos;radigan xabar</StepLabel>
              <Input value={r.message} onChange={(e) => set({ message: e.target.value })} placeholder="Masalan: Jadval-9 dagi kitob fondi Jadval-1 ga mos emas" />
            </div>
          </div>
          <div className="min-w-0 space-y-2.5 rounded-xl border bg-[var(--color-subtle)] p-3">
            {fields.some((f) => f.pick === 'ref') && (
              <Select value={pickTemplateId} onValueChange={setPickTemplateId}>
                <SelectTrigger className="w-full sm:w-72">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {templates
                    .filter((t) => t.status !== 'archived' && t.rows.length)
                    .map((t) => (
                      <SelectItem key={t.id} value={t.id}>
                        {t.code}. {t.title}
                      </SelectItem>
                    ))}
                </SelectContent>
              </Select>
            )}
            <div className="flex items-center gap-2 text-[12.5px] text-muted-foreground">
              <Crosshair className="size-3.5 shrink-0 text-[var(--color-primary-hex)]" />
              {active ? (
                <span>
                  Faol maydon: <b className="font-medium text-foreground">«{fields.find((f) => f.field === active)?.label ?? active}»</b> — katakni bosing
                </span>
              ) : (
                'Maydonni tanlang'
              )}
            </div>
            <ReportGrid
              template={pickTemplate}
              model={pickModel}
              values={{}}
              resolved={prepare({ template: pickTemplate, values: {} }).grid.values}
              findings={[]}
              readOnly
              maxHeight="48vh"
              onCellClick={(row, col) => onCell(row, col)}
            />
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 border-t bg-[var(--color-subtle)] px-6 py-3">
          <code className="min-w-0 font-mono text-[12.5px] break-all text-foreground">{ruleExpression(r, template.code)}</code>
          {test && (
            <span className={cn('inline-flex h-[22px] items-center rounded-full px-2 text-[12px] font-medium', test.count ? 'bg-[var(--tone-amber-bg)] text-[var(--tone-amber-fg)]' : 'bg-[var(--tone-green-bg)] text-[var(--tone-green-fg)]')}>
              Sinov: {test.count ? `${test.count} ta topilma (${test.sample.join(', ')})` : 'topilma yo\'q'}
            </span>
          )}
        </div>
        <DialogFooter className="mx-0 mb-0">
          <Button variant="outline" onClick={onClose}>
            Bekor qilish
          </Button>
          <Button disabled={!valid} onClick={() => onSave(r)}>
            Saqlash
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

/** Qoida quruvchi bosqichi: raqamli doira + yorliq (Trendora stepper uslubi) */
function StepLabel({ n, children }: { n: number; children: React.ReactNode }) {
  return (
    <div className="flex items-center gap-2 text-[13px] font-medium text-foreground">
      <span className="flex size-5 shrink-0 items-center justify-center rounded-full bg-primary text-[11px] font-semibold text-white tabular">{n}</span>
      {children}
    </div>
  );
}
