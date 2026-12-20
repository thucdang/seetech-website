"use client";

import { useState } from "react";
import { AlertTriangle, CheckCircle2, Cpu, FileText, RefreshCw, RotateCcw, Upload, XCircle } from "lucide-react";
import { useAdminAuth } from "@/components/AdminAuthContext";

interface AiSourceExcerpt {
  source_page_number?: number | null;
  source_url?: string | null;
  source_section?: string | null;
  original_source_text: string;
  extracted_value: string;
  confidence_score?: number | null;
}

interface AiExtractedSpec {
  group_name: string;
  spec_key: string;
  spec_value: string;
  unit?: string | null;
  verification_status: string;
  conflict_detected: boolean;
  sources: AiSourceExcerpt[];
}

interface AiTaskItem {
  task_id: string;
  task_type: string;
  status: string;
  progress_percentage: number;
  current_stage?: string | null;
  attempts: number;
  lease_generation: number;
  last_error?: string | null;
  checkpoint_data?: {
    processed_pages?: number[];
    extraction_mode?: string;
    extracted_specs?: AiExtractedSpec[];
  } | null;
  result?: {
    kind?: string;
    extraction_mode?: string;
    approved_entity_id?: string;
    approved_entity_type?: string;
    product_draft?: {
      model?: string;
      brand_hint?: string;
      name_vi?: string;
      name_en?: string;
    };
    article_draft?: {
      title_vi?: string;
      title_en?: string;
      excerpt_vi?: string;
    };
    extracted_specs?: AiExtractedSpec[];
  } | null;
}

