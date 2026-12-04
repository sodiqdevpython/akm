"use client";

// Forma shakllarini to'ldirishning ikki ko'rinishi (loyiha egasi talabi, 2026-12-04):
//   1) «Bittalab» (standart) — har bir savol alohida slayd; tepada necha foizi to'ldirilgani; oxirida hamma savollar
//      bitta sahifada ko'rib chiqiladi (shu yerda tahrirlash yoki yuborish mumkin);
//   2) «Hammasi» — barcha savollar bitta sahifada (ReportForm).
// Ma'lumot, avtosaqlash, tekshiruv va yuborish — ReportForm bilan bir xil (useReportEditor → CellPatch).

import { useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  ClipboardCheck,
  LayoutList,
  Plus,
  Send,
  Trash2,
  GalleryHorizontalEnd,
} from "lucide-react";
import type { CellValue } from "@/types";
import { cellKind, cellValueType, type TemplateModel } from "@/lib/validation";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Field,
  ReportForm,
  fieldId,
  useFormIndex,
  type ReportFormProps,
} from "./ReportForm";

export type FormView = "slides" | "all";

const VIEW_KEY = "akm.formView";
const GENERIC_LABELS = new Set(["Qiymat", "Soni"]);

type Row = TemplateModel["rows"][number];

interface Question {
  row: Row;
  /** yuqori darajadagi qatorlar (bo'lim → kichik bo'lim) — slayd sarlavhasi ustidagi yo'l */
  trail: Row[];
  /** «Qator qo'shish» mumkin bo'lgan savol — foydalanuvchi qo'shgan qatorlar shu slaydda */
  children: Row[];
}

export interface FormFillProps extends ReportFormProps {
  /** Yuborish oynasini ochish (pastki paneldagi «Yuborish» bilan bir xil amal) */
  onSubmitRequest?: () => void;
  submitLabel?: string;
  /** Yuborib bo'lmasligi sababi (bloklovchi xato) — bo'lsa tugma o'chiq */
  submitBlockedReason?: string | null;
}

/** Ko'rinishni tanlash (bittalab / hammasi) + tanlangan ko'rinish. Tanlov brauzerda eslab qolinadi. */
export function FormFill(props: FormFillProps) {
  const [view, setView] = useState<FormView>(props.readOnly ? "all" : "slides");
  useEffect(() => {
    if (props.readOnly) return;
    const saved = window.localStorage.getItem(VIEW_KEY);
    // brauzerda eslab qolingan tanlov (server render'da localStorage yo'q — shuning uchun effektda)
    // eslint-disable-next-line react-hooks/set-state-in-effect
    if (saved === "slides" || saved === "all") setView(saved);
  }, [props.readOnly]);
  const choose = (v: FormView) => {
    setView(v);
    window.localStorage.setItem(VIEW_KEY, v);
  };

  return (
    <div
      className={cn("flex min-h-0 flex-col gap-3", props.className)}
      data-form-view={view}
    >
      {view === "slides" ? (
        <FormSlides
          {...props}
          className="min-h-0 flex-1"
          viewSwitch={<ViewSwitch view={view} onChange={choose} />}
        />
      ) : (
        <>
          <div className="flex items-center justify-between gap-3 px-1">
            <span className="text-[13px] text-muted-foreground">
              Barcha savollar bitta sahifada
            </span>
            <ViewSwitch view={view} onChange={choose} />
          </div>
          <ReportForm {...props} className="min-h-0 flex-1" />
        </>
      )}
    </div>
  );
}

