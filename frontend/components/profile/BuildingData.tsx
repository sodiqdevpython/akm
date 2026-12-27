"use client";

// Tashkilot profili → «Bino va jihozlar»: tashkilotga biriktirilgan «Bino» shakli ma'lumotlari va import qilingan
// savolnomalar (backend docs/org-building-spec.md). Ma'lumot «Bino» hisoboti qabul qilinganda yangilanadi, yangi
// «Bino» hisoboti esa shu ma'lumot bilan oldindan to'ldirilgan holda ochiladi. Boshqaruvchi yoki AKMning o'zi (`canEdit`) uch joyda
// tahrirlaydi: qo'shimcha maydonlar, shakl qiymatlari, savolnoma — har biri alohida saqlanadi.

import { useEffect, useMemo, useState } from "react";
import { ChevronDown, FileText, Loader2, Pencil, Plus } from "lucide-react";
import { toast } from "sonner";
import type { CellValue, ColumnNode, ReportTemplate } from "@/types";
import { Button } from "@/components/ui/button";
import { FormEditor, SectionsEditor } from "@/components/profile/BuildingEditor";
import { cn } from "@/lib/utils";
import { fmtDateTime } from "@/lib/format";
import { getModel } from "@/lib/validation";
import { cellKind, cellValueType, flattenRows } from "@/lib/validation/model";
import { useTemplates } from "@/services/hooks";
import {
  fetchOrgBuilding,
  saveOrgBuilding,
  type OrgBuilding,
  type OrgBuildingPatch,
  type OrgQuestionnaire,
} from "@/services/orgBuilding";

const FORM_CODE = "BINO";

type Leaf = { path: string; label: string; column: ColumnNode };

function leaves(columns: ColumnNode[], prefix = "", parent = ""): Leaf[] {
  return columns.flatMap((c) => {
    const path = `${prefix}${c.key}`;
    const label = parent ? `${parent} — ${c.label}` : c.label;
    return c.children?.length
      ? leaves(c.children, `${path}.`, label)
      : [{ path, label, column: c }];
  });
}

/** E'lon qilingan (bo'lmasa — eng oxirgi) «Bino» shakli */
function pickTemplate(all: ReportTemplate[]): ReportTemplate | null {
  const same = all.filter((t) => t.code === FORM_CODE);
  const published = same.filter((t) => t.status === "published");
  return (
    [...(published.length ? published : same)].sort(
      (a, b) => b.version - a.version,
    )[0] ?? null
  );
}

function show(value: CellValue | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "number") {
    // yil va kichik sonlar — guruhlarga ajratilmaydi (1959, 2016)
    if (Number.isInteger(value) && Math.abs(value) < 10_000)
      return String(value);
    return value
      .toLocaleString("ru-RU", { maximumFractionDigits: 2 })
      .replace(/ /g, " ");
  }
  if (typeof value === "boolean") return value ? "Ha" : "Yo'q";
  if (Array.isArray(value)) return value.join(", ");
  return String(value);
}

function Section({
  title,
  description,
  children,
  stacked,
}: {
  title: string;
  description?: string;
  children: React.ReactNode;
  stacked?: boolean;
}) {
  return (
    <section
      className={cn(
        "grid min-w-0 gap-4 border-b px-4 py-5 last:border-b-0 sm:px-6 sm:py-6",
        !stacked && "xl:grid-cols-[minmax(0,220px)_minmax(0,1fr)] xl:gap-8",
      )}
    >
      <div className="min-w-0">
        <h3 className="text-[16px] leading-6 font-semibold tracking-[-0.01em]">
          {title}
        </h3>
        {description && (
          <p className="mt-1 text-[13.5px] leading-snug text-muted-foreground">
            {description}
          </p>
        )}
      </div>
      <div className="min-w-0">{children}</div>
    </section>
  );
}

