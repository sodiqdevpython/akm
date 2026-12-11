"use client";

// Tashkilot profili → «Bino va jihozlar»: tashkilotga biriktirilgan «Bino» shakli ma'lumotlari va import qilingan
// savolnomalar (backend docs/org-building-spec.md). Faqat o'qish: ma'lumot «Bino» hisoboti qabul qilinganda
// yangilanadi, yangi «Bino» hisoboti esa shu ma'lumot bilan oldindan to'ldirilgan holda ochiladi.

import { useEffect, useMemo, useState } from "react";
import { ChevronDown, FileText, Loader2 } from "lucide-react";
import type { CellValue, ColumnNode, ReportTemplate } from "@/types";
import { cn } from "@/lib/utils";
import { fmtDateTime } from "@/lib/format";
import { flattenRows } from "@/lib/validation/model";
import { useTemplates } from "@/services/hooks";
import { fetchOrgBuilding, type OrgBuilding } from "@/services/orgBuilding";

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

export function BuildingData({
  orgId,
  stacked,
}: {
  orgId: string;
  stacked?: boolean;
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
      : `Bino savolnomasidan: ${record.note}`
    : null;

  return (
    <>
      <Section
        stacked={stacked}
        title="Bino ma'lumotlari"
        description="«Bino» shakli bo'yicha. Yangi «Bino» hisoboti shu ma'lumotlar bilan oldindan to'ldiriladi; hisobot qabul qilinganda bu yer yangilanadi."
      >
        {record ? (
          <p className="mb-3 text-[13px] text-muted-foreground">
            {sourceText}
            {record.updatedAt
              ? ` · ${fmtDateTime(record.updatedAt)}`
              : ""} · {filled} ta qiymat
          </p>
        ) : (
          <p className="mb-3 rounded-xl border border-dashed p-4 text-center text-[13px] text-muted-foreground">
            Hali kiritilmagan — birinchi «Bino» hisoboti qabul qilinganda shu
            yerda paydo bo&apos;ladi.
          </p>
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
        {record && template && (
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

      {data.questionnaires.length > 0 && (
        <Section
          stacked={stacked}
          title="Bino savolnomasi"
          description="Hududdan kelgan savolnoma — hujjatda qanday yozilgan bo'lsa, shunday (faqat to'ldirilgan qatorlar)."
        >
          <div className="space-y-3">
            {data.questionnaires.map((q) => (
              <details
                key={q.source}
                className="group rounded-xl border"
                open={data.questionnaires.length === 1}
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
                  {q.sections.map((s, i) => (
                    <table
                      key={`${s.title}-${i}`}
                      className="w-full text-[13px]"
                    >
                      <caption className="bg-[var(--color-subtle)] px-3 py-1.5 text-left text-[12.5px] font-semibold">
                        {s.title || "Bo'limsiz"}
                      </caption>
                      <tbody>
                        {s.rows.map(([label, value], j) => (
                          <tr key={j} className="border-t">
                            <th
                              scope="row"
                              className="w-[45%] px-3 py-1.5 text-left align-top font-normal text-muted-foreground"
                            >
                              {label}
                            </th>
                            <td className="px-3 py-1.5 align-top break-words whitespace-pre-line">
                              {value}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  ))}
                </div>
              </details>
            ))}
          </div>
        </Section>
      )}
    </>
  );
}
