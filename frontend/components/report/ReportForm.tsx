"use client";

// Forma (anketa) ko'rinishidagi to'ldirish ekrani — `template.kind === 'form'` shakllari uchun («Модуллар.docx», 2026-11-30).
// Ma'lumot tuzilmasi, avtosaqlash, tekshiruv, ball va yuborish ReportGrid bilan BIR XIL (useReportEditor, CellPatch);
// farq faqat ko'rinishda: qatorlar — savollar, ochiq (disabled bo'lmagan) ustunlar — javob maydonlari.

import { useEffect, useMemo, useRef, useState } from "react";
import { MessageSquarePlus, Paperclip, Plus, Trash2 } from "lucide-react";
import type {
  Attachment,
  CellComment,
  CellValue,
  Finding,
  ReportTemplate,
  ValueGrid,
} from "@/types";
import {
  cellKind,
  cellValueType,
  formatValue,
  parseInput,
  valueToInput,
  type LeafColumn,
  type TemplateModel,
} from "@/lib/validation";
import { cn } from "@/lib/utils";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Button } from "@/components/ui/button";
import type { CellPatch, ContextAction } from "@/components/grid/ReportGrid";

export interface ReportFormProps {
  template: ReportTemplate;
  model: TemplateModel;
  values: ValueGrid;
  resolved: ValueGrid;
  findings: Finding[];
  comments?: CellComment[];
  attachments?: Attachment[];
  readOnly?: boolean;
  canComment?: boolean;
  highlight?: Set<string>;
  focus?: { row: string; col: string; nonce: number } | null;
  onChange?: (patches: CellPatch[]) => void;
  onContextAction?: (action: ContextAction, row: string, col: string) => void;
  onAddRow?: (parentCode: string) => void;
  onRemoveRow?: (code: string) => void;
  onRenameRow?: (code: string, label: string) => void;
  onAttach?: (row: string) => void;
  className?: string;
}

/** «Qiymat», «Soni» kabi umumiy ustun nomlari — savolning o'zi yetarli bo'lsa ko'rsatilmaydi */
const GENERIC_LABELS = new Set(["Qiymat", "Soni"]);

export type Sev = "block" | "error" | "warning" | "info";
const SEV_RANK: Record<Sev, number> = {
  block: 3,
  error: 2,
  warning: 1,
  info: 0,
};

/** Forma ko'rinishlari (hammasi bitta sahifada / slaydlar) uchun umumiy indekslar */
export function useFormIndex(
  props: Pick<
    ReportFormProps,
    "template" | "model" | "findings" | "attachments" | "comments"
  >,
) {
  const { model, findings } = props;
  // katak → eng jiddiy topilma (ramka rangi) va qator → topilma matnlari
  const { cellSev, rowMessages } = useMemo(() => {
    const cellSev = new Map<string, Sev>();
    const rowMessages = new Map<string, { sev: Sev; text: string }[]>();
    for (const f of findings) {
      const own = f.cells
        .filter((c) => c.startsWith(`${props.template.code}:`))
        .map((c) => c.slice(c.indexOf(":") + 1));
      for (const key of own) {
        const prev = cellSev.get(key);
        if (!prev || SEV_RANK[f.severity] > SEV_RANK[prev])
          cellSev.set(key, f.severity);
      }
      const row = own[0]?.split("/")[0];
      if (row)
        rowMessages.set(row, [
          ...(rowMessages.get(row) ?? []),
          { sev: f.severity, text: f.message },
        ]);
    }
    return { cellSev, rowMessages };
  }, [findings, props.template.code]);

  const attachmentsByRow = useMemo(() => {
    const m = new Map<string, number>();
    for (const a of props.attachments ?? [])
      if (a.rowCode) m.set(a.rowCode, (m.get(a.rowCode) ?? 0) + 1);
    return m;
  }, [props.attachments]);

  const commentsByCell = useMemo(() => {
    const m = new Map<string, CellComment[]>();
    for (const c of props.comments ?? [])
      if (!c.resolved) m.set(c.cell, [...(m.get(c.cell) ?? []), c]);
    return m;
  }, [props.comments]);

  // bo'limlar: 0-darajali qatorlar; ichidagi barcha avlodlar — shu bo'lim kartasida
  const sections = useMemo(() => {
    const out: {
      head: (typeof model.rows)[number];
      rows: (typeof model.rows)[number][];
    }[] = [];
    for (const r of model.rows) {
      if (r.depth === 0) out.push({ head: r, rows: [r] });
      else out[out.length - 1]?.rows.push(r);
    }
    return out;
  }, [model]);

  const fieldsOf = (code: string) =>
    model.leafColumns.filter(
      (c) => cellKind(model, code, c.path) !== "disabled",
    );

  return {
    cellSev,
    rowMessages,
    attachmentsByRow,
    commentsByCell,
    sections,
    fieldsOf,
  };
}

