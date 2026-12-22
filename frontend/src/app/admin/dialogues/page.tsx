"use client";

import { ClipboardCheck, Eye, EyeOff, Trash2, Upload } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { AccessBadges } from "@/components/AccessPicker";
import { Badge, Button, Card, DifficultyBadge, ErrorNote, inputClass, LinkButton, PageHeader, Spinner } from "@/components/ui";
import { statusTone } from "@/lib/admin";
import { api, fetchLanguages, type Language } from "@/lib/api";

type DialogueRow = {
  id: string; key: string; title: string; topic: string | null; difficulty: string; status: string; is_free: boolean; plan_keys: string[];
  version: number; segments: number; meaning_units: number; media_ready: number; media_failed: number; mu_to_review: number;
  estimated_duration: number | null; language_name: string;
};


type DialoguePage = { items: DialogueRow[]; total: number; page: number; page_size: number };
const PAGE_SIZE = 50;

type BulkResult = { published: number; segments_approved: number; skipped: { id: string; key: string; title: string; problems: string[] }[] };

export default function AdminDialogues() {
  const router = useRouter();
  const [rows, setRows] = useState<DialogueRow[] | null>(null);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [language, setLanguage] = useState("");
  const [languages, setLanguages] = useState<Language[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const [reload, setReload] = useState(0);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [result, setResult] = useState<BulkResult | null>(null);
  useEffect(() => { fetchLanguages().then(setLanguages).catch(() => {}); }, []);

  useEffect(() => {
    let stale = false;  // a slower earlier request must not overwrite a newer page or filter
    const t = setTimeout(() => {
      api<DialoguePage>(`/admin/dialogues?q=${encodeURIComponent(q)}&status=${status}&language=${language}&page=${page}&page_size=${PAGE_SIZE}`).then((d) => {
        if (stale) return;
        const last = Math.max(1, Math.ceil(d.total / PAGE_SIZE));
        if (page > last) { setPage(last); return; }  // e.g. the last dialogue of the last page was deleted
        setRows(d.items); setTotal(d.total); setError("");
      }).catch((e) => { if (!stale) setError(e.message); });
    }, 200);
    return () => { stale = true; clearTimeout(t); };
  }, [q, status, language, page, reload]);
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  /** A filter change starts again from the first page. */
  const filter = (set: (v: string) => void) => (v: string) => { set(v); setPage(1); };

  // Hide = Archived: students no longer see it, results stay. Show publishes it again (refused if not ready).
  const act = async (d: DialogueRow, kind: "hide" | "show" | "delete") => {
    if (kind === "delete" && !confirm(`Delete "${d.title}" (${d.language_name}) for good? Its segments, meaning units and audio are removed. This cannot be undone.`)) return;
    setBusy(d.id); setError("");
    try {
      if (kind === "delete") await api(`/admin/dialogues/${d.id}`, { method: "DELETE" });
      else await api(`/admin/dialogues/${d.id}`, { method: "PATCH", json: { status: kind === "hide" ? "Archived" : "Published" } });
      setReload((n) => n + 1);
    } catch (e) { setError(e instanceof Error ? e.message : String(e)); }
    finally { setBusy(""); }
  };
  // Only drafts can be picked, and only those the filters currently show are acted on.
  const drafts = (rows ?? []).filter((d) => d.status === "Draft");
  const chosen = drafts.filter((d) => selected.has(d.id));
  const toReview = chosen.reduce((n, d) => n + d.mu_to_review, 0);
  const toggle = (id: string) => setSelected((old) => { const next = new Set(old); if (!next.delete(id)) next.add(id); return next; });
  const publishChosen = async () => {
    const names = [...new Set(chosen.map((d) => d.language_name))].join(", ");
    if (!confirm(`Publish ${chosen.length} dialogue${chosen.length === 1 ? "" : "s"} (${names})? Students with access will see them straight away.`
      + (toReview ? `\n\n${toReview} segment${toReview === 1 ? " has" : "s have"} meaning units nobody has checked. They will be approved as they are, and students are marked against them.` : "")
      + "\n\nAny that are not ready are skipped and listed.")) return;
    setBusy("bulk"); setError(""); setResult(null);
    try {
      setResult(await api<BulkResult>("/admin/dialogues/bulk-publish", { method: "POST", json: { ids: chosen.map((d) => d.id) } }));
      setSelected(new Set());
      setReload((n) => n + 1);
    } catch (e) { setError(e instanceof Error ? e.message : String(e)); }
    finally { setBusy(""); }
  };
  const iconBtn = "rounded p-1.5 text-slate-400 hover:bg-slate-100 disabled:opacity-40";

  return (
    <>
      <PageHeader title="Dialogues" subtitle="Imported dialogues start as Draft. Tick drafts to approve and publish many at once."
        actions={<div className="flex gap-2"><LinkButton href="/admin/mock-tests" variant="secondary"><ClipboardCheck className="size-4" /> Mock tests</LinkButton><LinkButton href="/admin/imports"><Upload className="size-4" /> Import CSV</LinkButton></div>} />
      <div className="mb-4 flex flex-wrap gap-3">
        <input placeholder="Search title or key" value={q} onChange={(e) => filter(setQ)(e.target.value)} className={`${inputClass} mt-0 !w-72`} />
        <select value={status} onChange={(e) => filter(setStatus)(e.target.value)} className={`${inputClass} mt-0 !w-44`}>
          <option value="">All statuses</option><option>Draft</option><option>Published</option><option>Archived</option>
        </select>
        <select value={language} onChange={(e) => filter(setLanguage)(e.target.value)} className={`${inputClass} mt-0 !w-44`}>
          <option value="">All languages</option>
          {languages.map((l) => <option key={l.code} value={l.code}>{l.name}</option>)}
        </select>
      </div>
      {error && <div className="mb-4"><ErrorNote>{error}</ErrorNote></div>}
      {result && (
        <Card className="mb-4 p-4 text-sm">
          <div className="flex items-start justify-between gap-3">
            <p><b>{result.published} published</b>, {result.segments_approved} segment{result.segments_approved === 1 ? "" : "s"} approved{result.skipped.length > 0 && `, ${result.skipped.length} skipped`}.</p>
            <button onClick={() => setResult(null)} className="text-slate-500 hover:underline">Close</button>
          </div>
          {result.skipped.length > 0 && (
            <ul className="mt-2 max-h-60 space-y-1 overflow-y-auto">
              {result.skipped.map((s) => <li key={s.id}><Link href={`/admin/dialogues/${s.id}`} className="font-medium text-brand-600 hover:underline">{s.title}</Link> <span className="font-mono text-xs text-slate-400">{s.key}</span>: {s.problems.join(" ")}</li>)}
            </ul>
          )}
        </Card>
      )}
      {chosen.length > 0 && (
        <div className="sticky top-16 z-10 mb-4 flex flex-wrap items-center gap-3 rounded-lg bg-white px-4 py-3 text-sm shadow ring-1 ring-slate-200">
          <span><b>{chosen.length} selected</b>{toReview > 0 && ` · ${toReview} segments to review`}</span>
          <Button size="sm" onClick={publishChosen} loading={busy === "bulk"}>{toReview > 0 ? "Approve and publish" : "Publish"}</Button>
          <Button size="sm" variant="ghost" onClick={() => setSelected(new Set())}>Clear</Button>
        </div>
      )}
      {!rows ? !error && <Spinner /> : (
        <Card className="overflow-x-auto">
          <table className="w-full min-w-[720px] text-sm">
            <thead className="text-left text-xs uppercase tracking-wide text-slate-500">
              <tr><th className="w-10 py-3 pl-5"><input type="checkbox" className="accent-brand-600" aria-label="Select all drafts shown" title="Select all drafts shown"
                disabled={drafts.length === 0} checked={drafts.length > 0 && chosen.length === drafts.length}
                onChange={(e) => setSelected(new Set(e.target.checked ? drafts.map((d) => d.id) : []))} /></th><th className="px-5 py-3">Dialogue</th><th>Language</th><th>Topic</th><th>Difficulty</th><th>Segments / MUs</th><th>Audio</th><th>Status</th><th className="pr-5 text-right">Actions</th></tr>
            </thead>
            <tbody>
              {rows.map((d) => (
                <tr key={d.id} onClick={() => router.push(`/admin/dialogues/${d.id}`)} className="cursor-pointer border-t border-slate-100 hover:bg-slate-50">
                  <td className="py-3 pl-5" onClick={(e) => e.stopPropagation()}>
                    {d.status === "Draft" && <input type="checkbox" className="accent-brand-600" aria-label={`Select ${d.title} (${d.language_name})`} checked={selected.has(d.id)} onChange={() => toggle(d.id)} />}
                  </td>
                  <td className="px-5 py-3">
                    <Link href={`/admin/dialogues/${d.id}`} className="font-medium hover:underline">{d.title}</Link>
                    <div className="font-mono text-xs text-slate-400">{d.key} · v{d.version}</div>
                  </td>
                  <td>{d.language_name}</td>
                  <td>{d.topic}</td>
                  <td><DifficultyBadge level={d.difficulty} /></td>
                  <td className="tabular-nums">{d.segments} / {d.meaning_units}
                    {d.mu_to_review > 0 && <div><Badge tone="amber">{d.mu_to_review} to review</Badge></div>}</td>
                  <td>{d.media_failed > 0 ? <Badge tone="red">{d.media_failed} failed</Badge>
                    : <Badge tone={d.media_ready === d.segments ? "green" : "amber"}>{d.media_ready}/{d.segments} ready</Badge>}</td>
                  <td className="space-x-1"><Badge tone={statusTone(d.status)}>{d.status}</Badge><AccessBadges value={d} /></td>
                  <td className="whitespace-nowrap pr-5 text-right" onClick={(e) => e.stopPropagation()}>
                    {d.status === "Archived"
                      ? <button title="Show to students again (publish)" aria-label={`Show ${d.title}`} disabled={busy === d.id} onClick={() => act(d, "show")} className={`${iconBtn} hover:text-brand-600`}><Eye className="size-4" /></button>
                      : <button title="Hide from students (archive)" aria-label={`Hide ${d.title}`} disabled={busy === d.id} onClick={() => act(d, "hide")} className={`${iconBtn} hover:text-slate-700`}><EyeOff className="size-4" /></button>}
                    <button title="Delete" aria-label={`Delete ${d.title}`} disabled={busy === d.id} onClick={() => act(d, "delete")} className={`${iconBtn} hover:text-rose-600`}><Trash2 className="size-4" /></button>
                  </td>
                </tr>
              ))}
              {rows.length === 0 && <tr><td colSpan={9} className="px-5 py-6 text-slate-500">{q || status || language ? "No dialogues match these filters." : "No dialogues yet. Import scripts and audio, or a CSV, to add some."}</td></tr>}
            </tbody>
          </table>
          {total > 0 && (
            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 px-5 py-3 text-sm text-slate-500">
              <span>{(page - 1) * PAGE_SIZE + 1} to {Math.min(page * PAGE_SIZE, total)} of {total}</span>
              {pages > 1 && <div className="flex items-center gap-2">
                <Button size="sm" variant="secondary" disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</Button>
                <span>Page {page} of {pages}</span>
                <Button size="sm" variant="secondary" disabled={page === pages} onClick={() => setPage(page + 1)}>Next</Button>
              </div>}
            </div>
          )}
        </Card>
      )}
    </>
  );
}
