"use client";

// «Bino va jihozlar»ni boshqaruvchi tahriri (backend docs/org-building-spec.md 4.2–4.3):
//  • SectionsEditor — savolnoma yoki «Qo'shimcha maydonlar»: maydon nomi va qiymati qo'lda yoziladigan matn;
//  • FormEditor — «Bino» shakli kataklari: son, ro'yxat yoki matn (shu qiymatlar yangi hisobotni oldindan to'ldiradi).

import { useRef, useState, type ReactNode } from "react";
import { Loader2, Plus, Save, Trash2 } from "lucide-react";
import { toast } from "sonner";
import type { ColumnNode, ValueGrid, ValueType } from "@/types";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import {
  applyCells,
  cleanSections,
  isNameless,
  type BuildingSection,
} from "@/lib/buildingEdit";
import { valueToInput } from "@/lib/validation/values";

/** Server bilan bir xil chegaralar (BuildingSectionSerializer) */
const MAX_LABEL = 300;
const MAX_TITLE = 200;
const MAX_VALUE = 5000;

function Actions({
  busy,
  onCancel,
  onSave,
  children,
}: {
  busy: boolean;
  onCancel: () => void;
  onSave: () => void;
  children?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      {children}
      <div className="ml-auto flex gap-2">
        <Button variant="outline" size="sm" onClick={onCancel} disabled={busy}>
          Bekor qilish
        </Button>
        <Button size="sm" onClick={onSave} disabled={busy}>
          {busy ? <Loader2 className="animate-spin" /> : <Save />} Saqlash
        </Button>
      </div>
    </div>
  );
}

/* ───────────── savolnoma / qo'shimcha maydonlar ───────────── */

interface RowDraft {
  id: number;
  label: string;
  value: string;
}
interface SectionDraft {
  id: number;
  title: string;
  rows: RowDraft[];
}