function ViewSwitch({
  view,
  onChange,
}: {
  view: FormView;
  onChange: (v: FormView) => void;
}) {
  const item = (v: FormView, icon: React.ReactNode, label: string) => (
    <button
      type="button"
      onClick={() => onChange(v)}
      aria-pressed={view === v}
      className={cn(
        "inline-flex h-8 items-center gap-1.5 rounded-[8px] px-3 text-[13px] font-medium transition-colors",
        view === v
          ? "bg-card text-foreground shadow-[var(--shadow-xs)]"
          : "text-muted-foreground hover:text-foreground",
      )}
    >
      {icon}
      {label}
    </button>
  );
  return (
    <div
      className="inline-flex shrink-0 items-center gap-0.5 rounded-[10px] bg-secondary p-0.5"
      role="group"
      aria-label="To'ldirish ko'rinishi"
    >
      {item(
        "slides",
        <GalleryHorizontalEnd className="size-3.5" />,
        "Bittalab",
      )}
      {item("all", <LayoutList className="size-3.5" />, "Hammasi")}
    </div>
  );
}

function isFilledValue(v: CellValue | undefined) {
  return v !== null && v !== undefined && v !== "";
}

function FormSlides(props: FormFillProps & { viewSwitch: React.ReactNode }) {
  const { model, values, readOnly } = props;
  const idx = useFormIndex(props);
  const { fieldsOf, rowMessages, attachmentsByRow, commentsByCell, cellSev } =
    idx;

  const inputsOf = (code: string) =>
    fieldsOf(code).filter((c) => cellKind(model, code, c.path) === "input");

  // savollar: kiritiladigan maydoni bor har bir qator (yoki qator qo'shiladigan qator) — bitta slayd
  const questions = useMemo(() => {
    const out: Question[] = [];
    const stack: Row[] = [];
    let dynamicOwner: Question | null = null;
    for (const r of model.rows) {
      while (stack.length && stack[stack.length - 1].depth >= r.depth)
        stack.pop();
      if (dynamicOwner && stack.includes(dynamicOwner.row)) {
        dynamicOwner.children.push(r);
        stack.push(r);
        continue;
      }
      dynamicOwner = null;
      if (r.node.allowDynamicRows) {
        const q: Question = { row: r, trail: [...stack], children: [] };
        out.push(q);
        dynamicOwner = q;
      } else if (inputsOf(r.code).length > 0) {
        out.push({ row: r, trail: [...stack], children: [] });
      }
      stack.push(r);
    }
    return out;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [model]);

  const rowFilled = (code: string) => {
    const ins = inputsOf(code);
    if (!ins.length) return true;
    return ins.every((c) =>
      cellValueType(model, code, c.path) === "file"
        ? (attachmentsByRow.get(code) ?? 0) > 0
        : isFilledValue(values[code]?.[c.path]),
    );
  };
  const answered = (q: Question) => {
    if (q.row.node.allowDynamicRows)
      return (
        q.children.length > 0 &&
        rowFilled(q.row.code) &&
        q.children.every((c) => rowFilled(c.code))
      );
    return rowFilled(q.row.code);
  };
  const doneFlags = questions.map(answered);
  const doneCount = doneFlags.filter(Boolean).length;
  const total = questions.length;
  const pct = total ? Math.round((doneCount / total) * 100) : 100;

  // joriy slayd: 0…total-1 — savollar, total — yakuniy ko'rib chiqish
  const [index, setIndex] = useState(0);
  const [dir, setDir] = useState<1 | -1>(1);
  const pendingFocus = useRef<{ row: string; col?: string } | null>(null);
  const bodyRef = useRef<HTMLDivElement>(null);
  const atReview = index >= total;

  const go = (to: number, focusFirst = true) => {
    const next = Math.max(0, Math.min(total, to));
    setDir(next >= index ? 1 : -1);
    setIndex(next);
    if (focusFirst && next < total)
      pendingFocus.current = { row: questions[next].row.code };
  };

  // Enter: slayddagi keyingi maydonga, oxirgisidan keyin — keyingi savolga
  const enterNext = () => {
    const els = Array.from(
      bodyRef.current?.querySelectorAll<HTMLElement>(
        "input:not([disabled]), textarea:not([disabled])",
      ) ?? [],
    );
    const i = els.indexOf(document.activeElement as HTMLElement);
    if (i >= 0 && i < els.length - 1) els[i + 1].focus();
    else go(index + 1);
  };

  // «topilmaga o'tish» / «katakka o'tish» — o'sha savol slaydini ochadi
  useEffect(() => {
    if (!props.focus || atReview) return;
    const qi = questions.findIndex(
      (q) =>
        q.row.code === props.focus!.row ||
        q.children.some((c) => c.code === props.focus!.row),
    );
    if (qi >= 0) {
      // tashqi buyruq (topilmalar paneli) — slaydni almashtiradi
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setDir(qi >= index ? 1 : -1);
      setIndex(qi);
      pendingFocus.current = { row: props.focus.row, col: props.focus.col };
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [props.focus]);

  // slayd almashgach — birinchi maydonga fokus
  useEffect(() => {
    const f = pendingFocus.current;
    if (!f || atReview) return;
    pendingFocus.current = null;
    const t = window.setTimeout(() => {
      const scope = f.col
        ? document.getElementById(fieldId(f.row, f.col))
        : bodyRef.current;
      (
        scope?.querySelector(
          "input:not([disabled]), textarea:not([disabled]), button[role=radio]:not([disabled])",
        ) as HTMLElement | null
      )?.focus({ preventScroll: true });
    }, 60);
    return () => window.clearTimeout(t);
  }, [index, atReview]);

  // klaviatura: Alt+→ / Alt+← — keyingi / oldingi savol
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!e.altKey || e.ctrlKey || e.metaKey) return;
      if (e.key === "ArrowRight") {
        e.preventDefault();
        go(index + 1);
      } else if (e.key === "ArrowLeft") {
        e.preventDefault();
        go(index - 1);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  if (!total)
    return (
      <div className={cn("flex flex-col gap-3", props.className)}>
        <div className="flex justify-end">{props.viewSwitch}</div>
        <ReportForm {...props} className="min-h-0 flex-1" />
      </div>
    );

  const q = atReview ? null : questions[index];
  const firstOpen = doneFlags.findIndex((d) => !d);

  return (
    <div className={cn("flex min-h-0 flex-col gap-3", props.className)}>
      {/* progress: necha foizi to'ldirilgan + har bir savol bo'lagi (bosib o'tish mumkin) */}
      <div className="space-y-2 px-1">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <div className="min-w-0 flex-1">
            <div className="flex items-baseline gap-2">
              <span className="text-[22px] font-semibold tabular leading-none">
                {pct}%
              </span>
              <span className="text-[13px] text-muted-foreground">
                to&apos;ldirildi · {doneCount} / {total} savol
              </span>
            </div>
          </div>
          <span className="text-[13px] font-medium text-muted-foreground tabular">
            {atReview
              ? "Yakuniy ko'rib chiqish"
              : `Savol ${index + 1} / ${total}`}
          </span>
          {props.viewSwitch}
        </div>
        <div className="flex h-2 gap-[3px]" aria-hidden>
          {questions.map((qq, i) => (
            <button
              key={qq.row.code}
              type="button"
              tabIndex={-1}
              title={`${qq.row.code}. ${qq.row.node.label}`}
              onClick={() => go(i)}
              className={cn(
                "h-full min-w-0 flex-1 rounded-full transition-colors",
                i === index
                  ? "bg-primary"
                  : doneFlags[i]
                    ? "bg-[var(--tone-green-fg,#16a34a)]/70"
                    : "bg-secondary hover:bg-muted-foreground/30",
              )}
            />
          ))}
          <button
            type="button"
            tabIndex={-1}
            title="Yakuniy ko'rib chiqish"
            onClick={() => go(total)}
            className={cn(
              "h-full w-6 shrink-0 rounded-full transition-colors",
              atReview
                ? "bg-primary"
                : "bg-secondary hover:bg-muted-foreground/30",
            )}
          />
        </div>
      </div>

      {q ? (
        <div className="flex min-h-0 flex-1 flex-col overflow-hidden rounded-xl border bg-background">
          <div
            ref={bodyRef}
            key={q.row.code}
            className={cn(
              "min-h-0 flex-1 overflow-y-auto px-5 py-6 md:px-10 md:py-8",
              "animate-in fade-in duration-200",
              dir > 0 ? "slide-in-from-right-6" : "slide-in-from-left-6",
            )}
          >
            {q.trail.length > 0 && (
              <div className="mb-2 flex flex-wrap items-center gap-1.5 text-[13px] text-muted-foreground">
                {q.trail.map((t, i) => (
                  <span
                    key={t.code}
                    className="inline-flex items-center gap-1.5"
                  >
                    {i > 0 && <span aria-hidden>›</span>}
                    <span>
                      <span className="tabular">{t.code}.</span> {t.node.label}
                    </span>
                  </span>
                ))}
              </div>
            )}
            <h3 className="flex items-baseline gap-2.5 text-[22px] font-semibold leading-snug md:text-[24px]">
              <span className="tabular text-muted-foreground">
                {q.row.code}.
              </span>
              <span>{q.row.node.label}</span>
              {doneFlags[index] && (
                <CheckCircle2 className="size-5 shrink-0 self-center text-[var(--tone-green-fg,#16a34a)]" />
              )}
            </h3>
            {q.row.node.note && (
              <p className="mt-2 text-[14px] text-muted-foreground">
                {q.row.node.note}
              </p>
            )}

            <div className="mt-6 space-y-6">
              <SlideRow
                {...props}
                rowCode={q.row.code}
                commentsByCell={commentsByCell}
                attachmentsByRow={attachmentsByRow}
                cellSev={cellSev}
                fields={fieldsOf(q.row.code)}
                messages={rowMessages.get(q.row.code) ?? []}
                onEnter={enterNext}
              />

              {q.row.node.allowDynamicRows && (
                <div className="space-y-4">
                  {q.children.map((c) => (
                    <div
                      key={c.code}
                      className="space-y-3 rounded-xl border bg-card p-4"
                    >
                      <div className="flex items-center gap-2">
                        <span className="tabular w-14 shrink-0 text-[13px] text-muted-foreground">
                          {c.code}
                        </span>
                        {c.node.dynamic && !readOnly && props.onRenameRow ? (
                          <Input
                            defaultValue={c.node.label}
                            className="h-10 max-w-md"
                            placeholder="Nomi (masalan: nemis tili)"
                            onBlur={(e) =>
                              e.target.value.trim() !== c.node.label &&
                              props.onRenameRow?.(c.code, e.target.value.trim())
                            }
                          />
                        ) : (
                          <span className="text-[15px] font-medium">
                            {c.node.label}
                          </span>
                        )}
                        {c.node.dynamic && !readOnly && props.onRemoveRow && (
                          <Button
                            variant="ghost"
                            size="icon"
                            className="ml-auto size-9"
                            onClick={() => props.onRemoveRow?.(c.code)}
                            aria-label="Qatorni o'chirish"
                          >
                            <Trash2 className="size-4" />
                          </Button>
                        )}
                      </div>
                      <SlideRow
                        {...props}
                        rowCode={c.code}
                        commentsByCell={commentsByCell}
                        attachmentsByRow={attachmentsByRow}
                        cellSev={cellSev}
                        fields={fieldsOf(c.code)}
                        messages={rowMessages.get(c.code) ?? []}
                        onEnter={enterNext}
                      />
                    </div>
                  ))}
                  {!readOnly && props.onAddRow && (
                    <Button
                      variant="outline"
                      onClick={() => props.onAddRow?.(q.row.code)}
                    >
                      <Plus className="size-4" /> Qator qo&apos;shish
                    </Button>
                  )}
                </div>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2 border-t bg-card px-4 py-3 md:px-6">
            <Button
              variant="outline"
              size="lg"
              disabled={index === 0}
              onClick={() => go(index - 1)}
            >
              <ArrowLeft /> Oldingi
            </Button>
            <span className="mx-auto hidden text-[12px] text-muted-foreground md:inline">
              Enter — saqlab keyingisiga · Alt + ← / → — savollar orasida
            </span>
            {index < total - 1 ? (
              <Button
                size="lg"
                className="min-w-36"
                onClick={() => go(index + 1)}
              >
                Keyingi <ArrowRight />
              </Button>
            ) : (
              <Button size="lg" className="min-w-36" onClick={() => go(total)}>
                <ClipboardCheck /> Ko&apos;rib chiqish
              </Button>
            )}
          </div>
        </div>
      ) : (
        <div className="flex min-h-0 flex-1 flex-col gap-3">
          <div className="flex flex-wrap items-center gap-3 rounded-xl border bg-[var(--tone-blue-bg,var(--secondary))] px-4 py-3">
            <ClipboardCheck className="size-5 shrink-0 text-primary" />
            <div className="min-w-60 flex-1 basis-80 text-[13.5px]">
              <div className="font-semibold">
                Hamma savollar bitta sahifada — tekshirib chiqing
              </div>
              <div className="text-muted-foreground">
                {doneCount === total
                  ? "Barcha savollarga javob berilgan. Kerak bo'lsa shu yerda tahrirlang yoki yuboring."
                  : `${total - doneCount} ta savol to'ldirilmagan. Shu yerda to'ldirishingiz yoki savolga qaytishingiz mumkin.`}
              </div>
            </div>
            <div className="ml-auto flex flex-wrap items-center gap-2">
              <Button variant="outline" onClick={() => go(total - 1)}>
                <ArrowLeft /> Savollarga qaytish
              </Button>
              {firstOpen >= 0 && (
                <Button variant="outline" onClick={() => go(firstOpen)}>
                  To&apos;ldirilmaganiga o&apos;tish
                </Button>
              )}
              {!readOnly && props.onSubmitRequest && (
                <Button
                  className="min-w-32"
                  disabled={Boolean(props.submitBlockedReason)}
                  title={props.submitBlockedReason ?? undefined}
                  onClick={props.onSubmitRequest}
                >
                  <Send /> {props.submitLabel ?? "Yuborish"}
                </Button>
              )}
            </div>
          </div>
          <ReportForm {...props} className="min-h-0 flex-1" />
        </div>
      )}
    </div>
  );
}

function SlideRow(
  p: FormFillProps & {
    rowCode: string;
    fields: ReturnType<ReturnType<typeof useFormIndex>["fieldsOf"]>;
    messages: { sev: string; text: string }[];
    commentsByCell: ReturnType<typeof useFormIndex>["commentsByCell"];
    attachmentsByRow: ReturnType<typeof useFormIndex>["attachmentsByRow"];
    cellSev: ReturnType<typeof useFormIndex>["cellSev"];
    onEnter?: () => void;
  },
) {
  const { rowCode: code, fields } = p;
  if (!fields.length && !p.messages.length) return null;
  return (
    <div className="space-y-3">
      {fields.length > 0 && (
        <div className="flex flex-wrap items-start gap-x-5 gap-y-4">
          {fields.map((c) => (
            <Field
              key={c.path}
              size="lg"
              row={code}
              col={c}
              model={p.model}
              value={p.values[code]?.[c.path]}
              resolvedValue={p.resolved[code]?.[c.path]}
              showLabel={
                fields.length > 1 ||
                (!GENERIC_LABELS.has(c.node.label) &&
                  c.node.label !== p.model.rowByCode.get(code)?.node.label)
              }
              sev={p.cellSev.get(`${code}/${c.path}`)}
              highlighted={p.highlight?.has(`${code}/${c.path}`)}
              attachments={p.attachmentsByRow.get(code) ?? 0}
              comments={p.commentsByCell.get(`${code}/${c.path}`) ?? []}
              readOnly={p.readOnly}
              canComment={p.canComment}
              onEnter={p.onEnter}
              onChange={p.onChange}
              onAttach={p.onAttach}
              onContextAction={p.onContextAction}
            />
          ))}
        </div>
      )}
      {p.messages.length > 0 && (
        <ul className="space-y-1">
          {p.messages.map((m, i) => (
            <li
              key={i}
              className={cn(
                "text-[13px]",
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
    </div>
  );
}
