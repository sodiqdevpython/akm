'use client';

import { useMemo, useState } from 'react';
import Link from 'next/link';
import { AlertCircle, AlertTriangle, ArrowUpRight, Lock, Megaphone, RotateCcw } from 'lucide-react';
import { toast } from 'sonner';
import { cn } from '@/lib/utils';
import type { OrgLevel, ReportTemplate, Severity, ValueGrid } from '@/types';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Checkbox } from '@/components/ui/checkbox';
import { Textarea } from '@/components/ui/textarea';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { ReportGrid, type CellPatch } from '@/components/grid/ReportGrid';
import { FindingsPanel } from '@/components/validation/FindingsPanel';
import { ScoreChip } from '@/components/validation/ScoreGauge';
import { SeverityBadge } from '@/components/common/badges';
import { getModel, prepare, validate, buildLeafColumns, flattenRows, type PrecheckIssue, type PrecheckTarget } from '@/lib/validation';
import { templateScore } from '@/lib/scoring';
import { useDb } from '@/services/store';
import { useTemplates } from '@/services/hooks';
import { familyEverPublished, templateCodeProblem } from '@/services/api';
import { templateWeight } from '@/services/scoringConfig';
import { testValuesFor } from './testData';
import { renameTemplateCode } from '@/lib/templates/refactor';

/* ───────── Ball va umumiy sozlamalar ───────── */

function CodeField({ code, disabled, check, onCommit, onError }: { code: string; disabled?: boolean; check: (code: string) => string | null; onCommit: (code: string) => void; onError: (e: string | null) => void }) {
  const [v, setV] = useState(code);
  const [error, setError] = useState(false);
  return (
    <Input
      disabled={disabled}
      className="font-mono"
      value={v}
      aria-invalid={error}
      onChange={(e) => {
        setV(e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, ''));
        setError(false);
        onError(null);
      }}
      onKeyDown={(e) => e.key === 'Enter' && (e.target as HTMLInputElement).blur()}
      onBlur={() => {
        if (v === code) return;
        const problem = check(v);
        if (problem) {
          setError(true);
          onError(problem);
          setV(code);
          return;
        }
        onError(null);
        onCommit(v);
      }}
    />
  );
}