export function ReportForm(props: ReportFormProps) {
  const { model, values, resolved, readOnly } = props;
  const {
    cellSev,
    rowMessages,
    attachmentsByRow,
    commentsByCell,
    sections,
    fieldsOf,
  } = useFormIndex(props);

  // «topilmaga o'tish» — maydonga aylantirib, fokus beradi
  useEffect(() => {
    if (!props.focus) return;
    const el = document.getElementById(
      fieldId(props.focus.row, props.focus.col),
    );
    el?.scrollIntoView({ behavior: "smooth", block: "center" });
    (
      el?.querySelector("input, textarea, button") as HTMLElement | null
    )?.focus();
  }, [props.focus]);

  return (
    <div className={cn("space-y-4 overflow-y-auto pr-1", props.className)}>
      {sections.map(({ head, rows }) => (
        <section
          key={head.code}
          className="rounded-xl border bg-background p-4"
        >
          <h3 className="mb-3 flex items-baseline gap-2 text-[15px] font-semibold">
            <span className="tabular text-muted-foreground">{head.code}.</span>
            {head.node.label}
          </h3>
          <div className="space-y-4">
            {rows.map((r) => {
              const cols = fieldsOf(r.code);
              const msgs = rowMessages.get(r.code) ?? [];
              const isHead = r.depth === 0;
              if (!cols.length && isHead && !r.node.note) return null;
              const indent = Math.max(0, r.depth - 1);
              return (
                <div
                  key={r.code}
                  className="space-y-2"
                  style={{ paddingLeft: indent * 16 }}
                >
                  {!isHead && (
                    <div className="flex items-start gap-2">
                      <span className="tabular w-12 shrink-0 pt-0.5 text-[12px] text-muted-foreground">
                        {r.code}
                      </span>
                      {r.node.dynamic && !readOnly && props.onRenameRow ? (
                        <Input
                          defaultValue={r.node.label}
                          className="h-8 max-w-sm"
                          placeholder="Nomi (masalan: nemis tili)"
                          onBlur={(e) =>
                            e.target.value.trim() !== r.node.label &&
                            props.onRenameRow?.(r.code, e.target.value.trim())
                          }
                        />
                      ) : (
                        <span
                          className={cn(
                            "text-[14px]",
                            r.isLeaf ? "" : "font-medium",
                          )}
                        >
                          {r.node.label}
                        </span>
                      )}
                      {r.node.dynamic && !readOnly && props.onRemoveRow && (
                        <Button
                          variant="ghost"
                          size="icon"
                          className="size-8"
                          onClick={() => props.onRemoveRow?.(r.code)}
                          aria-label="Qatorni o'chirish"
                        >
                          <Trash2 className="size-4" />
                        </Button>
                      )}
                    </div>
                  )}
                  {r.node.note && (
                    <p className="pl-14 text-[12px] text-muted-foreground">
                      {r.node.note}
                    </p>
                  )}
                  {cols.length > 0 && (
                    <div
                      className={cn("flex flex-wrap gap-3", !isHead && "pl-14")}
                    >
                      {cols.map((c) => (
                        <Field
                          key={c.path}
                          row={r.code}
                          col={c}
                          model={model}
                          value={values[r.code]?.[c.path]}
                          resolvedValue={resolved[r.code]?.[c.path]}
                          showLabel={
                            cols.length > 1 && !GENERIC_LABELS.has(c.node.label)
                          }
                          sev={cellSev.get(`${r.code}/${c.path}`)}
                          highlighted={props.highlight?.has(
                            `${r.code}/${c.path}`,
                          )}
                          attachments={attachmentsByRow.get(r.code) ?? 0}
                          comments={
                            commentsByCell.get(`${r.code}/${c.path}`) ?? []
                          }
                          readOnly={readOnly}
                          canComment={props.canComment}
                          onChange={props.onChange}
                          onAttach={props.onAttach}
                          onContextAction={props.onContextAction}
                        />
                      ))}
                    </div>
                  )}
                  {msgs.length > 0 && (
                    <ul className="space-y-1 pl-14">
                      {msgs.map((m, i) => (
                        <li
                          key={i}
                          className={cn(
                            "text-[12px]",
                            m.sev === "block" || m.sev === "error"
                              ? "text-[var(--tone-red-fg)]"
                              : m.sev === "warning"
                                ? "text-[var(--tone-amber-fg)]"
                                : "text-muted-foreground",
                          )}
                        >
                          {m.text}
                        </li>
                      ))}
                    </ul>
                  )}
                  {r.node.allowDynamicRows && !readOnly && props.onAddRow && (
                    <div className="pl-14">
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => props.onAddRow?.(r.code)}
                      >
                        <Plus className="size-4" /> Qator qo&apos;shish
                      </Button>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </section>
      ))}
    </div>
  );
}

export function fieldId(row: string, col: string) {
  return `f-${row}-${col}`.replace(/[^a-zA-Z0-9_-]/g, "_");
}

export type FieldSize = "md" | "lg";

export interface FieldProps {
  row: string;
  col: LeafColumn;
  model: TemplateModel;
  value: CellValue | undefined;
  resolvedValue: CellValue | undefined;
  showLabel: boolean;
  sev?: Sev;
  highlighted?: boolean;
  attachments: number;
  comments: CellComment[];
  readOnly?: boolean;
  canComment?: boolean;
  /** lg — slayd rejimi: katta shrift va kengroq maydon */
  size?: FieldSize;
  /** Enter bosilganda (qiymat saqlangach) — slaydda keyingi savolga o'tish */
  onEnter?: () => void;
  onChange?: (patches: CellPatch[]) => void;
  onAttach?: (row: string) => void;
  onContextAction?: (action: ContextAction, row: string, col: string) => void;
}

export function Field(p: FieldProps) {
  const { row, col, model } = p;
  const lg = p.size === "lg";
  const kind = cellKind(model, row, col.path);
  const vt = cellValueType(model, row, col.path);
  const label = col.labels.join(" · ");
  const set = (value: CellValue) =>
    p.onChange?.([{ row, col: col.path, value }]);
  const ring =
    p.sev === "block" || p.sev === "error"
      ? "ring-2 ring-[var(--tone-red-fg)]/60"
      : p.sev === "warning"
        ? "ring-2 ring-[var(--tone-amber-fg)]/60"
        : p.highlighted
          ? "ring-2 ring-primary/50"
          : "";
  const ro = p.readOnly || kind !== "input";
  const options = col.node.options ?? [];
  const wide = vt === "enum" || vt === "longtext";

  let control: React.ReactNode;
  if (kind === "computed" || kind === "historical") {
    control = (
      <div
        className={cn(
          "flex min-w-24 items-center rounded-md border bg-muted/50 px-3 tabular",
          lg ? "h-12 text-[17px]" : "h-9 text-[14px]",
        )}
      >
        {formatValue(p.resolvedValue, col.decimals) || "—"}
      </div>
    );
  } else if (vt === "file") {
    control = (
      <Button
        variant="outline"
        size={lg ? "lg" : "sm"}
        onClick={() => p.onAttach?.(row)}
        disabled={!p.onAttach}
      >
        <Paperclip className="size-4" />{" "}
        {p.attachments
          ? `${p.attachments} ta fayl`
          : ro
            ? "fayl yo'q"
            : "Rasm / fayllar biriktirish"}
      </Button>
    );
  } else if (vt === "enum") {
    const current = typeof p.value === "string" ? p.value : "";
    control = (
      <RadioGroup
        value={current}
        onValueChange={(v) => set(v)}
        disabled={ro}
        className={cn("gap-2 rounded-md p-1", ring)}
      >
        {options.map((o) => (
          <label
            key={o}
            className={cn(
              "flex cursor-pointer items-start gap-2 leading-snug",
              lg
                ? "rounded-xl border px-4 py-3 text-[15.5px] transition-colors hover:bg-secondary has-[[data-state=checked]]:border-primary has-[[data-state=checked]]:bg-primary/5"
                : "text-[13.5px]",
            )}
          >
            <RadioGroupItem value={o} className="mt-0.5" />
            <span>{o}</span>
          </label>
        ))}
      </RadioGroup>
    );
  } else if (vt === "longtext") {
    control = (
      <DraftText
        multiline
        size={p.size}
        value={p.value}
        readOnly={ro}
        className={ring}
        onCommit={(s) => set(s.trim() ? s.trim() : null)}
      />
    );
  } else if (vt === "date") {
    control = (
      <Input
        type="date"
        defaultValue={typeof p.value === "string" ? p.value.slice(0, 10) : ""}
        key={String(p.value ?? "")}
        disabled={ro}
        className={cn(lg ? "h-12 w-56 text-[17px]" : "h-9 w-44", ring)}
        onBlur={(e) =>
          e.target.value !==
            (typeof p.value === "string" ? p.value.slice(0, 10) : "") &&
          set(e.target.value || null)
        }
      />
    );
  } else {
    control = (
      <DraftText
        size={p.size}
        value={p.value}
        readOnly={ro}
        numeric={vt === "int" || vt === "decimal" || vt === undefined}
        className={ring}
        onEnter={p.onEnter}
        onCommit={(s) => {
          const parsed = parseInput(s, vt);
          set(parsed.value as CellValue);
        }}
      />
    );
  }

  return (
    <div
      id={fieldId(row, col.path)}
      className={cn(
        "flex flex-col gap-1",
        wide ? "w-full" : lg ? "min-w-56" : "min-w-36",
      )}
    >
      {p.showLabel && (
        <span
          className={cn(
            "text-muted-foreground",
            lg ? "text-[13.5px] font-medium" : "text-[12px]",
          )}
        >
          {label}
          {col.unit && vt !== "enum" ? `, ${col.unit}` : ""}
        </span>
      )}
      <div className="flex items-start gap-1.5">
        <div className={cn(wide && "flex-1")}>{control}</div>
        {p.canComment && p.onContextAction && kind !== "disabled" && (
          <Button
            variant="ghost"
            size="icon"
            className="size-8 shrink-0"
            title="Izoh qoldirish"
            onClick={() => p.onContextAction?.("comment", row, col.path)}
          >
            <MessageSquarePlus className="size-4" />
          </Button>
        )}
      </div>
      {p.comments.map((c) => (
        <div
          key={c.id}
          className="rounded-md bg-[var(--tone-violet-bg,var(--muted))] px-2 py-1 text-[12px]"
        >
          <span className="font-medium">{c.author}:</span> {c.text}
        </div>
      ))}
    </div>
  );
}

/** Sonli maydonda faqat raqam, ajratkich (, .), bo'shliq va «tatbiq etilmaydi» belgisi (— yoki -) qoladi */
const NOT_NUMERIC = /[^\d.,\s \-—–]/g;

/** Matn / son maydoni: yozish paytida emas, maydondan chiqqanda (yoki Enter) saqlanadi.
 *  Matn chapdan o'ngga yoziladi (o'ngga tekislangan son maydoni «teskari yozilyapti» deb ko'rinardi — 2026-12-04);
 *  maydonni burchagidan eni va bo'yi bo'yicha cho'zish mumkin. */
function DraftText(p: {
  value: CellValue | undefined;
  readOnly?: boolean;
  numeric?: boolean;
  multiline?: boolean;
  size?: FieldSize;
  className?: string;
  onEnter?: () => void;
  onCommit: (s: string) => void;
}) {
  const lg = p.size === "lg";
  const initial = valueToInput(p.value);
  const [draft, setDraft] = useState(initial);
  const last = useRef(initial);
  useEffect(() => {
    // tashqaridan o'zgardi (bekor qilish, server) — maydonni yangilaymiz
    if (initial !== last.current) {
      last.current = initial;
      setDraft(initial);
    }
  }, [initial]);
  const commit = () => {
    if (draft === last.current) return;
    last.current = draft;
    p.onCommit(draft);
  };
  if (p.multiline) {
    return (
      <Textarea
        value={draft}
        disabled={p.readOnly}
        className={cn(
          "w-full resize",
          lg ? "min-h-32 text-[16px]" : "min-h-20",
          p.className,
        )}
        onChange={(e) => setDraft(e.target.value)}
        onBlur={commit}
      />
    );
  }
  return (
    <div
      className={cn(
        // cho'ziladigan qobiq: o'ng-past burchakdan eni va bo'yi o'zgaradi, ichidagi maydon uni to'ldiradi
        "resize overflow-hidden p-0.5",
        lg
          ? p.numeric
            ? "h-[52px] w-64 min-w-40 min-h-[52px]"
            : "h-[52px] w-[28rem] min-w-56 min-h-[52px]"
          : p.numeric
            ? "h-10 w-40 min-w-28 min-h-10"
            : "h-10 w-72 min-w-40 min-h-10",
        "max-w-full",
      )}
    >
      <Input
        value={draft}
        disabled={p.readOnly}
        inputMode={p.numeric ? "decimal" : undefined}
        className={cn(
          "h-full w-full",
          lg && "text-[17px] md:text-[17px]",
          p.numeric && "tabular",
          p.className,
        )}
        onChange={(e) =>
          setDraft(
            p.numeric
              ? e.target.value.replace(NOT_NUMERIC, "")
              : e.target.value,
          )
        }
        onBlur={commit}
        onKeyDown={(e) => {
          if (e.key === "Enter") {
            e.preventDefault();
            commit();
            p.onEnter?.();
          }
        }}
      />
    </div>
  );
}