export function SectionsEditor({
  sections,
  manual,
  busy,
  onSave,
  onCancel,
}: {
  sections: BuildingSection[];
  /** «Qo'shimcha maydonlar»: bo'limlarsiz, oddiy ro'yxat */
  manual?: boolean;
  busy: boolean;
  onSave: (sections: BuildingSection[]) => void;
  onCancel: () => void;
}) {
  const [draft, setDraft] = useState<SectionDraft[]>(() => {
    let id = 0;
    const out = sections.map((s) => ({
      id: ++id,
      title: s.title,
      rows: s.rows.map(([label, value]) => ({ id: ++id, label, value })),
    }));
    return out.length
      ? out
      : [{ id: ++id, title: "", rows: [{ id: ++id, label: "", value: "" }] }];
  });
  const [showErrors, setShowErrors] = useState(false);
  // yangi qo'shilgan maydon (bo'lim) chizilganda fokus unga o'tadi
  const focusId = useRef<number | null>(null);
  const focusNew = (id: number) => (el: HTMLInputElement | null) => {
    if (el && focusId.current === id) {
      focusId.current = null;
      el.focus();
    }
  };
  const nextId = () =>
    Math.max(0, ...draft.flatMap((s) => [s.id, ...s.rows.map((r) => r.id)])) +
    1;

  const patchSection = (
    id: number,
    fn: (section: SectionDraft) => SectionDraft,
  ) => setDraft((d) => d.map((s) => (s.id === id ? fn(s) : s)));
  const patchRow = (sectionId: number, rowId: number, part: Partial<RowDraft>) =>
    patchSection(sectionId, (s) => ({
      ...s,
      rows: s.rows.map((r) => (r.id === rowId ? { ...r, ...part } : r)),
    }));

  const addRow = (sectionId: number) => {
    const id = nextId();
    focusId.current = id;
    patchSection(sectionId, (s) => ({
      ...s,
      rows: [...s.rows, { id, label: "", value: "" }],
    }));
  };
  const addSection = () => {
    const id = nextId();
    focusId.current = id;
    setDraft((d) => [
      ...d,
      { id, title: "", rows: [{ id: id + 1, label: "", value: "" }] },
    ]);
  };

  const save = () => {
    if (
      draft.some((s) => s.rows.some((r) => isNameless(r.label, r.value)))
    ) {
      setShowErrors(true);
      toast.error("Qiymati yozilgan maydonning nomini ham kiriting");
      return;
    }
    onSave(
      cleanSections(
        draft.map((s) => ({
          title: s.title,
          rows: s.rows.map((r): [string, string] => [r.label, r.value]),
        })),
      ),
    );
  };

  return (
    <div className="space-y-4">
      {/* savolnoma uzun (o'nlab qator) — tugmalar yuqorida ham */}
      {!manual && <Actions busy={busy} onCancel={onCancel} onSave={save} />}
      {draft.map((s) => (
        <div key={s.id} className="space-y-2">
          {(!manual || s.title !== "") && (
            <Input
              ref={focusNew(s.id)}
              aria-label="Bo'lim nomi"
              placeholder="Bo'lim nomi"
              className="font-semibold"
              maxLength={MAX_TITLE}
              disabled={busy}
              value={s.title}
              onChange={(e) =>
                patchSection(s.id, (x) => ({ ...x, title: e.target.value }))
              }
            />
          )}
          <ul className="space-y-2">
            {s.rows.map((r) => {
              const invalid = showErrors && isNameless(r.label, r.value);
              return (
                <li
                  key={r.id}
                  className="grid grid-cols-[minmax(0,1fr)_auto] items-start gap-2 rounded-xl border bg-[var(--color-subtle)] p-2 sm:grid-cols-[minmax(0,2fr)_minmax(0,3fr)_auto]"
                >
                  <div className="min-w-0">
                    <Input
                      ref={focusNew(r.id)}
                      aria-label="Maydon nomi"
                      placeholder="Maydon nomi"
                      maxLength={MAX_LABEL}
                      disabled={busy}
                      aria-invalid={invalid || undefined}
                      value={r.label}
                      onChange={(e) =>
                        patchRow(s.id, r.id, { label: e.target.value })
                      }
                    />
                    {invalid && (
                      <p className="mt-1 text-[12px] text-[var(--color-error)]">
                        Maydon nomini kiriting
                      </p>
                    )}
                  </div>
                  <Textarea
                    aria-label={`${r.label || "Yangi maydon"}: qiymati`}
                    placeholder="Qiymati"
                    rows={1}
                    maxLength={MAX_VALUE}
                    disabled={busy}
                    className="min-h-10 py-2 max-sm:col-span-2 max-sm:row-start-2"
                    value={r.value}
                    onChange={(e) =>
                      patchRow(s.id, r.id, { value: e.target.value })
                    }
                  />
                  <Button
                    variant="ghost"
                    size="icon"
                    disabled={busy}
                    aria-label={`${r.label || "Maydon"}ni olib tashlash`}
                    title="Olib tashlash"
                    className="text-muted-foreground hover:text-[var(--color-error)]"
                    onClick={() =>
                      patchSection(s.id, (x) => ({
                        ...x,
                        rows: x.rows.filter((y) => y.id !== r.id),
                      }))
                    }
                  >
                    <Trash2 />
                  </Button>
                </li>
              );
            })}
          </ul>
          <Button
            variant="outline"
            size="sm"
            disabled={busy}
            onClick={() => addRow(s.id)}
          >
            <Plus /> Maydon qo&apos;shish
          </Button>
        </div>
      ))}
      <div className="border-t pt-3">
        <Actions busy={busy} onCancel={onCancel} onSave={save}>
          {!manual && (
            <Button
              variant="outline"
              size="sm"
              disabled={busy}
              onClick={addSection}
            >
              <Plus /> Bo&apos;lim qo&apos;shish
            </Button>
          )}
        </Actions>
      </div>
    </div>
  );
}

/* ───────────── «Bino» shakli ───────────── */

export interface FormRow {
  code: string;
  label: string;
  depth: number;
  cells: {
    path: string;
    label: string;
    column: ColumnNode;
    type: ValueType | undefined;
  }[];
}

const NONE = "__none__";