export default function AdminAiStudioPage() {
  const { adminFetch } = useAdminAuth();

  const [mode, setMode] = useState<"PDF" | "URL" | "ARTICLE">("PDF");
  const [pdfFile, setPdfFile] = useState<File | null>(null);
  const [pageRange, setPageRange] = useState("all");
  const [chunkSize, setChunkSize] = useState(5);
  const [sourceUrl, setSourceUrl] = useState("");
  const [brandHint, setBrandHint] = useState("");
  const [notes, setNotes] = useState("");
  const [articleTopic, setArticleTopic] = useState("");
  const [articleKeywords, setArticleKeywords] = useState("12G-SDI, NDI, SMPTE ST 2110");

  const [tasks, setTasks] = useState<AiTaskItem[]>([]);
  const [selectedTask, setSelectedTask] = useState<AiTaskItem | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function refreshTasks() {
    setBusy(true);
    try {
      const res = await adminFetch("/admin/ai/tasks");
      if (!res.ok) {
        setNotice(`Backend returned HTTP ${res.status}. Authenticate Admin JWT or run Docker setup.`);
        return;
      }
      const json = await res.json();
      const items: AiTaskItem[] = json?.data?.items || [];
      setTasks(items);
      if (items.length > 0) {
        setSelectedTask(items[0]);
      }
      setNotice(`Loaded ${items.length} durable AI Studio task(s).`);
    } catch {
      setNotice("Backend PostgreSQL/FastAPI is offline. Install Docker Desktop & run scripts/setup_local.ps1.");
    } finally {
      setBusy(false);
    }
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setNotice(null);
    try {
      let res: Response;
      if (mode === "PDF") {
        if (!pdfFile) {
          setNotice("Please choose a PDF datasheet/manual (<= 100MB, <= 500 pages).");
          setBusy(false);
          return;
        }
        const form = new FormData();
        form.append("task_type", "PDF_CHUNK_EXTRACTION");
        form.append("source_type", "PDF_DATASHEET");
        form.append("page_range", pageRange || "all");
        form.append("chunk_size", String(chunkSize));
        form.append("brand_hint", brandHint);
        form.append("manufacturer_notes", notes);
        form.append("file", pdfFile);
        res = await adminFetch("/admin/ai/tasks", {
          method: "POST",
          body: form,
        });
      } else {
        const body =
          mode === "ARTICLE"
            ? {
                task_type: "ARTICLE_WRITER",
                source_type: "MANUAL_NOTES",
                topic: articleTopic,
                target_keywords: articleKeywords.split(",").map((k) => k.trim()).filter(Boolean),
              }
            : {
                task_type: "AI_PRODUCT_RESEARCH",
                source_type: sourceUrl ? "URL_CRAWL" : "MANUAL_NOTES",
                source_url: sourceUrl || null,
                brand_hint: brandHint || null,
                manufacturer_notes: notes || null,
              };
        res = await adminFetch("/admin/ai/tasks", {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-Requested-With": "XMLHttpRequest" },
          body: JSON.stringify(body),
        });
      }

      const json = await res.json().catch(() => null);
      if (!res.ok) {
        setNotice(`Rejected (${res.status}): ${json?.error?.message || "Invalid input or auth required"}`);
        return;
      }
      const created = json?.data as AiTaskItem;
      setTasks((prev) => [created, ...prev]);
      setSelectedTask(created);
      setNotice(`Queued durable task ${created.task_id} (lease_generation=${created.lease_generation}).`);
    } catch {
      setNotice("Backend FastAPI server is offline. Run Docker setup first.");
    } finally {
      setBusy(false);
    }
  }

  async function runTaskAction(taskId: string, action: "cancel" | "retry" | "approve" | "progress") {
    setBusy(true);
    try {
      const method = action === "progress" ? "GET" : "POST";
      const res = await adminFetch(`/admin/ai/tasks/${taskId}/${action}`, {
        method,
        headers: method === "POST" ? { "X-Requested-With": "XMLHttpRequest" } : undefined,
      });
      const json = await res.json().catch(() => null);
      if (!res.ok) {
        setNotice(`Action failed (${res.status}): ${json?.error?.message || "Error"}`);
        return;
      }
      if (action === "approve") {
        setNotice(
          `Approved as ${json?.data?.status || "DRAFT"} (${json?.data?.entity_type}: ${json?.data?.entity_id}).`
        );
        await refreshTasks();
      } else {
        const updated = json?.data as AiTaskItem;
        setSelectedTask(updated);
        setTasks((prev) => prev.map((t) => (t.task_id === updated.task_id ? updated : t)));
        setNotice(`Task ${action}: status=${updated.status}, progress=${updated.progress_percentage}%`);
      }
    } catch {
      setNotice("Backend unavailable.");
    } finally {
      setBusy(false);
    }
  }

  const activeSpecs =
    selectedTask?.result?.extracted_specs || selectedTask?.checkpoint_data?.extracted_specs || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-seetech-ink">
            AI Content Studio &amp; Chunked PDF Extraction (Phase 4)
          </h2>
          <p className="text-xs text-seetech-body">
            Zero-fabrication specification ingestion with 5–8 page chunk checkpoints, fencing tokens, and human verification before publishing.
          </p>
        </div>
        <button
          type="button"
          onClick={refreshTasks}
          disabled={busy}
          className="inline-flex items-center gap-2 rounded bg-seetech-amber px-4 py-2 text-xs font-bold text-seetech-header transition hover:bg-seetech-gold disabled:opacity-50"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Load AI Tasks
        </button>
      </div>

      {notice && (
        <div className="rounded border border-seetech-amber bg-seetech-amber/10 px-4 py-3 text-xs font-medium text-seetech-ink">
          {notice}
        </div>
      )}

      {/* Submission Panel */}
      <form onSubmit={handleSubmit} className="rounded border border-seetech-border bg-white p-5">
        <div className="mb-4 flex flex-wrap gap-2 border-b border-seetech-border pb-3">
          {(["PDF", "URL", "ARTICLE"] as const).map((tab) => (
            <button
              key={tab}
              type="button"
              onClick={() => setMode(tab)}
              className={`rounded px-3 py-1.5 text-xs font-bold transition ${
                mode === tab
                  ? "bg-seetech-header text-seetech-amber"
                  : "bg-seetech-surface text-seetech-body hover:text-seetech-ink"
              }`}
            >
              {tab === "PDF"
                ? "PDF Datasheet (Chunked)"
                : tab === "URL"
                  ? "Manufacturer URL / Notes"
                  : "Broadcast Technical Article"}
            </button>
          ))}
        </div>

        {mode === "PDF" && (
          <div className="grid gap-4 md:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs font-bold text-seetech-ink">
                PDF Datasheet / Manual (Max 100MB, 500p)
              </label>
              <input
                type="file"
                accept="application/pdf,.pdf"
                onChange={(e) => setPdfFile(e.target.files?.[0] || null)}
                className="w-full rounded border border-seetech-border px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-bold text-seetech-ink">
                Page Range (e.g. all, 1-12)
              </label>
              <input
                type="text"
                value={pageRange}
                onChange={(e) => setPageRange(e.target.value)}
                className="w-full rounded border border-seetech-border px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-bold text-seetech-ink">
                Pages per Batch (1–8)
              </label>
              <input
                type="number"
                min={1}
                max={8}
                value={chunkSize}
                onChange={(e) => setChunkSize(Number(e.target.value))}
                className="w-full rounded border border-seetech-border px-3 py-2 text-xs"
              />
            </div>
          </div>
        )}

        {mode === "URL" && (
          <div className="grid gap-4 md:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-bold text-seetech-ink">Manufacturer URL</label>
              <input
                type="url"
                value={sourceUrl}
                onChange={(e) => setSourceUrl(e.target.value)}
                placeholder="https://lumantek.com/products/ez-pro-vs10"
                className="w-full rounded border border-seetech-border px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-bold text-seetech-ink">Brand Hint</label>
              <input
                type="text"
                value={brandHint}
                onChange={(e) => setBrandHint(e.target.value)}
                placeholder="Lumantek / Canon / Sony"
                className="w-full rounded border border-seetech-border px-3 py-2 text-xs"
              />
            </div>
            <div className="md:col-span-2">
              <label className="mb-1 block text-xs font-bold text-seetech-ink">
                Raw Spec Sheet Excerpt / Engineering Notes
              </label>
              <textarea
                rows={3}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Video Input: 12G-SDI BNC x 4&#10;Power Consumption: 45W"
                className="w-full rounded border border-seetech-border px-3 py-2 text-xs"
              />
            </div>
          </div>
        )}

        {mode === "ARTICLE" && (
          <div className="grid gap-4 md:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-bold text-seetech-ink">Broadcast Engineering Topic</label>
              <input
                type="text"
                required
                value={articleTopic}
                onChange={(e) => setArticleTopic(e.target.value)}
                placeholder="Triển khai hệ thống SMPTE ST 2110 & 12G-SDI cho xe truyền hình lưu động"
                className="w-full rounded border border-seetech-border px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-bold text-seetech-ink">Target Keywords</label>
              <input
                type="text"
                value={articleKeywords}
                onChange={(e) => setArticleKeywords(e.target.value)}
                className="w-full rounded border border-seetech-border px-3 py-2 text-xs"
              />
            </div>
          </div>
        )}

        <div className="mt-4 flex items-center justify-between">
          <span className="text-[11px] text-seetech-muted">
            All AI outputs enter as <strong>DRAFT</strong> with specs locked to <strong>REQUIRES_VERIFICATION</strong>.
          </span>
          <button
            type="submit"
            disabled={busy}
            className="inline-flex items-center gap-2 rounded bg-seetech-header px-5 py-2 text-xs font-bold text-seetech-amber transition hover:bg-neutral-800 disabled:opacity-50"
          >
            <Upload className="h-3.5 w-3.5" />
            Queue Durable AI Task
          </button>
        </div>
      </form>

      {/* Queue + Side-by-Side Verification */}
      <div className="grid gap-6 lg:grid-cols-12">
        <div className="rounded border border-seetech-border bg-white p-4 lg:col-span-5">
          <h3 className="mb-3 flex items-center gap-2 text-sm font-bold text-seetech-ink">
            <Cpu className="h-4 w-4 text-seetech-orange" />
            Task Queue ({tasks.length})
          </h3>
          {tasks.length === 0 ? (
            <p className="py-6 text-center text-xs text-seetech-muted">
              No tasks loaded yet. Click <strong>Load AI Tasks</strong> or queue a new job above.
            </p>
          ) : (
            <ul className="space-y-2">
              {tasks.map((t) => (
                <li
                  key={t.task_id}
                  onClick={() => setSelectedTask(t)}
                  className={`cursor-pointer rounded border p-3 text-xs transition ${
                    selectedTask?.task_id === t.task_id
                      ? "border-seetech-amber bg-seetech-amber/5"
                      : "border-seetech-border hover:bg-seetech-surface/50"
                  }`}
                >
                  <div className="flex items-center justify-between font-bold text-seetech-ink">
                    <span>{t.task_type}</span>
                    <span className="rounded bg-seetech-surface px-2 py-0.5 text-[10px]">
                      {t.status} ({t.progress_percentage}%)
                    </span>
                  </div>
                  <div className="mt-1 text-[11px] text-seetech-muted">
                    Stage: {t.current_stage || "QUEUED"} · Gen #{t.lease_generation}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="rounded border border-seetech-border bg-white p-4 lg:col-span-7">
          {!selectedTask ? (
            <div className="flex h-full items-center justify-center py-12 text-xs text-seetech-muted">
              Select an AI extraction task to inspect citations &amp; approve into DRAFT.
            </div>
          ) : (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-seetech-border pb-3">
                <div>
                  <h3 className="text-sm font-bold text-seetech-ink">
                    Verification Inspector — {selectedTask.task_type}
                  </h3>
                  <p className="text-[11px] text-seetech-muted">
                    Task {selectedTask.task_id} · Fencing Gen #{selectedTask.lease_generation}
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => runTaskAction(selectedTask.task_id, "progress")}
                    className="inline-flex items-center gap-1 rounded border border-seetech-border px-2.5 py-1 text-[11px] font-bold hover:border-seetech-amber"
                  >
                    <RefreshCw className="h-3 w-3" /> Poll
                  </button>
                  <button
                    type="button"
                    onClick={() => runTaskAction(selectedTask.task_id, "retry")}
                    className="inline-flex items-center gap-1 rounded border border-seetech-border px-2.5 py-1 text-[11px] font-bold hover:border-seetech-amber"
                  >
                    <RotateCcw className="h-3 w-3" /> Retry
                  </button>
                  <button
                    type="button"
                    onClick={() => runTaskAction(selectedTask.task_id, "cancel")}
                    className="inline-flex items-center gap-1 rounded border border-red-300 px-2.5 py-1 text-[11px] font-bold text-red-700 hover:bg-red-50"
                  >
                    <XCircle className="h-3 w-3" /> Cancel
                  </button>
                  {selectedTask.status === "COMPLETED" && (
                    <button
                      type="button"
                      onClick={() => runTaskAction(selectedTask.task_id, "approve")}
                      className="inline-flex items-center gap-1 rounded bg-emerald-600 px-3 py-1 text-[11px] font-bold text-white hover:bg-emerald-700"
                    >
                      <CheckCircle2 className="h-3 w-3" /> Approve as Draft
                    </button>
                  )}
                </div>
              </div>

              {selectedTask.result?.article_draft ? (
                <div className="rounded border border-seetech-border bg-seetech-surface/50 p-3 text-xs">
                  <div className="font-bold text-seetech-ink">{selectedTask.result.article_draft.title_vi}</div>
                  <div className="mt-1 text-seetech-body">{selectedTask.result.article_draft.title_en}</div>
                  <p className="mt-2 text-[11px] text-seetech-muted">
                    {selectedTask.result.article_draft.excerpt_vi}
                  </p>
                </div>
              ) : (
                <div className="max-h-96 overflow-y-auto">
                  <table className="w-full border-collapse text-left text-xs">
                    <thead>
                      <tr className="border-b border-seetech-border bg-seetech-surface text-[11px] uppercase text-seetech-muted">
                        <th className="p-2">Spec Key</th>
                        <th className="p-2">Extracted Value</th>
                        <th className="p-2">Verbatim Source Citation</th>
                        <th className="p-2">Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {activeSpecs.length === 0 ? (
                        <tr>
                          <td colSpan={4} className="p-4 text-center text-seetech-muted">
                            No extracted specification rows yet.
                          </td>
                        </tr>
                      ) : (
                        activeSpecs.map((sp, i) => (
                          <tr key={`${sp.spec_key}-${i}`} className="border-b border-seetech-border/60 align-top">
                            <td className="p-2 font-bold text-seetech-ink">{sp.spec_key}</td>
                            <td className="p-2 text-seetech-body">{sp.spec_value}</td>
                            <td className="p-2 text-[11px] text-seetech-muted">
                              {sp.sources?.map((src, j) => (
                                <div key={j} className="mb-1 flex items-start gap-1">
                                  <FileText className="mt-0.5 h-3 w-3 shrink-0 text-seetech-orange" />
                                  <span>
                                    {src.source_page_number ? `[p.${src.source_page_number}] ` : ""}
                                    &ldquo;{src.original_source_text}&rdquo;
                                  </span>
                                </div>
                              ))}
                            </td>
                            <td className="p-2">
                              {sp.conflict_detected ? (
                                <span className="inline-flex items-center gap-1 rounded bg-red-100 px-2 py-0.5 text-[10px] font-bold text-red-700">
                                  <AlertTriangle className="h-3 w-3" /> CONFLICT
                                </span>
                              ) : (
                                <span className="rounded bg-amber-100 px-2 py-0.5 text-[10px] font-bold text-amber-800">
                                  {sp.verification_status}
                                </span>
                              )}
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