export function ScoringTab({ template, onChange, readOnly }: { template: ReportTemplate; onChange: (t: ReportTemplate) => void; readOnly?: boolean }) {
  const settings = useDb((s) => s.settings);
  const templates = useTemplates();
  const set = (patch: Partial<ReportTemplate>) => onChange({ ...template, ...patch });
  // kod hisobot identifikatorlari va havolalarga kiradi — oila bir marta e'lon qilingach qotadi
  const codeLocked = familyEverPublished(template.familyId, templates);
  const weight = templateWeight(settings, template.code);
  const weightSet = settings.templateWeights[template.code] !== undefined;
  const [codeError, setCodeError] = useState<string | null>(null);
  return (
    <div className="mx-auto grid max-w-[1400px] items-start gap-4 lg:grid-cols-2">
      <Card title="Umumiy ma'lumot" description="Kod, nom, tur va kimlar to'ldirishi">
        <div className="grid grid-cols-[100px_minmax(0,1fr)] gap-3">
          <div className="space-y-1.5">
            <Label className={LBL}>
              Kod {codeLocked && <Lock className="size-3 text-muted-foreground" aria-hidden />}
            </Label>
            <CodeField
              key={template.code}
              disabled={readOnly || codeLocked}
              code={template.code}
              check={(code) => templateCodeProblem(code, template.familyId, templates)}
              onCommit={(code) => onChange(renameTemplateCode(template, code))}
              onError={setCodeError}
            />
          </div>
          <div className="space-y-1.5">
            <Label className={LBL}>Nomi</Label>
            <Input disabled={readOnly} value={template.title} onChange={(e) => set({ title: e.target.value })} aria-invalid={!template.title.trim()} />
          </div>
          {codeError && <p className="col-span-2 -mt-1 text-[12px] leading-4 text-[var(--tone-rose-fg)]">{codeError}</p>}
          {codeLocked && !readOnly && (
            <p className="col-span-2 -mt-1 text-[12px] leading-4 text-muted-foreground">
              Kod o&apos;zgarmaydi: shakl e&apos;lon qilingan — hisobotlar, boshqa shakllardagi havolalar va vaznlar shu kodga bog&apos;langan. Boshqa kod kerak bo&apos;lsa — katalogdan nusxa oling.
            </p>
          )}
        </div>
        <div className="space-y-1.5">
          <Label className={LBL}>Tavsif</Label>
          <Textarea disabled={readOnly} value={template.description ?? ''} onChange={(e) => set({ description: e.target.value })} className="min-h-20 text-sm" placeholder="Shakl nima uchun va qanday to'ldiriladi — katalog kartasida ko'rinadi" />
        </div>
        <div className="grid gap-3 sm:grid-cols-3">
          <div className="space-y-1.5">
            <Label className={LBL}>Turi</Label>
            <Select disabled={readOnly} value={template.kind} onValueChange={(v) => set({ kind: v as ReportTemplate['kind'] })}>
              <SelectTrigger className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="matrix">Matritsa</SelectItem>
                <SelectItem value="single_row">Bir qatorli</SelectItem>
                <SelectItem value="dynamic_list">Dinamik ro&apos;yxat</SelectItem>
                <SelectItem value="plan_fact">Reja–fakt</SelectItem>
                <SelectItem value="form">Forma (anketa)</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-1.5">
            <Label className={LBL}>Davriylik</Label>
            <Select disabled={readOnly} value={template.periodicity} onValueChange={(v) => set({ periodicity: v as ReportTemplate['periodicity'] })}>
              <SelectTrigger className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="quarter">Choraklik</SelectItem>
                <SelectItem value="half_year">Yarim yillik</SelectItem>
                <SelectItem value="year">Yillik</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-1.5">
            <Label className={LBL}>Umumiy birlik</Label>
            <Input disabled={readOnly} value={template.unit ?? ''} onChange={(e) => set({ unit: e.target.value || undefined })} />
          </div>
        </div>
        <div className="space-y-1.5">
          <Label className={LBL}>Kimlar to&apos;ldiradi</Label>
          <div className="grid gap-2 sm:grid-cols-2">
            {(['region', 'district'] as OrgLevel[]).map((l) => (
              <label key={l} className="flex h-10 cursor-pointer items-center gap-2.5 rounded-[10px] border px-3 text-sm has-data-[state=checked]:border-[var(--color-primary-ghost)] has-data-[state=checked]:bg-[var(--color-primary-soft)]">
                <Checkbox disabled={readOnly} checked={template.appliesTo.includes(l)} onCheckedChange={(v) => set({ appliesTo: v ? [...template.appliesTo, l] : template.appliesTo.filter((x) => x !== l) })} />
                {l === 'region' ? 'Viloyat AKM' : 'Tuman (shahar) AKM'}
              </label>
            ))}
          </div>
          {!template.appliesTo.length && (
            <p className="flex items-center gap-1.5 text-[12.5px] text-[var(--tone-rose-fg)]">
              <AlertCircle className="size-3.5" /> Hech kim tanlanmagan — shakl hech bir tashkilotga yuborilmaydi (e&apos;lon qilib bo&apos;lmaydi).
            </p>
          )}
        </div>
      </Card>
      <Card title="Ball" description="Vazn va jiddiylik bo'yicha ayirmalar">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-[10px] border bg-[var(--color-subtle)] px-3.5 py-3">
          <div className="min-w-0 flex-1 basis-56">
            <div className="text-[13px] font-medium">Hisobot yuborishdagi vazni</div>
            <p className="text-[12.5px] leading-4 text-muted-foreground">
              Yagona manba — «Qoidalar va ball» sozlamalari{weightSet ? '' : ' (bu kod uchun belgilanmagan — standart qiymat)'}. Shakl bali {settings.base} dan hisoblanadi.
            </p>
          </div>
          <span className="font-mono text-[20px] leading-none font-semibold tabular" aria-label="Vazn">
            {weight}
          </span>
          <Button asChild size="sm" variant="outline">
            <Link href="/manager/settings?tab=weights">
              Sozlamalar <ArrowUpRight />
            </Link>
          </Button>
        </div>
        <div className="space-y-1.5">
          <Label className={LBL}>Jiddiylik bo&apos;yicha standart ayirmalar</Label>
          <p className="text-[12.5px] text-muted-foreground">Bo&apos;sh qoldirilsa — umumiy sozlamadan meros olinadi.</p>
          <div className="divide-y rounded-[10px] border">
            {(['error', 'warning'] as Severity[]).map((s) => (
              <label key={s} className="flex items-center justify-between gap-3 px-3 py-2.5 text-sm">
                <SeverityBadge severity={s} />
                <Input
                  disabled={readOnly}
                  type="number"
                  min={0}
                  className="h-9 w-24 text-right tabular"
                  placeholder={String(settings.severity[s].penalty)}
                  value={template.scoring.severityPenalty?.[s] ?? ''}
                  onChange={(e) => set({ scoring: { ...template.scoring, severityPenalty: { ...template.scoring.severityPenalty, [s]: e.target.value === '' ? undefined : Number(e.target.value) } } })}
                />
              </label>
            ))}
          </div>
          <div className="text-[12.5px] text-muted-foreground">
            Bloklovchi xato — ball ayirilmaydi (hisobot yuborilmaydi). Ma&apos;lumot — ball ayirilmaydi. Bir qoida bo&apos;yicha maksimum: <b className="font-medium text-foreground tabular">{settings.perRuleCap}</b>.
          </div>
        </div>
      </Card>
    </div>
  );
}

