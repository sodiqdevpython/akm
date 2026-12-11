"use client";

// A3 (AKM to'ldirish) va B6 (boshqaruvchi ko'rib chiqishi) uchun umumiy ish maydoni.

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowLeft,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  ChevronsLeft,
  ChevronsRight,
  Clock,
  Cloud,
  CopyCheck,
  Columns2,
  History,
  ListChecks,
  Loader2,
  Lock,
  MessageSquare,
  MessageSquareText,
  Paperclip,
  RotateCcw,
  Save,
  Send,
  ShieldAlert,
  Zap,
} from "lucide-react";
import { toast } from "sonner";
import type { Finding, Justification, RowNode } from "@/types";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Switch } from "@/components/ui/switch";
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { ReportGrid, type ContextAction } from "@/components/grid/ReportGrid";
import { useReportEditor } from "@/components/grid/useReportEditor";
import { FindingsPanel } from "@/components/validation/FindingsPanel";
import { PyramidView } from "@/components/validation/PyramidView";
import { ScoreChip } from "@/components/validation/ScoreGauge";
import {
  ScoreBadge,
  SeverityBadge,
  StatusBadge,
  STATUS_DOT,
  TONE,
} from "@/components/common/badges";
import { ErrorState, PageSkeleton } from "@/components/common/states";
import {
  AttachmentsDialog,
  CellHistoryDialog,
  ExcelImportDialog,
  PrefillDialog,
  TextDialog,
} from "./dialogs";
import { SubmitDialog } from "./SubmitDialog";
import { Timeline } from "./Timeline";
import { ReturnDialog } from "./ReturnDialog";
import {
  useCampaign,
  useCampaigns,
  useCurrentOrg,
  useOrg,
  useOrgSubmissions,
  useSource,
  useSubmission,
} from "@/services/hooks";
import {
  effectiveDeadline,
  pendingJustifications,
  reportsApi,
  reviewApi,
} from "@/services/api";
import { queueNeighbor, reviewQueue } from "@/services/campaignStats";
import { deleteFile, isFileRef, putFile } from "@/services/fileStore";
import { previousValues, subScore } from "@/services/evaluation";
import { deadlineInfo, fmtDateTime, fmtTime } from "@/lib/format";
import { periodTitle, periodShort } from "@/lib/periods";
import { stripTemplate, type PyramidNode } from "@/lib/validation";
import { justificationState } from "@/lib/scoring";
import { FormFill } from "./FormSlides";
import {
  buildPrefill,
  fetchPrefillSource,
  type PrefillPlan,
  type PrefillSource,
} from "@/services/prefill";