function RowsTable({ section, caption }: { section: OrgQuestionnaire["sections"][number]; caption: string }) {
  return (
    <table className="w-full text-[13px]">
      {caption && (
        <caption className="bg-[var(--color-subtle)] px-3 py-1.5 text-left text-[12.5px] font-semibold">
          {caption}
        </caption>
      )}
      <tbody>
        {section.rows.map(([label, value], j) => (
          <tr key={j} className="border-t">
            <th
              scope="row"
              className="w-[45%] px-3 py-1.5 text-left align-top font-normal break-words text-muted-foreground"
            >
              {label}
            </th>
            <td className="px-3 py-1.5 align-top break-words whitespace-pre-line">
              {value || "—"}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function EditButton({
  onClick,
  disabled,
  label,
  children,
}: {
  onClick: () => void;
  disabled: boolean;
  label: string;
  children?: React.ReactNode;
}) {
  return (
    <Button
      variant="outline"
      size="sm"
      onClick={onClick}
      disabled={disabled}
      aria-label={label}
      title={disabled ? "Avval ochiq tahrirni saqlang yoki bekor qiling" : undefined}
      className="shrink-0"
    >
      {children ?? (
        <>
          <Pencil /> Tahrirlash
        </>
      )}
    </Button>
  );
}

export function BuildingData({
  orgId,
  stacked,
  canEdit,
  confirm,
  onSaved,
}: {
  orgId: string;
  stacked?: boolean;
  /** boshqaruvchi yoki AKMning o'zi: tahrirlash va yangi maydon qo'shish */
  canEdit?: boolean;
  /** AKM: saqlashdan oldin to'g'rilikni tasdiqlaydi */
  confirm?: () => Promise<boolean>;
  onSaved?: () => void;
}) {
  // javob qaysi tashkilotniki — boshqa tashkilotga o'tilganda eski ma'lumot ko'rinmaydi (yuklanmoqda holati)
  const [loaded, setLoaded] = useState<{ orgId: string; data: OrgBuilding | null; failed: boolean } | null>(null);
  const templates = useTemplates();
  const template = useMemo(() => pickTemplate(templates), [templates]);

  useEffect(() => {
    let alive = true;
    fetchOrgBuilding(orgId)
      .then((data) => {
        if (alive) setLoaded({ orgId, data, failed: false });
      })
      .catch(() => {
        if (alive) setLoaded({ orgId, data: null, failed: true });
      });
    return () => {
      alive = false;
    };
  }, [orgId]);
  // ochiq tahrir: "form" — shakl, "manual" — qo'shimcha maydonlar, aks holda savolnoma id'si (bir vaqtda bittasi)
  const [editing, setEditing] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const save = async (patch: OrgBuildingPatch) => {
    if (confirm && !(await confirm())) return;
    setBusy(true);
    try {
      const next = await saveOrgBuilding(orgId, confirm ? { ...patch, confirmed: true } : patch);
      setLoaded({ orgId, data: next, failed: false });
      setEditing(null);
      toast.success(confirm ? "Saqlandi va tasdiqlandi" : "Saqlandi");
      onSaved?.();
    } catch (e) {
      // kiritilgani ekranda qoladi — foydalanuvchi qayta urinishi yoki ko'chirib olishi mumkin
      toast.error(e instanceof Error ? e.message : "Saqlab bo'lmadi", { duration: 8000 });
    } finally {
      setBusy(false);
    }
  };
  const cancel = () => {
    setEditing(null);
    // boshqa birov o'zgartirgan bo'lishi mumkin (409) — eng yangi holat; kelguncha qayta tahrir ochilmaydi,
    // aks holda eski mazmun yangi versiya ustiga yozilib ketardi
    setBusy(true);
    fetchOrgBuilding(orgId)
      .then((next) => setLoaded({ orgId, data: next, failed: false }))
      .catch(() => undefined)
      .finally(() => setBusy(false));
  };
  const locked = editing !== null || busy;
  const current = loaded?.orgId === orgId ? loaded : null;
  const data = current ? current.data : undefined;
  const failed = Boolean(current?.failed);

  // qatorlar: shakldagi tartibda; har qatorda faqat yoqilgan (fayl emas) ustunlar; ustunsiz qator — bo'lim sarlavhasi
  const rows = useMemo(() => {
    if (!template) return [];
    const cols = leaves(template.columns).filter(
      (l) => l.column.valueType !== "file",
    );
    const disabled = new Set(template.disabledCells ?? []);
    return flattenRows(template.rows)
      .map((r) => ({
        code: r.code,
        label: r.node.label,
        depth: r.depth,
        cols: cols.filter((c) => !disabled.has(`${r.code}/${c.path}`)),
        isLeaf: r.isLeaf,
      }))
      .filter((r) => r.cols.length > 0 || !r.isLeaf);
  }, [template]);
  // tahrirda — faqat qo'lda kiritiladigan kataklar (hisoblanadigani emas), turi hisobot jadvalidagi bilan bir xil
  const formRows = useMemo(() => {
    if (!template) return [];
    const model = getModel(template);
    return rows
      .map((r) => ({
        code: r.code,
        label: r.label,
        depth: r.depth,
        isLeaf: r.isLeaf,
        cells: r.cols
          .filter((c) => !["computed", "disabled"].includes(cellKind(model, r.code, c.path)))
          .map((c) => ({ ...c, type: cellValueType(model, r.code, c.path) })),
      }))
      .filter((r) => r.cells.length > 0 || !r.isLeaf);
  }, [template, rows]);

  if (data === undefined) {
    return (
      <Section
        stacked={stacked}
        title="Bino ma'lumotlari"
        description="Yuklanmoqda…"
      >
        <Loader2
          className="size-5 animate-spin text-muted-foreground"
          aria-label="Yuklanmoqda"
        />
      </Section>
    );
  }
  if (data === null) {
    return failed ? (
      <Section stacked={stacked} title="Bino ma'lumotlari">
        <p className="text-[13px] text-muted-foreground">
          Ma&apos;lumotni yuklab bo&apos;lmadi.
        </p>
      </Section>
    ) : null;
  }

  const record = data.forms[FORM_CODE];
  const values = record?.values ?? {};
  const filled = Object.values(values).reduce(
    (n, cols) => n + Object.keys(cols ?? {}).length,
    0,
  );
  const sourceText = record
    ? record.source === "report"
      ? `Qabul qilingan «Bino» hisobotidan: «${record.note}»`
      : record.source === "manual"
        ? `Qo'lda kiritgan: ${record.note}`
        : `Bino savolnomasidan: ${record.note}`
    : null;
  const manual = data.questionnaires.find((q) => q.manual);
  const manualSections = manual?.sections.filter((s) => s.rows.length > 0) ?? [];
  const documents = data.questionnaires.filter((q) => !q.manual);

  return (
    <>
      {(canEdit || manualSections.length > 0) && (
        <Section
          stacked={stacked}
          title="Qo'shimcha maydonlar"
          description="Shaklda ham, savolnomada ham yo'q ma'lumotlar: nomi va qiymati qo'lda yoziladi."
        >
          {editing === "manual" ? (
            <SectionsEditor
              manual
              busy={busy}
              sections={manualSections}
              onCancel={cancel}
              onSave={(sections) =>
                save({ questionnaire: { id: manual?.id ?? null, version: manual?.version ?? 0, sections } })
              }
            />
          ) : manualSections.length > 0 ? (
            <>
              <div className="mb-3 flex items-start justify-between gap-3">
                <p className="text-[13px] text-muted-foreground">
                  {manual?.editedBy}
                  {manual?.editedAt ? ` · ${fmtDateTime(manual.editedAt)}` : ""}
                </p>
                {canEdit && (
                  <EditButton
                    label="Qo'shimcha maydonlarni tahrirlash"
                    disabled={locked}
                    onClick={() => setEditing("manual")}
                  />
                )}
              </div>
              <div className="overflow-hidden rounded-xl border [&>table:first-child_tr:first-child]:border-t-0">
                {manualSections.map((s, i) => (
                  <RowsTable key={i} section={s} caption={s.title} />
                ))}
              </div>
            </>
          ) : (
            <div className="flex flex-col items-center gap-3 rounded-xl border border-dashed p-4 text-center text-[13px] text-muted-foreground">
              Hozircha qo&apos;shimcha maydon yo&apos;q.
              <EditButton
                label="Maydon qo'shish"
                disabled={locked}
                onClick={() => setEditing("manual")}
              >
                <Plus /> Maydon qo&apos;shish
              </EditButton>
            </div>
          )}
        </Section>
      )}

      <Section
        stacked={stacked}
        title="Bino ma'lumotlari"
        description="«Bino» shakli bo'yicha. Yangi «Bino» hisoboti shu ma'lumotlar bilan oldindan to'ldiriladi; hisobot qabul qilinganda bu yer yangilanadi."
      >
        {record ? (
          <div className="mb-3 flex items-start justify-between gap-3">
            <p className="text-[13px] text-muted-foreground">
              {sourceText}
              {record.updatedAt
                ? ` · ${fmtDateTime(record.updatedAt)}`
                : ""} · {filled} ta qiymat
            </p>
            {canEdit && template && editing !== "form" && (
              <EditButton
                label="Bino ma'lumotlarini tahrirlash"
                disabled={locked}
                onClick={() => setEditing("form")}
              />
            )}
          </div>
        ) : editing !== "form" ? (
          <div className="mb-3 flex flex-col items-center gap-3 rounded-xl border border-dashed p-4 text-center text-[13px] text-muted-foreground">
            Hali kiritilmagan — birinchi «Bino» hisoboti qabul qilinganda shu
            yerda paydo bo&apos;ladi.
            {canEdit && template && (
              <EditButton
                label="Bino ma'lumotlarini qo'lda kiritish"
                disabled={locked}
                onClick={() => setEditing("form")}
              >
                <Pencil /> Qo&apos;lda kiritish
              </EditButton>
            )}
          </div>
        ) : null}
        {editing === "form" && template && (
          <FormEditor
            rows={formRows}
            values={values}
            busy={busy}
            onCancel={cancel}
            onSave={(next) =>
              save({ form: { code: FORM_CODE, version: record?.version ?? 0, values: next } })
            }
          />
        )}
        {record && !template && (
          <dl className="grid gap-1 text-[13.5px]">
            {Object.entries(values).map(([row, cols]) =>
              Object.entries(cols ?? {}).map(([col, v]) => (
                <div key={`${row}/${col}`} className="flex gap-2">
                  <dt className="text-muted-foreground">
                    {row} / {col}
                  </dt>
                  <dd className="font-medium">{show(v)}</dd>
                </div>
              )),
            )}
          </dl>
        )}
        {record && template && editing !== "form" && (
          <div className="overflow-hidden rounded-xl border">
            <table className="w-full text-[13.5px]">
              <tbody>
                {rows.map((r) =>
                  r.cols.length === 0 ? (
                    <tr key={r.code} className="bg-[var(--color-subtle)]">
                      <th
                        colSpan={2}
                        scope="colgroup"
                        className="px-3 py-2 text-left text-[12.5px] font-semibold"
                      >
                        {r.code}. {r.label}
                      </th>
                    </tr>
                  ) : (
                    <tr key={r.code} className="border-t first:border-t-0">
                      <th
                        scope="row"
                        className="w-[55%] px-3 py-2 text-left align-top font-normal text-muted-foreground"
                        style={{ paddingLeft: 12 + r.depth * 14 }}
                      >
                        {r.code}. {r.label}
                      </th>
                      <td className="px-3 py-2 align-top">
                        {r.cols.length === 1 ? (
                          <span
                            className={cn(
                              values[r.code]?.[r.cols[0].path] === undefined
                                ? "text-[var(--color-text-faint)]"
                                : "font-medium",
                            )}
                          >
                            {show(values[r.code]?.[r.cols[0].path])}
                            {r.cols[0].column.unit &&
                            values[r.code]?.[r.cols[0].path] !== undefined
                              ? ` ${r.cols[0].column.unit}`
                              : ""}
                          </span>
                        ) : (
                          <ul className="space-y-0.5">
                            {r.cols.map((c) => (
                              <li key={c.path}>
                                <span className="text-muted-foreground">
                                  {c.label}:{" "}
                                </span>
                                <span
                                  className={cn(
                                    values[r.code]?.[c.path] === undefined
                                      ? "text-[var(--color-text-faint)]"
                                      : "font-medium",
                                  )}
                                >
                                  {show(values[r.code]?.[c.path])}
                                </span>
                              </li>
                            ))}
                          </ul>
                        )}
                      </td>
                    </tr>
                  ),
                )}
              </tbody>
            </table>
          </div>
        )}
      </Section>

      {documents.length > 0 && (
        <Section
          stacked={stacked}
          title="Bino savolnomasi"
          description="Hududdan kelgan savolnoma — hujjatda qanday yozilgan bo'lsa, shunday (faqat to'ldirilgan qatorlar)."
        >
          <div className="space-y-3">
            {documents.map((q) => (
              <details
                key={q.id}
                className="group rounded-xl border"
                open={documents.length === 1}
              >
                <summary className="flex cursor-pointer list-none items-center gap-2 px-3 py-2.5 text-[13.5px] font-medium">
                  <FileText className="size-4 shrink-0 text-muted-foreground" />
                  <span className="min-w-0 flex-1 truncate">{q.source}</span>
                  <span className="shrink-0 text-[12px] font-normal text-muted-foreground">
                    {q.sections.reduce((n, s) => n + s.rows.length, 0)} ta qator
                  </span>
                  <ChevronDown className="size-4 shrink-0 text-muted-foreground transition-transform group-open:rotate-180" />
                </summary>
                <div className="border-t">
                  {editing !== q.id && (canEdit || q.editedAt) && (
                    <div className="flex items-center justify-between gap-3 px-3 py-2">
                      <p className="text-[12.5px] text-muted-foreground">
                        {q.editedAt
                          ? `Tahrirlangan: ${q.editedBy ?? ""} · ${fmtDateTime(q.editedAt)}`
                          : ""}
                      </p>
                      {canEdit && (
                        <EditButton
                          label={`${q.source} savolnomasini tahrirlash`}
                          disabled={locked}
                          onClick={() => setEditing(q.id)}
                        />
                      )}
                    </div>
                  )}
                  {editing === q.id ? (
                    <div className="p-3">
                      <SectionsEditor
                        busy={busy}
                        sections={q.sections}
                        onCancel={cancel}
                        onSave={(sections) =>
                          save({ questionnaire: { id: q.id, version: q.version, sections } })
                        }
                      />
                    </div>
                  ) : (
                    q.sections.map((s, i) => (
                      <RowsTable
                        key={`${s.title}-${i}`}
                        section={s}
                        caption={s.title || "Bo'limsiz"}
                      />
                    ))
                  )}
                </div>
              </details>
            ))}
          </div>
        </Section>
      )}
    </>
  );
}