const LBL = 'text-[13px] font-medium';

/** Trendora vidjet kartasi: sarlavha qatori (pastki chiziq) + tana */
function Card({ title, description, children }: { title: string; description?: string; children: React.ReactNode }) {
  return (
    <section className="min-w-0 rounded-2xl border bg-card shadow-[var(--shadow-card)]">
      <div className="border-b px-5 py-4">
        <h3 className="text-[16px] leading-6 font-semibold">{title}</h3>
        {description && <p className="text-[13px] text-muted-foreground">{description}</p>}
      </div>
      <div className="space-y-4 p-5">{children}</div>
    </section>
  );
}

/* ───────── Sinov: namunaviy ma'lumot bilan ishga tushirish ───────── */

export function TestTab({ template, blank }: { template: ReportTemplate; blank?: boolean }) {
  const settings = useDb((s) => s.settings);
  const initial = useMemo(() => (blank ? { values: {} as ValueGrid, source: 'blank' as const, dynamicRows: undefined } : testValuesFor(template)), [template, blank]);
  const [values, setValues] = useState<ValueGrid>(initial.values);
  const [base, setBase] = useState(initial);
  if (base !== initial) {
    setBase(initial);
    setValues(initial.values);
  }
  const model = useMemo(() => getModel(template, initial.dynamicRows), [template, initial.dynamicRows]);
  const data = useMemo(() => prepare({ template, values, dynamicRows: initial.dynamicRows }), [template, values, initial.dynamicRows]);
  const findings = useMemo(() => validate({ current: { template, values, dynamicRows: initial.dynamicRows }, settings }).findings, [template, values, settings, initial.dynamicRows]);
  const score = templateScore(findings, settings);
  const [focus, setFocus] = useState<{ row: string; col: string; nonce: number } | null>(null);
  const change = (patches: CellPatch[]) =>
    setValues((v) => {
      const n = structuredClone(v);
      for (const p of patches) (n[p.row] ??= {})[p.col] = p.value;
      return n;
    });
  return (
    <div className="flex min-h-0 flex-col overflow-hidden rounded-2xl border bg-card shadow-[var(--shadow-card)] lg:h-full">
      <div className="flex min-h-[56px] flex-wrap items-center gap-2 border-b px-4 py-2.5 text-[13px]">
        <span className="min-w-0 text-muted-foreground">
          {blank
            ? 'AKM ko\'zi bilan: bo\'sh shakl, tahrir mahalliy (saqlanmaydi)'
            : initial.source === 'seed'
              ? "Namuna: Nodirabegim AKM (seed) — 2026-yil 1-yarim yillik"
              : "Namuna: sintetik qiymatlar (daraxt yig'indilari saqlangan)"}
        </span>
        <Button size="sm" variant="outline" onClick={() => setValues(initial.values)}>
          <RotateCcw /> Qayta tiklash
        </Button>
        <div className="ml-auto flex items-center gap-2">
          {(['block', 'error', 'warning'] as const).map((s) => {
            const n = findings.filter((f) => f.severity === s).length;
            return n ? <SeverityBadge key={s} severity={s} count={n} /> : null;
          })}
          <ScoreChip score={score.total} breakdown={score} />
        </div>
      </div>
      <div className="flex min-h-0 flex-1 flex-col lg:flex-row">
        <div className="min-w-0 flex-1 p-3">
          <ReportGrid template={template} model={model} values={values} resolved={data.grid.values} findings={findings} onChange={change} focus={focus} maxHeight="calc(100vh - 340px)" />
        </div>
        <aside className="max-h-[60vh] shrink-0 overflow-y-auto border-t lg:max-h-none lg:w-80 lg:border-t-0 lg:border-l">
          <div className="sticky top-0 z-10 border-b bg-card px-4 py-3 text-[14px] font-semibold">Qaysi qoidalar ishladi</div>
          <FindingsPanel
            findings={findings}
            model={model}
            justifications={[]}
            mode="readonly"
            onGoTo={(f) => {
              const [row, col] = f.where.split('/');
              setFocus({ row, col: col ?? model.leafColumns[0]?.path, nonce: Date.now() });
            }}
          />
        </aside>
      </div>
    </div>
  );
}