export function ReportWorkspace({
  subId,
  mode,
}: {
  subId: string;
  mode: "akm" | "manager" | "leader";
}) {
  const router = useRouter();
  const sub = useSubmission(subId);
  const src = useSource();
  const campaign = useCampaign(sub?.campaignId);
  const org = useOrg(sub?.orgId);
  const template = sub ? (src.template(sub.templateId) ?? null) : null;
  const siblings = useOrgSubmissions(sub?.campaignId, sub?.orgId);
  const myOrg = useCurrentOrg();
  // AKM faqat o'z tashkilotining hisobotini ko'radi
  const foreign =
    mode === "akm" && Boolean(sub && myOrg && sub.orgId !== myOrg.id);

  const lockedStatus = sub
    ? ["submitted", "in_review", "accepted", "missed"].includes(sub.status)
    : true;
  const readOnly =
    mode !== "akm" ||
    foreign ||
    lockedStatus ||
    campaign?.status !== "published";
  const canComment = mode === "manager" || (mode === "akm" && !readOnly);
  const [accepting, setAccepting] = useState(false);
  const ed = useReportEditor(sub, readOnly);

  const [panel, setPanel] = useState<"findings" | "pyramid" | "history">(
    "findings",
  );
  const [panelOpen, setPanelOpen] = useState(true);
  const [mobilePanel, setMobilePanel] = useState(false);
  const [focus, setFocus] = useState<{
    row: string;
    col: string;
    nonce: number;
  } | null>(null);
  const [highlight, setHighlight] = useState<Set<string>>(new Set());
  const [activeNode, setActiveNode] = useState<string | null>(null);
  const [showPrev, setShowPrev] = useState(mode === "manager");
  const [dialog, setDialog] = useState<
    | null
    | {
        kind: "comment" | "na" | "longtext" | "history";
        row: string;
        col: string;
      }
    | { kind: "attach"; row: string | null }
    | { kind: "import" }
    | { kind: "submit" }
    | { kind: "return" }
    | { kind: "prefill" }
  >(null);

  /* ── AKM: oldingi (shu turdagi) hisobotdan to'ldirish — manba bo'lsagina tugma ko'rinadi ── */
  const [prefill, setPrefill] = useState<PrefillSource | null>(null);
  const [prefillPlan, setPrefillPlan] = useState<PrefillPlan | null>(null);
  const canPrefill = mode === "akm" && !readOnly;
  useEffect(() => {
    if (!canPrefill || !subId) return;
    let alive = true;
    fetchPrefillSource(subId)
      .catch(() => null)
      .then((source) => {
        if (alive) setPrefill(source);
      });
    return () => {
      alive = false;
    };
  }, [canPrefill, subId]);

  const fromOrg = prefill?.kind === "organization";
  const applyPlan = (plan: PrefillPlan, auto: boolean) => {
    const { dynamicRows: dyn, values } = plan;
    ed.setDynamicRows(dyn, (v) => {
      for (const k of Object.keys(v)) delete v[k];
      Object.assign(v, structuredClone(values));
    });
    const what = fromOrg ? "tashkilot binosi ma'lumotlaridan" : "oldingi hisobotdan";
    toast.success(
      auto
        ? `Hisobot ${what} oldindan to'ldirildi (${plan.cells} ta katak)`
        : `${plan.cells} ta katak ${what} to'ldirildi`,
      {
        description:
          "Har bir savolni tekshirib, faqat o'zgarganlarini tuzating va yuboring.",
        action: { label: "Bekor qilish", onClick: () => ed.undo() },
        duration: 10_000,
      },
    );
  };

  // bog'langan shakl («Bino»): boshlanmagan, bo'sh hisobot ochilganda oldingi ma'lumot o'zi qo'yiladi (avtosaqlash
  // saqlaydi) — AKM faqat o'zgarganini tuzatib yuboradi (backend docs/org-building-spec.md 5-bo'lim)
  const autoPrefilled = useRef<string | null>(null);
  useEffect(() => {
    if (!prefill?.auto || !template || !ed.working || sub?.status !== "not_started") return;
    if (autoPrefilled.current === subId) return;
    autoPrefilled.current = subId;
    const empty = Object.values(ed.working.values).every((cols) =>
      Object.values(cols ?? {}).every((v) => v === null || v === undefined || v === ""),
    );
    if (!empty) return;
    const plan = buildPrefill(template, ed.working, prefill);
    if (plan.cells > 0) applyPlan(plan, true);
    // applyPlan — har renderda yangi; faqat manba / ishchi nusxa tayyor bo'lganda bir marta
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [prefill, template, ed.working, sub?.status, subId]);

  /* ── boshqaruvchi: navbat, qabul shartlari, klaviatura ── */
  const campaigns = useCampaigns();
  // navbat tartibi "Kelgan hisobotlar"dagi kabi — eng eskisi birinchi
  const queue = useMemo(
    () => (mode === "manager" ? reviewQueue(src, campaigns) : []),
    [mode, src, campaigns],
  );
  const queuePos = queue.findIndex((s) => s.id === subId);
  const nextInQueue = queueNeighbor(queue, subId, 1);
  const prevInQueue = queueNeighbor(queue, subId, -1);
  const reviewable = sub?.status === "submitted" || sub?.status === "in_review";
  // yopilgan e'londa AKM qayta yubora olmaydi — qaytarish yo'q, faqat qabul
  const canReturn =
    mode === "manager" && reviewable && campaign?.status === "published";
  // qabuldan keyin izoh qarori ballni o'zgartirmasligi uchun — avval izohlarga qaror beriladi
  const pendingJ = useMemo(
    () =>
      mode === "manager" && sub ? pendingJustifications(sub, ed.findings) : [],
    [mode, sub, ed.findings],
  );
  const canAccept = mode === "manager" && reviewable && pendingJ.length === 0;
  const [autoNext, setAutoNext] = useState(true);

  const openReview = useCallback(
    (id: string) => router.push(`/manager/review/${id}`),
    [router],
  );
  const showFindings = useCallback(() => {
    setPanel("findings");
    setPanelOpen(true);
    if (
      typeof window !== "undefined" &&
      window.matchMedia("(max-width: 1023px)").matches
    )
      setMobilePanel(true);
  }, []);

  const doAccept = useCallback(async () => {
    if (!sub || !canAccept || accepting) return;
    // keyingisi qabuldan oldin aniqlanadi — qabul qilingach joriy hisobot navbatdan chiqadi
    const target = autoNext ? nextInQueue : null;
    setAccepting(true);
    try {
      await reviewApi.accept(sub.id);
      toast.success(
        target
          ? "Hisobot qabul qilindi — keyingisi ochildi"
          : "Hisobot qabul qilindi",
      );
      if (target) openReview(target.id);
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setAccepting(false);
    }
  }, [sub, canAccept, accepting, autoNext, nextInQueue, openReview]);

  // klaviatura: A — qabul, R — qaytarish, J / K — navbatdagi keyingi / oldingi
  useEffect(() => {
    if (mode !== "manager") return;
    const onKey = (e: KeyboardEvent) => {
      if (
        e.defaultPrevented ||
        e.repeat ||
        e.ctrlKey ||
        e.metaKey ||
        e.altKey ||
        dialog
      )
        return;
      const t = e.target as HTMLElement | null;
      if (
        t &&
        (t.isContentEditable ||
          t.closest(
            'input, textarea, select, [role="textbox"], [role="combobox"]',
          ))
      )
        return;
      // ochiq oyna / menyu / panel bo'lsa — ularning o'z tugmalari
      if (
        document.querySelector(
          '[role="dialog"], [role="menu"], [role="listbox"]',
        )
      )
        return;
      const k = e.key.toLowerCase();
      if (k === "a") {
        if (canAccept) {
          e.preventDefault();
          void doAccept();
        } else if (reviewable && pendingJ.length) {
          toast.warning(
            `${pendingJ.length} ta izoh qaror kutmoqda — avval izohlarga qaror bering`,
          );
          showFindings();
        }
      } else if (k === "r") {
        if (canReturn) {
          e.preventDefault();
          setDialog({ kind: "return" });
        }
      } else if (k === "j" || k === "k") {
        const n = k === "j" ? nextInQueue : prevInQueue;
        if (n) {
          e.preventDefault();
          openReview(n.id);
        }
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [
    mode,
    dialog,
    canAccept,
    canReturn,
    reviewable,
    pendingJ.length,
    doAccept,
    showFindings,
    nextInQueue,
    prevInQueue,
    openReview,
  ]);

  const prev = useMemo(
    () => (sub ? previousValues(src, sub.id) : null),
    [src, sub],
  );
  const prevForGrid = prev
    ? {
        label: `${periodShort(prev.period)} (oldingi davr)`,
        values: prev.values,
      }
    : null;

  // asoslangan topilmalar: rad etilmagan va eskirmagan (izoh yozilgandan keyin qiymat o'zgarmagan) izohlar
  const justifiedKeys = useMemo(() => {
    const byKey = new Map(
      (sub?.justifications ?? []).map((j) => [j.findingKey, j]),
    );
    return new Set(
      ed.findings
        .filter((f) => {
          const st = justificationState(byKey.get(f.key), f);
          return st === "pending" || st === "accepted";
        })
        .map((f) => f.key),
    );
  }, [sub?.justifications, ed.findings]);
  const counts = useMemo(() => {
    const c = { block: 0, error: 0, warning: 0, info: 0 };
    for (const f of ed.findings) c[f.severity]++;
    return c;
  }, [ed.findings]);

  const goTo = useCallback((f: Finding) => {
    const cells = f.cells
      .filter((c) => c.startsWith(`${f.templateCode}:`))
      .map(stripTemplate);
    const first = f.where.includes("/") ? f.where : cells[0];
    if (!first) return;
    const [row, ...rest] = first.split("/");
    setHighlight(new Set(cells));
    setFocus({
      row,
      col: rest.join("/") || cells[0]?.split("/").slice(1).join("/") || "",
      nonce: Date.now(),
    });
    setMobilePanel(false);
  }, []);

  const onPyramid = useCallback(
    (n: PyramidNode) => {
      if (!ed.model) return;
      const row = ed.model.rowByCode.get(n.code);
      if (!row) return;
      const cols = n.issues.length
        ? n.issues.map((i) => i.col)
        : ed.model.leafColumns.filter((c) => !c.computed).map((c) => c.path);
      const cells = new Set<string>();
      for (const c of cols) {
        cells.add(`${n.code}/${c}`);
        for (const cc of row.childCodes) cells.add(`${cc}/${c}`);
      }
      setHighlight(cells);
      setActiveNode(n.code);
      setFocus({ row: n.code, col: cols[0], nonce: Date.now() });
    },
    [ed.model],
  );

  const onContext = (action: ContextAction, row: string, col: string) => {
    if (action === "na") setDialog({ kind: "na", row, col });
    else if (action === "comment") setDialog({ kind: "comment", row, col });
    else if (action === "history") setDialog({ kind: "history", row, col });
    else if (action === "clear") ed.setCell(row, col, null);
    else if (action === "copy_prev" && prev) {
      ed.setCell(row, col, prev.values[row]?.[col] ?? null);
      toast.success("Oldingi davr qiymati ko'chirildi");
    }
  };

  const addRow = (parentCode: string) => {
    if (!ed.working || !ed.model) return;
    const dyn = structuredClone(ed.working.dynamicRows ?? {});
    const list = (dyn[parentCode] ??= []);
    const parent = ed.model.rowByCode.get(parentCode);
    const existing = new Set(ed.model.rows.map((r) => r.code));
    let n = (parent?.childCodes.length ?? 0) + 1;
    let code =
      template?.kind === "plan_fact"
        ? String(ed.model.rows.filter((r) => r.dynamic).length + 1)
        : `${parentCode}.${n}`;
    while (existing.has(code))
      code =
        template?.kind === "plan_fact"
          ? `${Number(code) + 1}`
          : `${parentCode}.${++n}`;
    const node: RowNode = {
      code,
      label: template?.kind === "plan_fact" ? "Yangi tadbir" : "Yangi qator",
      dynamic: true,
    };
    list.push(node);
    ed.setDynamicRows(dyn, (v) => {
      if (template?.kind === "plan_fact") v[code] = { name: node.label };
    });
    toast.success(
      `Qator qo'shildi: ${code} — nomini ikki marta bosib o'zgartiring`,
    );
  };

  const removeRow = (code: string) => {
    if (!ed.working) return;
    const dyn = structuredClone(ed.working.dynamicRows ?? {});
    const strip = (nodes: RowNode[]): RowNode[] =>
      nodes
        .filter((n) => n.code !== code)
        .map((n) => (n.children ? { ...n, children: strip(n.children) } : n));
    for (const k of Object.keys(dyn)) dyn[k] = strip(dyn[k]);
    ed.setDynamicRows(dyn, (v) => {
      delete v[code];
    });
    // o'chirilgan qatorning dalil fayllari ham olib tashlanadi (kod keyin qayta ishlatilishi mumkin)
    for (const a of ed.attachments.filter((x) => x.rowCode === code))
      void reportsApi.removeAttachment(subId, a.id);
  };

  const renameRow = (code: string, label: string) => {
    if (!ed.working || !ed.model) return;
    if ((ed.model.rowByCode.get(code)?.node.label ?? "") === label) return;
    const dyn = structuredClone(ed.working.dynamicRows ?? {});
    const rename = (nodes: RowNode[]): RowNode[] =>
      nodes.map((n) =>
        n.code === code
          ? { ...n, label }
          : n.children
            ? { ...n, children: rename(n.children) }
            : n,
      );
    for (const k of Object.keys(dyn)) dyn[k] = rename(dyn[k]);
    ed.setDynamicRows(dyn, (v) => {
      if (template?.kind === "plan_fact") (v[code] ??= {}).name = label;
    });
  };

  if (!sub)
    return (
      <ErrorState
        title="Hisobot topilmadi"
        description="Havola noto'g'ri yoki hisobot o'chirilgan."
      />
    );
  if (foreign)
    return (
      <ErrorState
        title="Ruxsat yo'q"
        description="Bu hisobot boshqa tashkilotga tegishli."
      />
    );
  if (!template || !campaign || !org || !ed.working || !ed.model)
    return <PageSkeleton />;

  const deadline = effectiveDeadline(campaign, org.id);
  const dl = deadlineInfo(deadline);
  const returnedEvent = [...sub.history]
    .reverse()
    .find((h) => h.to === "returned");
  const managerComments = sub.comments.filter(
    (c) => c.kind === "manager" && !c.resolved,
  );
  const blockers = counts.block;
  const displayScore = lockedStatus
    ? subScore(src, sub)
    : (ed.score?.total ?? null);
  const settings = src.settings(campaign);
  const returnPenalty = sub.returnCount * settings.returnedForRevision.penalty;
  // qulflangan hisobotda subScore jarimani allaqachon hisobga olgan
  const expected =
    displayScore === null
      ? null
      : lockedStatus
        ? displayScore
        : Math.max(0, displayScore - returnPenalty);
  const backHref =
    mode === "akm"
      ? "/akm/reports"
      : mode === "manager"
        ? "/manager/inbox"
        : "/leader/dashboard";
  const hrefFor = (id: string) =>
    mode === "akm"
      ? `/akm/reports/${id}`
      : mode === "manager"
        ? `/manager/review/${id}`
        : `/leader/reports/${id}`;

  const sentCount = siblings.filter((s) =>
    ["submitted", "in_review", "accepted"].includes(s.status),
  ).length;
  // yuborish oynasi saqlangan holatni ko'rishi uchun avval avtosaqlash yakunlanadi
  const requestSubmit = async () => {
    if (blockers > 0) return;
    await ed.flushSave();
    setDialog({ kind: "submit" });
  };

  // reja tugma bosilganda hisoblanadi (joriy qiymatlar bilan), tasdiqlansa — shu reja qo'llanadi
  const openPrefill = () => {
    if (!prefill || !template || !ed.working) return;
    setPrefillPlan(buildPrefill(template, ed.working, prefill));
    setDialog({ kind: "prefill" });
  };

  const applyPrefill = () => {
    if (prefillPlan) applyPlan(prefillPlan, false);
  };


  const panelContent = (
    <Tabs
      value={panel}
      onValueChange={(v) => setPanel(v as typeof panel)}
      className="flex h-full min-h-0 flex-col gap-0"
    >
      <div className="border-b p-3">
        <TabsList className="grid h-9 w-full grid-cols-3 bg-secondary">
          <TabsTrigger value="findings" className="text-[13px]">
            Tekshiruv{" "}
            {ed.findings.length > 0 && (
              <span className="tabular text-muted-foreground">
                {ed.findings.length}
              </span>
            )}
          </TabsTrigger>
          <TabsTrigger value="pyramid" className="text-[13px]">
            Piramida
          </TabsTrigger>
          <TabsTrigger value="history" className="text-[13px]">
            Tarix
          </TabsTrigger>
        </TabsList>
      </div>
      <TabsContent value="findings" className="min-h-0 flex-1 overflow-y-auto">
        <FindingsPanel
          findings={ed.findings}
          model={ed.model}
          justifications={sub.justifications}
          impacts={ed.impacts}
          mode={
            mode === "akm"
              ? readOnly &&
                sub.status !== "submitted" &&
                sub.status !== "in_review"
                ? "readonly"
                : "akm"
              : // qabul qilingan / muddati o'tgan hisobot bo'yicha izoh qarorlari yakunlangan
                mode === "manager" &&
                  sub.status !== "accepted" &&
                  sub.status !== "missed"
                ? "manager"
                : "readonly"
          }
          onGoTo={goTo}
          canFix={!readOnly}
          onFix={(f) => {
            if (!f.autoFix || readOnly) return;
            ed.change(
              f.autoFix.patches.map((p) => ({
                row: p.row,
                col: p.col,
                value: p.value,
              })),
            );
            toast.success(`Tuzatildi: ${f.autoFix.label}`);
          }}
          onJustify={async (f, text) => {
            await ed.flushSave();
            await reportsApi.justify(sub.id, f, text);
            toast.success("Izoh saqlandi — boshqaruvchi ko'rib chiqadi");
          }}
          onDecide={async (j: Justification, accept, note) => {
            await reviewApi.decideJustification(sub.id, j.id, accept, note);
            toast.success(
              accept
                ? "Izoh qabul qilindi — ball qaytarildi"
                : "Izoh rad etildi",
            );
          }}
        />
      </TabsContent>
      <TabsContent value="pyramid" className="min-h-0 flex-1 overflow-y-auto">
        <PyramidView
          nodes={ed.pyramid}
          onHighlight={onPyramid}
          active={activeNode}
        />
      </TabsContent>
      <TabsContent value="history" className="min-h-0 flex-1 overflow-y-auto">
        <Timeline sub={sub} template={template} />
      </TabsContent>
    </Tabs>
  );

  return (
    <div className="-m-4 flex h-[calc(100vh-var(--shell-offset))] flex-col bg-[var(--color-subtle)] md:-m-6">
      {/* sarlavha / asboblar paneli */}
      <div className="border-b bg-card px-3 py-3 md:px-5">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
          <div className="flex min-w-[min(100%,22rem)] flex-1 items-center gap-3">
            <Button
              variant="outline"
              size="icon-sm"
              onClick={() => router.push(backHref)}
              aria-label="Orqaga"
              className="shrink-0"
            >
              <ArrowLeft />
            </Button>
            <span className="hidden size-10 shrink-0 items-center justify-center rounded-full bg-[var(--color-primary-soft)] text-[12.5px] font-semibold text-[var(--color-primary-hex)] tabular sm:flex">
              {template.code}
            </span>
            <div className="min-w-0 flex-1">
              <div className="flex min-w-0 items-center gap-2">
                <span className="shrink-0 text-[13px] font-semibold text-[var(--color-primary-hex)] tabular sm:hidden">
                  {template.code}
                </span>
                <h1 className="min-w-0 truncate text-[16px] leading-6 font-semibold tracking-[-0.01em] md:text-[18px]">
                  {template.title}
                </h1>
                <StatusBadge status={sub.status} className="shrink-0" />
              </div>
              <div className="mt-1 flex min-w-0 flex-wrap items-center gap-1.5 text-[12.5px] text-muted-foreground">
                {mode !== "akm" && (
                  <span
                    className={cn(
                      "inline-flex h-[22px] items-center rounded-full px-2 text-[12px] font-medium",
                      TONE.blue,
                    )}
                  >
                    {org.shortName}
                  </span>
                )}
                <span className="min-w-0 truncate">
                  {/* nom odatda davrni o'z ichiga oladi ("2026-yil 1-yarim yillik hisoboti") — takrorlamaymiz */}
                  {campaign.title.includes(periodTitle(campaign.period))
                    ? campaign.title
                    : `${campaign.title} · ${periodTitle(campaign.period)}`}
                </span>
                <span
                  className={cn(
                    "inline-flex h-[22px] shrink-0 items-center gap-1 rounded-full px-2 text-[12px] font-medium tabular",
                    dl.tone === "overdue"
                      ? TONE.rose
                      : dl.tone === "soon"
                        ? TONE.amber
                        : "border bg-card text-muted-foreground",
                  )}
                >
                  <Clock className="size-3" /> muddat {fmtDateTime(deadline)}
                </span>
                {template.version > 1 && (
                  <span className="inline-flex h-[22px] items-center rounded-full border bg-card px-2 text-[12px]">
                    v{template.version}
                  </span>
                )}
              </div>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {!readOnly && (
              <span
                className="inline-flex h-8 items-center rounded-full bg-secondary px-2.5 text-[12.5px] text-muted-foreground sm:px-3"
                aria-live="polite"
              >
                {ed.saveState.state === "saving" ||
                ed.saveState.state === "dirty" ? (
                  <span className="inline-flex items-center gap-1.5">
                    <Loader2 className="size-3.5 animate-spin" />{" "}
                    <span className="hidden sm:inline">Saqlanmoqda…</span>
                  </span>
                ) : ed.saveState.state === "saved" ? (
                  <span className="inline-flex items-center gap-1.5 text-[var(--tone-green-fg)]">
                    <CheckCircle2 className="size-3.5" />{" "}
                    <span className="hidden sm:inline">Saqlandi</span>{" "}
                    {fmtTime(ed.saveState.at)}
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1.5">
                    <Cloud className="size-3.5" />{" "}
                    <span className="hidden sm:inline">
                      Avtosaqlash yoqilgan
                    </span>
                    <span className="sr-only sm:hidden">
                      Avtosaqlash yoqilgan
                    </span>
                  </span>
                )}
              </span>
            )}
            {(counts.block > 0 || counts.error > 0 || counts.warning > 0) && (
              <div className="flex items-center gap-1">
                {counts.block > 0 && (
                  <SeverityBadge severity="block" count={counts.block} />
                )}
                {counts.error > 0 && (
                  <SeverityBadge severity="error" count={counts.error} />
                )}
                {counts.warning > 0 && (
                  <SeverityBadge severity="warning" count={counts.warning} />
                )}
              </div>
            )}
            <ScoreChip
              score={expected}
              breakdown={ed.score}
              label={sub.status === "accepted" ? "Yakuniy ball" : undefined}
              // qulflangan hisobotda ham ko'rsatilgan ball qaytarilganlik jarimasi bilan — ayirmalar ro'yxatida ham ko'rinsin
              extra={
                returnPenalty
                  ? [
                      {
                        label: `Qaytarilganlik (${sub.returnCount}×)`,
                        value: returnPenalty,
                      },
                    ]
                  : undefined
              }
            />
            {ed.validationMs !== null && (
              <span
                className="hidden text-[11px] text-[var(--color-text-faint)] tabular 2xl:inline"
                title="Oxirgi tekshiruv davomiyligi"
              >
                <Zap className="mr-0.5 inline size-3 align-[-1px]" />
                {ed.validationMs.toFixed(0)} ms
              </span>
            )}
            <Button
              variant="outline"
              size="sm"
              className="lg:hidden"
              onClick={() => setMobilePanel(true)}
            >
              <ListChecks /> Tekshiruv
              {counts.block + counts.error > 0 && (
                <span className="inline-flex h-[18px] min-w-[18px] items-center justify-center rounded-full bg-[var(--color-error)] px-1.5 text-[11px] font-semibold text-white tabular">
                  {counts.block + counts.error}
                </span>
              )}
              {counts.block + counts.error === 0 && counts.warning > 0 && (
                <span className="inline-flex h-[18px] min-w-[18px] items-center justify-center rounded-full bg-[var(--tone-amber-bg)] px-1.5 text-[11px] font-semibold text-[var(--tone-amber-fg)] tabular">
                  {counts.warning}
                </span>
              )}
            </Button>
          </div>
        </div>
      </div>

      {mode === "akm" && sub.status === "returned" && returnedEvent && (
        <div className="px-2 pt-2 md:px-3 md:pt-3">
          <div className="flex items-start gap-3 rounded-2xl border border-[color-mix(in_oklab,var(--tone-amber-fg),transparent_75%)] bg-[var(--tone-amber-bg)] px-3 py-2.5 text-[var(--tone-amber-fg)] sm:px-4 sm:py-3">
            <span className="hidden size-9 shrink-0 items-center justify-center rounded-full bg-card/80 sm:flex">
              <RotateCcw className="size-4" />
            </span>
            <div className="min-w-0 flex-1 text-[12.5px] sm:text-[13px]">
              <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[13.5px] font-semibold sm:text-[14px]">
                <RotateCcw className="size-3.5 shrink-0 sm:hidden" />
                Hisobot qaytarildi — tuzatib qayta yuboring
                <span className="inline-flex h-5 items-center rounded-full bg-card/80 px-1.5 text-[11.5px] font-medium sm:hidden">
                  −{settings.returnedForRevision.penalty} ball
                </span>
              </div>
              <div className="mt-0.5 line-clamp-3 opacity-90 sm:line-clamp-none">
                <span className="tabular">{fmtDateTime(returnedEvent.at)}</span>
                , {returnedEvent.by}:{" "}
                <span className="font-medium">{returnedEvent.note}</span>
              </div>
              {managerComments.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {managerComments.map((c) => (
                    <button
                      key={c.id}
                      className="inline-flex h-[24px] max-w-full items-center gap-1.5 rounded-full border border-[color-mix(in_oklab,var(--tone-violet-fg),transparent_70%)] bg-card px-2 text-[12px] text-[var(--tone-violet-fg)] transition hover:bg-[var(--tone-violet-bg)]"
                      onClick={() => {
                        const [row, ...rest] = c.cell.split("/");
                        setHighlight(new Set([c.cell]));
                        setFocus({
                          row,
                          col: rest.join("/"),
                          nonce: Date.now(),
                        });
                      }}
                      title={c.text}
                    >
                      <MessageSquare className="size-3 shrink-0" />
                      <span className="font-mono font-semibold">{c.cell}</span>
                      <span className="truncate">{c.text.slice(0, 50)}</span>
                    </button>
                  ))}
                </div>
              )}
            </div>
            <span className="hidden h-[22px] shrink-0 items-center self-start rounded-full bg-card/80 px-2 text-[12px] font-medium sm:inline-flex">
              Qayta yuborilganda −{settings.returnedForRevision.penalty} ball
            </span>
          </div>
        </div>
      )}
      {mode === "akm" && readOnly && sub.status !== "returned" && (
        <div className="px-2 pt-2 md:px-3 md:pt-3">
          <div
            className={cn(
              "flex items-center gap-2.5 rounded-xl px-4 py-2.5 text-[13px]",
              sub.status === "accepted"
                ? TONE.green
                : sub.status === "missed"
                  ? TONE.rose
                  : TONE.blue,
            )}
          >
            {sub.status === "accepted" ? (
              <CheckCircle2 className="size-4 shrink-0" />
            ) : (
              <Lock className="size-4 shrink-0" />
            )}
            <span className="min-w-0">
              {sub.status === "accepted"
                ? `Hisobot qabul qilingan (${fmtDateTime(sub.acceptedAt)}). Yakuniy ball: ${expected ?? "—"}. Faqat o'qish rejimi.`
                : sub.status === "missed"
                  ? "Muddat o'tgan — hisobot yuborilmagan. Muddat uzaytirilsa qayta ochiladi."
                  : `Hisobot yuborilgan (${fmtDateTime(sub.submittedAt)}) — boshqaruvchi ko'rib chiqmoqda. Ogohlantirishlarga izoh qo'shish mumkin.`}
            </span>
          </div>
        </div>
      )}

      <div className="flex min-h-0 flex-1 gap-3 p-2 md:p-3">
        {/* shakllar navigatsiyasi */}
        <nav
          className="hidden w-56 shrink-0 flex-col overflow-hidden rounded-2xl border bg-card shadow-[var(--shadow-card)] md:flex"
          aria-label="Hisobot yuborishdagi shakllar"
        >
          <div className="flex items-center justify-between border-b px-4 py-3">
            <span className="text-[14px] font-semibold">Shakllar</span>
            <span className="inline-flex h-[22px] items-center rounded-full bg-secondary px-2 text-[12px] font-medium text-muted-foreground tabular">
              {sentCount}/{siblings.length} yuborilgan
            </span>
          </div>
          <ul className="min-h-0 flex-1 space-y-0.5 overflow-y-auto p-2">
            {siblings.map((s) => {
              const t = src.template(s.templateId)!;
              const active = s.id === sub.id;
              const score = active ? expected : subScore(src, s);
              return (
                <li key={s.id}>
                  <Link
                    href={hrefFor(s.id)}
                    aria-current={active ? "page" : undefined}
                    title={`${t.code}. ${t.title}`}
                    className={cn(
                      "flex items-center gap-2 rounded-[10px] px-2.5 py-2 text-[13px] transition-colors duration-150 outline-none hover:bg-secondary focus-visible:ring-3 focus-visible:ring-ring/30",
                      active && "bg-secondary font-semibold",
                    )}
                  >
                    <span
                      className={cn(
                        "size-2 shrink-0 rounded-full",
                        STATUS_DOT[s.status],
                      )}
                    />
                    <span
                      className={cn(
                        "w-8 shrink-0 tabular",
                        active
                          ? "text-[var(--color-primary-hex)]"
                          : "font-medium",
                      )}
                    >
                      {t.code}
                    </span>
                    <span
                      className={cn(
                        "min-w-0 flex-1 truncate",
                        active ? "text-foreground" : "text-muted-foreground",
                      )}
                    >
                      {t.title}
                    </span>
                    {s.status !== "not_started" && (
                      <ScoreBadge
                        score={score}
                        className="h-5 min-w-8 px-1.5 text-[11px]"
                      />
                    )}
                  </Link>
                </li>
              );
            })}
          </ul>
          {prev && (
            <label className="flex cursor-pointer items-center gap-2.5 border-t px-4 py-3 text-[13px]">
              <Switch
                checked={showPrev}
                onCheckedChange={setShowPrev}
                size="sm"
              />
              <Columns2 className="size-4 shrink-0 text-muted-foreground" />{" "}
              Oldingi davr bilan
            </label>
          )}
        </nav>

        {/* jadval (yoki forma — «Модуллар.docx» shakllari) */}
        <div className="flex min-w-0 flex-1 flex-col rounded-2xl border bg-card p-2 shadow-[var(--shadow-card)] md:p-3">
          {template.kind === "form" ? (
            <FormFill
              template={template}
              model={ed.model}
              values={ed.working.values}
              resolved={ed.resolved}
              findings={ed.findings}
              comments={sub.comments}
              attachments={ed.attachments}
              readOnly={readOnly}
              canComment={canComment}
              highlight={highlight}
              focus={focus}
              onChange={ed.change}
              onContextAction={onContext}
              onAddRow={addRow}
              onRemoveRow={removeRow}
              onRenameRow={renameRow}
              onAttach={(row) => setDialog({ kind: "attach", row })}
              onSubmitRequest={mode === "akm" ? requestSubmit : undefined}
              submitLabel={
                sub.status === "returned" ? "Qayta yuborish" : "Yuborish"
              }
              submitBlockedReason={
                blockers > 0
                  ? `${blockers} ta bloklovchi xato tuzatilmagan`
                  : null
              }
              className="min-h-0 flex-1"
            />
          ) : (
            <ReportGrid
              template={template}
              model={ed.model}
              values={ed.working.values}
              resolved={ed.resolved}
              findings={ed.findings}
              comments={sub.comments}
              justifiedKeys={justifiedKeys}
              impacts={ed.impacts}
              attachments={ed.attachments}
              prev={prevForGrid}
              showPrev={showPrev}
              readOnly={readOnly}
              canComment={canComment}
              highlight={highlight}
              focus={focus}
              onChange={ed.change}
              onUndo={() => {
                if (!ed.undo()) toast.info("Bekor qilinadigan amal yo'q");
              }}
              onContextAction={onContext}
              onAddRow={addRow}
              onRemoveRow={removeRow}
              onRenameRow={renameRow}
              onOpenLongText={(row, col) =>
                setDialog({ kind: "longtext", row, col })
              }
              onAttach={(row) => setDialog({ kind: "attach", row })}
              onSelect={() => setHighlight(new Set())}
              maxHeight="100%"
              className="min-h-0 flex-1"
            />
          )}
        </div>

        {/* tekshiruv paneli */}
        <aside
          className={cn(
            "hidden min-h-0 shrink-0 flex-col overflow-hidden rounded-2xl border bg-card shadow-[var(--shadow-card)] transition-[width] lg:flex",
            panelOpen ? "w-[330px] 2xl:w-[360px]" : "w-12",
          )}
        >
          <div
            className={cn(
              "flex items-center border-b",
              panelOpen
                ? "justify-between px-4 py-2.5"
                : "justify-center py-2.5",
            )}
          >
            {panelOpen && (
              <span className="text-[14px] font-semibold">Nazorat paneli</span>
            )}
            <Button
              variant="outline"
              size="icon-sm"
              onClick={() => setPanelOpen((o) => !o)}
              aria-label={panelOpen ? "Panelni yig'ish" : "Panelni ochish"}
            >
              {panelOpen ? <ChevronsRight /> : <ChevronsLeft />}
            </Button>
          </div>
          {panelOpen ? (
            panelContent
          ) : (
            <div className="flex flex-col items-center gap-2 pt-3">
              {counts.block + counts.error > 0 && (
                <span className="inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-[var(--color-error)] px-1.5 text-[11px] font-semibold text-white tabular">
                  {counts.block + counts.error}
                </span>
              )}
              {counts.warning > 0 && (
                <span className="inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-[var(--series-3)] px-1.5 text-[11px] font-semibold text-[#0d0d12] tabular">
                  {counts.warning}
                </span>
              )}
            </div>
          )}
        </aside>
        <Sheet open={mobilePanel} onOpenChange={setMobilePanel}>
          <SheetContent side="right" className="w-[92vw] p-0 sm:max-w-md">
            <SheetTitle className="sr-only">Tekshiruv paneli</SheetTitle>
            <div className="h-full pt-10">{panelContent}</div>
          </SheetContent>
        </Sheet>
      </div>

      {/* pastki panel */}
      <div className="flex flex-wrap items-center gap-2 border-t bg-card px-3 py-3 md:px-5">
        {mode === "akm" && (
          <>
            {canPrefill && prefill && (
              <Button
                variant="outline"
                onClick={openPrefill}
                title={
                  fromOrg
                    ? "Tashkilotga biriktirilgan bino ma'lumotlari bilan to'ldirish"
                    : `«${prefill.campaignTitle}» hisobotidagi qiymatlar bilan to'ldirish`
                }
              >
                <CopyCheck />{" "}
                <span className="hidden sm:inline">
                  {fromOrg ? "Bino ma'lumotlaridan to'ldirish" : "Oldingi hisobotdan to'ldirish"}
                </span>
                <span className="sm:hidden">Oldingisidan</span>
              </Button>
            )}
            <div className="ml-auto flex flex-wrap items-center justify-end gap-2">
              {blockers > 0 && !readOnly && (
                <span
                  className={cn(
                    "inline-flex h-8 items-center gap-1.5 rounded-full px-3 text-[12.5px] font-medium",
                    TONE.rose,
                  )}
                >
                  <ShieldAlert className="size-3.5" /> {blockers} ta bloklovchi
                  xato — yuborib bo&apos;lmaydi
                </span>
              )}
              {/* yuborilgan / qabul qilingan hisobotda saqlash va yuborish amallari yo'q — o'chirilgan tugmalar ko'rsatilmaydi */}
              {!readOnly && (
                <>
                  <Button
                    variant="outline"
                    onClick={async () => {
                      await ed.flushSave();
                      toast.success(
                        sub.status === "returned"
                          ? "O'zgarishlar saqlandi"
                          : "Qoralama saqlandi",
                      );
                    }}
                  >
                    <Save />{" "}
                    <span className="hidden sm:inline">
                      {sub.status === "returned"
                        ? "Saqlash"
                        : "Qoralama sifatida saqlash"}
                    </span>
                    <span className="sm:hidden">Saqlash</span>
                  </Button>
                  <Button
                    className="min-w-32"
                    disabled={blockers > 0}
                    onClick={requestSubmit}
                    title={
                      blockers ? "Bloklovchi xatolar tuzatilmagan" : undefined
                    }
                  >
                    <Send />{" "}
                    {sub.status === "returned" ? "Qayta yuborish" : "Yuborish"}
                  </Button>
                </>
              )}
            </div>
          </>
        )}
        {mode === "manager" && (
          <>
            <label className="flex items-center gap-2 text-[13px]">
              <Switch
                checked={showPrev}
                onCheckedChange={setShowPrev}
                size="sm"
              />{" "}
              <span className="hidden sm:inline">
                Oldingi davr bilan solishtirish
              </span>
              <span className="sm:hidden">Oldingi davr</span>
            </label>
            <Button
              variant="outline"
              size="sm"
              onClick={() => setDialog({ kind: "attach", row: null })}
            >
              <Paperclip /> Fayllar ({ed.attachments.length})
            </Button>
            {queue.length > 0 && (
              <div
                className="flex items-center gap-1"
                aria-label="Ko'rib chiqish navbati"
              >
                <Button
                  variant="outline"
                  size="icon-sm"
                  disabled={!prevInQueue}
                  onClick={() => prevInQueue && openReview(prevInQueue.id)}
                  aria-label="Navbatdagi oldingi hisobot"
                  title="Oldingi (K)"
                >
                  <ChevronLeft />
                </Button>
                <span
                  className="min-w-14 text-center text-[12.5px] text-muted-foreground tabular"
                  title="Navbatdagi o'rni (eng eskisidan)"
                >
                  {queuePos >= 0
                    ? `${queuePos + 1}/${queue.length}`
                    : `${queue.length} navbatda`}
                </span>
                <Button
                  variant="outline"
                  size="icon-sm"
                  disabled={!nextInQueue}
                  onClick={() => nextInQueue && openReview(nextInQueue.id)}
                  aria-label="Navbatdagi keyingi hisobot"
                  title="Keyingi (J)"
                >
                  <ChevronRight />
                </Button>
              </div>
            )}
            <div className="ml-auto flex flex-wrap items-center justify-end gap-2">
              {reviewable && (
                <>
                  <span
                    className="hidden items-center gap-1 text-[11.5px] text-[var(--color-text-faint)] 2xl:inline-flex"
                    aria-hidden
                  >
                    <Kbd>A</Kbd> qabul · <Kbd>R</Kbd> qaytarish · <Kbd>J</Kbd>/
                    <Kbd>K</Kbd> navbat
                  </span>
                  {pendingJ.length > 0 && (
                    <button
                      type="button"
                      onClick={showFindings}
                      className={cn(
                        "inline-flex h-8 items-center gap-1.5 rounded-full px-3 text-[12.5px] font-medium",
                        TONE.violet,
                      )}
                    >
                      <MessageSquareText className="size-3.5" />{" "}
                      {pendingJ.length} ta izoh qaror kutmoqda — avval izohlarga
                      qaror bering
                    </button>
                  )}
                  {nextInQueue && (
                    <label
                      className="flex items-center gap-2 text-[13px]"
                      title="Qabul qilish yoki qaytarishdan keyin navbatdagi keyingi hisobot ochiladi"
                    >
                      <Switch
                        checked={autoNext}
                        onCheckedChange={setAutoNext}
                        size="sm"
                      />{" "}
                      Keyingisiga o&apos;tish
                    </label>
                  )}
                  {canReturn ? (
                    <Button
                      variant="outline"
                      className="text-[var(--tone-amber-fg)]"
                      onClick={() => setDialog({ kind: "return" })}
                      title="Qaytarish (R)"
                    >
                      <RotateCcw /> Qaytarish
                    </Button>
                  ) : (
                    <Tooltip>
                      <TooltipTrigger asChild>
                        {/* o'chirilgan tugma hover hodisasini bermaydi — tooltip o'ramga ulanadi */}
                        <span
                          tabIndex={0}
                          className="inline-flex rounded-[10px]"
                        >
                          <Button
                            variant="outline"
                            disabled
                            className="text-[var(--tone-amber-fg)]"
                          >
                            <RotateCcw /> Qaytarish
                          </Button>
                        </span>
                      </TooltipTrigger>
                      <TooltipContent>
                        Hisobot yuborish yopilgan — AKM qayta yubora olmaydi, faqat
                        qabul qilish mumkin
                      </TooltipContent>
                    </Tooltip>
                  )}
                  <Button
                    className="bg-[#2bb596] bg-none text-white shadow-[0_1px_2px_rgb(43_181_150/0.3)] hover:bg-[#25a386]"
                    disabled={accepting || !canAccept}
                    title={
                      pendingJ.length
                        ? "Avval asoslash izohlariga qaror bering"
                        : "Qabul qilish (A)"
                    }
                    onClick={() => void doAccept()}
                  >
                    {accepting ? (
                      <Loader2 className="animate-spin" />
                    ) : (
                      <CheckCircle2 />
                    )}{" "}
                    {autoNext && nextInQueue
                      ? "Qabul qilish va keyingisi"
                      : "Qabul qilish"}
                  </Button>
                </>
              )}
              {sub.status === "accepted" && (
                <span
                  className={cn(
                    "inline-flex h-[22px] items-center gap-1.5 rounded-full px-2 text-[12px] font-medium",
                    TONE.green,
                  )}
                >
                  <CheckCircle2 className="size-3" /> Qabul qilingan ·{" "}
                  {fmtDateTime(sub.acceptedAt)}
                </span>
              )}
            </div>
          </>
        )}
        {mode === "leader" && (
          <span className="flex items-center gap-1.5 text-[13px] text-muted-foreground">
            <History className="size-4" /> Faqat o&apos;qish rejimi
          </span>
        )}
      </div>

      {/* dialoglar */}
      <TextDialog
        open={dialog?.kind === "comment" || dialog?.kind === "na"}
        onOpenChange={(o) => !o && setDialog(null)}
        title={
          dialog?.kind === "na"
            ? "Tatbiq etilmaydi (—)"
            : mode === "manager"
              ? "Katakka izoh (AKM ko'radi)"
              : "Katakka izoh"
        }
        description={
          dialog && "col" in dialog
            ? `${template.code}:${dialog.row}/${dialog.col}${dialog.kind === "na" ? " — nega bu ko'rsatkich tatbiq etilmasligini yozing" : ""}`
            : undefined
        }
        placeholder={
          dialog?.kind === "na"
            ? "Masalan: tashkilotda ko'chma kutubxona yo'q"
            : "Izoh matni"
        }
        confirm={dialog?.kind === "na" ? "«—» qo'yish" : "Saqlash"}
        minLength={dialog?.kind === "na" ? 3 : 1}
        onSubmit={async (text) => {
          if (!dialog || !("col" in dialog)) return;
          const cell = `${dialog.row}/${dialog.col}`;
          if (dialog.kind === "na") {
            ed.setCell(dialog.row, dialog.col, "NA");
            await reportsApi.addComment(sub.id, {
              cell,
              text,
              kind: "na_reason",
            });
            toast.success(`${cell}: «—» qo'yildi, sababi saqlandi`);
          } else if (mode === "manager") {
            await reviewApi.commentCell(sub.id, cell, text);
            toast.success(`${cell} katagiga izoh qo'shildi`, {
              description: "Qaytarilganda AKM uni katakda va bannerda ko'radi",
            });
          } else {
            await reportsApi.addComment(sub.id, { cell, text, kind: "akm" });
            toast.success(`${cell} katagiga izoh qo'shildi`);
          }
        }}
      />
      {dialog?.kind === "longtext" && (
        <TextDialog
          open
          onOpenChange={(o) => !o && setDialog(null)}
          title={ed.model.columnByPath.get(dialog.col)?.node.label ?? "Matn"}
          description={`${dialog.row}. ${ed.model.rowByCode.get(dialog.row)?.node.label ?? ""}`}
          initial={String(ed.working.values[dialog.row]?.[dialog.col] ?? "")}
          onSubmit={(text) => ed.setCell(dialog.row, dialog.col, text || null)}
          minLength={0}
        />
      )}
      <PrefillDialog
        open={dialog?.kind === "prefill"}
        onOpenChange={(o) => !o && setDialog(null)}
        source={prefill}
        cells={prefillPlan?.cells ?? 0}
        overwrite={prefillPlan?.overwrite ?? 0}
        onConfirm={applyPrefill}
      />
      <AttachmentsDialog
        open={dialog?.kind === "attach"}
        onOpenChange={(o) => !o && setDialog(null)}
        attachments={ed.attachments}
        rowCode={dialog?.kind === "attach" ? dialog.row : null}
        rowLabel={
          dialog?.kind === "attach" && dialog.row
            ? ed.model.rowByCode.get(dialog.row)?.node.label
            : undefined
        }
        readOnly={readOnly}
        onUpload={async (f, row) => {
          // fayl IndexedDB'ga (services/fileStore), hisobotda faqat havola — localStorage kvotasi to'lmasin.
          // Biriktirish saqlanmasa, yozilgan fayl ham o'chiriladi (yarim saqlangan holat qolmaydi).
          const ref = await putFile(f, f.name);
          try {
            await reportsApi.addAttachment(
              sub.id,
              { name: f.name, size: f.size, mime: f.type, dataUrl: ref },
              row,
            );
          } catch (err) {
            void deleteFile(ref);
            throw err;
          }
        }}
        onRemove={async (id) => {
          const ref = ed.attachments.find((a) => a.id === id)?.dataUrl;
          await reportsApi.removeAttachment(sub.id, id);
          if (isFileRef(ref)) void deleteFile(ref);
        }}
      />
      <CellHistoryDialog
        open={dialog?.kind === "history"}
        onOpenChange={(o) => !o && setDialog(null)}
        sub={sub}
        cell={
          dialog?.kind === "history"
            ? { row: dialog.row, col: dialog.col }
            : null
        }
        current={
          dialog?.kind === "history"
            ? (ed.resolved[dialog.row]?.[dialog.col] ?? null)
            : null
        }
        prev={
          dialog?.kind === "history" && prev
            ? {
                label: periodShort(prev.period),
                value: prev.values[dialog.row]?.[dialog.col] ?? null,
              }
            : null
        }
        comments={
          dialog?.kind === "history"
            ? sub.comments.filter(
                (c) => c.cell === `${dialog.row}/${dialog.col}`,
              )
            : []
        }
      />
      {dialog?.kind === "import" && (
        <ExcelImportDialog
          open
          onOpenChange={(o) => !o && setDialog(null)}
          template={template}
          model={ed.model}
          values={ed.resolved}
          meta={{ orgName: org.name, period: periodTitle(campaign.period) }}
          onApply={(patches) => ed.change(patches)}
        />
      )}
      {dialog?.kind === "submit" && (
        <SubmitDialog
          open
          onOpenChange={(o) => !o && setDialog(null)}
          subs={siblings}
          currentId={sub.id}
          liveFindings={ed.findings}
          beforeSubmit={ed.flushSave}
          onGoTo={(id, f) => {
            setDialog(null);
            if (id !== sub.id) router.push(hrefFor(id));
            else if (f) goTo(f);
          }}
        />
      )}
      {dialog?.kind === "return" && (
        <ReturnDialog
          open
          onOpenChange={(o) => !o && setDialog(null)}
          sub={sub}
          findings={ed.findings}
          // keyingisi qaytarishdan oldin aniqlanadi — qaytarilgach joriy hisobot navbatdan chiqadi
          onReturned={
            autoNext && nextInQueue
              ? () => openReview(nextInQueue.id)
              : undefined
          }
        />
      )}
    </div>
  );
}

function Kbd({ children }: { children: string }) {
  return (
    <kbd className="inline-flex h-5 min-w-5 items-center justify-center rounded-[5px] border bg-card px-1 font-sans text-[11px] font-medium text-muted-foreground shadow-[var(--shadow-xs)]">
      {children}
    </kbd>
  );
}