function CellInput({
  label,
  column,
  type,
  raw,
  disabled,
  invalid,
  onChange,
}: {
  label: string;
  column: ColumnNode;
  type: ValueType | undefined;
  raw: string;
  disabled: boolean;
  invalid: boolean;
  onChange: (raw: string) => void;
}) {
  if (type === "enum") {
    const options = column.options ?? [];
    return (
      <Select
        disabled={disabled}
        value={raw === "" ? NONE : raw}
        onValueChange={(v) => onChange(v === NONE ? "" : v)}
      >
        <SelectTrigger className="w-full" aria-label={label}>
          <SelectValue />
        </SelectTrigger>
        <SelectContent
          position="popper"
          className="max-h-80 max-w-[min(92vw,560px)]"
        >
          <SelectItem value={NONE} className="text-muted-foreground">
            — tanlanmagan
          </SelectItem>
          {/* shakl o'zgargan bo'lsa, eski qiymat ro'yxatda bo'lmasligi mumkin — yo'qolib qolmasin */}
          {raw !== "" && !options.includes(raw) && (
            <SelectItem value={raw}>{raw}</SelectItem>
          )}
          {options.map((o) => (
            <SelectItem key={o} value={o} className="whitespace-normal">
              {o}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    );
  }
  if (type === "longtext") {
    return (
      <Textarea
        aria-label={label}
        rows={1}
        className="min-h-10 py-2"
        maxLength={MAX_VALUE}
        disabled={disabled}
        value={raw}
        onChange={(e) => onChange(e.target.value)}
      />
    );
  }
  const numeric = type === undefined || type === "int" || type === "decimal";
  return (
    <div className="flex items-center gap-2">
      <Input
        aria-label={label}
        aria-invalid={invalid || undefined}
        inputMode={numeric ? "decimal" : undefined}
        maxLength={MAX_VALUE}
        disabled={disabled}
        value={raw}
        onChange={(e) => onChange(e.target.value)}
      />
      {column.unit && (
        <span className="shrink-0 text-[13px] text-muted-foreground">
          {column.unit}
        </span>
      )}
    </div>
  );
}

export function FormEditor({
  rows,
  values,
  busy,
  onSave,
  onCancel,
}: {
  rows: FormRow[];
  values: ValueGrid;
  busy: boolean;
  onSave: (values: ValueGrid) => void;
  onCancel: () => void;
}) {
  const [raw, setRaw] = useState<Record<string, string>>(() =>
    Object.fromEntries(
      rows.flatMap((r) =>
        r.cells.map((c) => [
          `${r.code}/${c.path}`,
          valueToInput(values[r.code]?.[c.path]),
        ]),
      ),
    ),
  );
  const [errors, setErrors] = useState<Record<string, string>>({});

  const save = () => {
    const result = applyCells(
      values,
      rows.flatMap((r) =>
        r.cells.map((c) => ({
          row: r.code,
          col: c.path,
          type: c.type,
          raw: raw[`${r.code}/${c.path}`] ?? "",
        })),
      ),
    );
    setErrors(result.errors);
    if (Object.keys(result.errors).length) {
      toast.error("Ayrim kataklarda xato bor — belgilanganlarini tuzating");
      return;
    }
    onSave(result.values);
  };

  return (
    <div className="space-y-3">
      <Actions busy={busy} onCancel={onCancel} onSave={save} />
      <div className="divide-y rounded-xl border">
        {rows.map((r) =>
          r.cells.length === 0 ? (
            <div
              key={r.code}
              className="bg-[var(--color-subtle)] px-3 py-2 text-[12.5px] font-semibold"
            >
              {r.code}. {r.label}
            </div>
          ) : (
            <div
              key={r.code}
              className="grid gap-2 px-3 py-2.5 sm:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] sm:gap-4"
            >
              <div
                className="text-[13.5px] text-muted-foreground sm:pt-2"
                style={{ paddingLeft: r.depth * 14 }}
              >
                {r.code}. {r.label}
              </div>
              <div className="min-w-0 space-y-2">
                {r.cells.map((c) => {
                  const key = `${r.code}/${c.path}`;
                  return (
                    <div key={key} className="min-w-0">
                      {r.cells.length > 1 && (
                        <div className="mb-1 text-[12.5px] text-muted-foreground">
                          {c.label}
                        </div>
                      )}
                      <CellInput
                        label={`${r.code}. ${r.label}${r.cells.length > 1 ? ` — ${c.label}` : ""}`}
                        column={c.column}
                        type={c.type}
                        raw={raw[key] ?? ""}
                        disabled={busy}
                        invalid={Boolean(errors[key])}
                        onChange={(v) => setRaw((d) => ({ ...d, [key]: v }))}
                      />
                      {errors[key] && (
                        <p className="mt-1 text-[12px] text-[var(--color-error)]">
                          {errors[key]}
                        </p>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          ),
        )}
      </div>
      <Actions busy={busy} onCancel={onCancel} onSave={save} />
    </div>
  );
}