/* ───────── E'lon qilish: nima o'zgargani (diff) ───────── */

const TAB_LABEL: Record<PrecheckTarget['tab'], string> = { structure: 'Tuzilma', rules: 'Qoidalar', scoring: 'Umumiy' };

export function PublishDialog({
  template,
  issues,
  onClose,
  onConfirm,
  onJump,
}: {
  template: ReportTemplate;
  /** e'lon oldi tekshiruvi natijasi (lib/validation/precheck) */
  issues: PrecheckIssue[];
  onClose: () => void;
  onConfirm: () => Promise<void>;
  onJump: (target: PrecheckTarget) => void;
}) {
  const templates = useTemplates();
  const prev = templates.filter((t) => t.familyId === template.familyId && t.id !== template.id && t.status !== 'draft').sort((a, b) => b.version - a.version)[0];
  const current = templates.find((t) => t.familyId === template.familyId && t.status === 'published' && t.id !== template.id);
  const outdated = current && current.version > template.version;
  const [busy, setBusy] = useState(false);
  const errors = issues.filter((i) => i.level === 'error');
  const warnings = issues.filter((i) => i.level === 'warning');
  const blocked = errors.length > 0 || Boolean(outdated);
  const diff = useMemo(() => {
    const rowsA = new Map(prev ? flattenRows(prev.rows).map((r) => [r.code, r.node.label]) : []);
    const rowsB = new Map(flattenRows(template.rows).map((r) => [r.code, r.node.label]));
    const colsA = new Map(prev ? buildLeafColumns(prev.columns).map((c) => [c.path, c.labels.join(' › ')]) : []);
    const colsB = new Map(buildLeafColumns(template.columns).map((c) => [c.path, c.labels.join(' › ')]));
    const rulesA = new Map((prev?.rules ?? []).map((r) => [r.id, JSON.stringify(r)]));
    const rulesB = new Map(template.rules.map((r) => [r.id, JSON.stringify(r)]));
    const lines: { kind: '+' | '-' | '~'; text: string }[] = [];
    for (const [k, v] of rowsB) if (!rowsA.has(k)) lines.push({ kind: '+', text: `Qator ${k}. ${v}` });
    for (const [k, v] of rowsA) if (!rowsB.has(k)) lines.push({ kind: '-', text: `Qator ${k}. ${v}` });
    for (const [k, v] of rowsB) if (rowsA.has(k) && rowsA.get(k) !== v) lines.push({ kind: '~', text: `Qator ${k}: «${rowsA.get(k)}» → «${v}»` });
    for (const [k, v] of colsB) if (!colsA.has(k)) lines.push({ kind: '+', text: `Ustun ${k} (${v})` });
    for (const [k, v] of colsA) if (!colsB.has(k)) lines.push({ kind: '-', text: `Ustun ${k} (${v})` });
    for (const [k] of rulesB) if (!rulesA.has(k)) lines.push({ kind: '+', text: `Qoida ${k}` });
    for (const [k] of rulesA) if (!rulesB.has(k)) lines.push({ kind: '-', text: `Qoida ${k}` });
    for (const [k, v] of rulesB) if (rulesA.has(k) && rulesA.get(k) !== v) lines.push({ kind: '~', text: `Qoida ${k} o'zgargan` });
    if (prev && JSON.stringify(prev.disabledCells ?? []) !== JSON.stringify(template.disabledCells ?? [])) lines.push({ kind: '~', text: `Yopiq kataklar: ${(prev.disabledCells ?? []).length} → ${(template.disabledCells ?? []).length}` });
    if (prev && JSON.stringify(prev.scoring.severityPenalty ?? {}) !== JSON.stringify(template.scoring.severityPenalty ?? {})) lines.push({ kind: '~', text: 'Jiddiylik ayirmalari' });
    if (prev && JSON.stringify([...prev.appliesTo].sort()) !== JSON.stringify([...template.appliesTo].sort())) lines.push({ kind: '~', text: "Kimlar to'ldiradi" });
    return lines;
  }, [prev, template]);
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>
            {template.code} v{template.version} ni e&apos;lon qilish
          </DialogTitle>
          <DialogDescription>
            {prev ? `v${prev.version} bilan solishtirganda o'zgarishlar. E'lon qilingan versiya o'zgarmaydi; oldingi versiya arxivga o'tadi (unga bog'langan hisobot yuborishlar saqlanadi).` : "Birinchi versiya. E'lon qilingandan keyin tahrir faqat yangi versiyada."}
          </DialogDescription>
        </DialogHeader>
        {outdated && (
          <div className="flex gap-2 rounded-xl bg-[var(--tone-rose-bg)] px-3 py-2.5 text-[13px] text-[var(--tone-rose-fg)]">
            <AlertCircle className="mt-0.5 size-4 shrink-0" />
            <span>
              Amalda v{current!.version} e&apos;lon qilingan — eskiroq v{template.version} ni e&apos;lon qilib bo&apos;lmaydi. Yangi versiyani v{current!.version} dan yarating.
            </span>
          </div>
        )}
        {(errors.length > 0 || warnings.length > 0) && (
          <div className="space-y-2">
            {errors.length > 0 && (
              <p className="flex items-center gap-1.5 text-[13px] font-medium text-[var(--tone-rose-fg)]">
                <AlertCircle className="size-4" /> {errors.length} ta xato tuzatilmaguncha e&apos;lon qilib bo&apos;lmaydi
              </p>
            )}
            <ul className="max-h-56 divide-y overflow-y-auto rounded-xl border text-[13px]">
              {[...errors, ...warnings].map((i) => (
                <li key={i.key}>
                  <button
                    type="button"
                    onClick={() => onJump(i.target)}
                    className="flex w-full items-start gap-2 px-3 py-2 text-left transition-colors hover:bg-secondary"
                    title="Muammo joyiga o'tish"
                  >
                    {i.level === 'error' ? <AlertCircle className="mt-0.5 size-3.5 shrink-0 text-[var(--tone-rose-fg)]" /> : <AlertTriangle className="mt-0.5 size-3.5 shrink-0 text-[var(--tone-amber-fg)]" />}
                    <span className="min-w-0 flex-1 break-words">{i.message}</span>
                    <span className="inline-flex shrink-0 items-center gap-0.5 text-[12px] font-medium text-[var(--color-primary-hex)]">
                      {TAB_LABEL[i.target.tab]} <ArrowUpRight className="size-3" />
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
        {diff.length > 0 && (
          <div className="flex flex-wrap gap-1.5 text-[12px] font-medium">
            <span className="inline-flex h-[22px] items-center rounded-full bg-[var(--tone-green-bg)] px-2 text-[var(--tone-green-fg)] tabular">+{diff.filter((d) => d.kind === '+').length} qo&apos;shilgan</span>
            <span className="inline-flex h-[22px] items-center rounded-full bg-[var(--tone-rose-bg)] px-2 text-[var(--tone-rose-fg)] tabular">−{diff.filter((d) => d.kind === '-').length} olib tashlangan</span>
            <span className="inline-flex h-[22px] items-center rounded-full bg-[var(--tone-amber-bg)] px-2 text-[var(--tone-amber-fg)] tabular">~{diff.filter((d) => d.kind === '~').length} o&apos;zgargan</span>
          </div>
        )}
        <ul className="max-h-72 divide-y overflow-y-auto rounded-xl border font-mono text-[12px]">
          {diff.length === 0 && <li className="px-3 py-3 font-sans text-[13px] text-muted-foreground">O&apos;zgarish yo&apos;q</li>}
          {diff.map((d, i) => (
            <li key={i} className={cn('flex gap-2 px-3 py-1.5', d.kind === '+' ? 'text-[var(--tone-green-fg)]' : d.kind === '-' ? 'text-[var(--tone-rose-fg)]' : 'text-[var(--tone-amber-fg)]')}>
              <span className="w-3 shrink-0 font-semibold">{d.kind === '-' ? '−' : d.kind}</span>
              <span className="min-w-0 break-words">{d.text}</span>
            </li>
          ))}
        </ul>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Bekor qilish
          </Button>
          <Button
            disabled={busy || blocked}
            title={blocked ? "Avval xatolarni tuzating" : undefined}
            onClick={async () => {
              setBusy(true);
              try {
                await onConfirm();
              } catch (e) {
                toast.error((e as Error).message);
              } finally {
                setBusy(false);
              }
            }}
          >
            <Megaphone /> E&apos;lon qilish
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
