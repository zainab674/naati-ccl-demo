"use client";

import { Upload } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";

import CsvFormatButtons from "@/components/CsvFormatButtons";
import ImportReport, { type ImportJob, statusLabel, statusTone } from "@/components/ImportReport";
import { Badge, Button, Card, cx, ErrorNote, inputClass, PageHeader } from "@/components/ui";
import { api, fmtDateTime } from "@/lib/api";

type Kind = "scripts" | "dialogues" | "courses";
const KINDS: { id: Kind; label: string; help: string }[] = [
  { id: "scripts", label: "Script and audio", help: "" },
  { id: "dialogues", label: "Dialogues", help: "One row per Meaning Unit. Dialogue and segment columns repeat on each row." },
  { id: "courses", label: "Courses", help: "One row per lesson." },
];

export default function ImportsPage() {
  const router = useRouter();
  const [kind, setKind] = useState<Kind>("scripts");
  const [file, setFile] = useState<File | null>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [languages, setLanguages] = useState<{ code: string; name: string }[]>([]);
  const [language, setLanguage] = useState("FIL");
  const [checkUrls, setCheckUrls] = useState(true);
  const [job, setJob] = useState<ImportJob | null>(null);
  const [jobs, setJobs] = useState<ImportJob[]>([]);
  const [busy, setBusy] = useState<"" | "upload" | "commit">("");
  const [error, setError] = useState("");

  const loadJobs = () => api<ImportJob[]>("/admin/imports").then(setJobs).catch(() => {});
  useEffect(() => {
    loadJobs();
    api<{ code: string; name: string }[]>("/admin/imports/script-languages").then(setLanguages).catch(() => {});
  }, []);

  const validate = async (e: FormEvent) => {
    e.preventDefault();
    if (kind === "scripts" ? !files.length : !file) return;
    setBusy("upload");
    setError("");
    const fd = new FormData();
    if (kind === "scripts") {
      files.forEach((f) => fd.append("files", f));
      fd.append("language", language);
    } else {
      fd.append("file", file!);
      fd.append("check_urls", String(checkUrls));
    }
    try {
      setJob(await api<ImportJob>(`/admin/imports/${kind}`, { method: "POST", body: fd }));
      loadJobs();
    } catch (err) { setError((err as Error).message); }
    setBusy("");
  };

  const commit = async () => {
    if (!job) return;
    setBusy("commit");
    setError("");
    try {
      const done = await api<ImportJob>(`/admin/imports/${job.id}/commit`, { method: "POST" });
      setJob(done);
      loadJobs();
    } catch (err) { setError((err as Error).message); }
    setBusy("");
  };

  const help = KINDS.find((k) => k.id === kind)!.help;
  return (
    <>
      <PageHeader title="Import" subtitle="Upload, review the validation report, then commit. Re-importing updates by key and never duplicates." />
      <div className="grid gap-6 lg:grid-cols-[1fr_1.4fr]">
        <Card className="p-6">
          <div className="flex gap-2">
            {KINDS.map((k) => (
              <button key={k.id} onClick={() => { setKind(k.id); setJob(null); }}
                className={cx("rounded-lg px-3 py-1.5 text-sm font-medium", kind === k.id ? "bg-brand-600 text-white" : "bg-slate-100 text-slate-700 hover:bg-slate-200")}>
                {k.label}
              </button>
            ))}
          </div>
          {kind === "scripts" ? <ScriptHelp /> : (
            <>
              <p className="mt-3 text-sm text-slate-600">{help}</p>
              <div className="mt-3">
                <CsvFormatButtons formatUrl={`/api/admin/imports/templates/${kind}-template.csv`} exampleUrl={`/api/admin/imports/templates/${kind}-sample.csv`} />
              </div>
            </>
          )}
          <form onSubmit={validate} className="mt-6 space-y-4">
            {kind === "scripts" && (
              <label className="block"><span className="text-sm font-medium text-slate-700">Language</span>
                <select className={inputClass} value={language} onChange={(e) => { setLanguage(e.target.value); setJob(null); }}>
                  {languages.map((l) => <option key={l.code} value={l.code}>{l.name} ({l.code})</option>)}
                </select></label>
            )}
            {kind === "scripts" ? (
              <>
                <input type="file" multiple accept=".xlsx,.zip,.mp3,.m4a,.wav,.csv" onChange={(e) => { setFiles([...(e.target.files ?? [])]); setJob(null); }}
                  className="block w-full text-sm file:mr-3 file:rounded-lg file:border-0 file:bg-slate-100 file:px-3 file:py-2 file:text-sm file:font-medium hover:file:bg-slate-200" />
                {files.length > 0 && (
                  <p className="text-xs text-slate-500">{files.length} file{files.length === 1 ? "" : "s"}, {(files.reduce((n, f) => n + f.size, 0) / 1048576).toFixed(1)} MB: {files.map((f) => f.name).join(", ")}</p>
                )}
              </>
            ) : (
              <input type="file" accept=".csv,text/csv" onChange={(e) => { setFile(e.target.files?.[0] ?? null); setJob(null); }}
                className="block w-full text-sm file:mr-3 file:rounded-lg file:border-0 file:bg-slate-100 file:px-3 file:py-2 file:text-sm file:font-medium hover:file:bg-slate-200" />
            )}
            {kind === "dialogues" && (
              <label className="flex items-center gap-2 text-sm text-slate-600">
                <input type="checkbox" checked={checkUrls} onChange={(e) => setCheckUrls(e.target.checked)} className="accent-brand-600" />
                Check that every audio and waveform URL is reachable
              </label>
            )}
            <Button type="submit" disabled={kind === "scripts" ? !files.length : !file} loading={busy === "upload"}><Upload className="size-4" /> Validate (dry run)</Button>
          </form>
          {error && <div className="mt-4"><ErrorNote>{error}</ErrorNote></div>}
        </Card>

        <div>
          {job ? (
            <>
              <ImportReport job={job} />
              {job.type === "scripts" && (job.report.dialogues?.length ?? 0) > 0 && (
                <Card className="mt-4 overflow-hidden">
                  <table className="w-full text-sm">
                    <tbody>
                      {job.report.dialogues!.map((x) => (
                        <tr key={x.key} className="border-t border-slate-100 first:border-0">
                          <td className="px-5 py-2"><div className="font-medium">{x.title || <span className="text-slate-400">(title kept)</span>}</div><div className="font-mono text-xs text-slate-400">{x.key}</div></td>
                          <td className="px-5 py-2 text-right text-slate-500">{x.segments} segments{x.intro ? " + introduction" : ""}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </Card>
              )}
              {job.status === "Validated" && (
                <div className="mt-4 flex items-center justify-between rounded-xl bg-brand-50 p-4">
                  <span className="text-sm text-brand-900">No errors. Commit to write these records{kind === "dialogues" ? " and start audio processing" : kind === "scripts" ? ", process the audio and let the AI split the meaning units for review" : ""}.</span>
                  <Button onClick={commit} loading={busy === "commit"}>Commit import</Button>
                </div>
              )}
              {job.committed_at && <Link href={`/admin/imports/${job.id}`} className="mt-4 inline-block text-sm text-brand-600 hover:underline">Follow progress</Link>}
            </>
          ) : (
            <Card className="p-6 text-sm text-slate-500">The validation report appears here.</Card>
          )}
        </div>
      </div>

      <Card className="mt-8 overflow-hidden">
        <div className="px-6 py-4 font-semibold">History</div>
        <table className="w-full text-sm">
          <tbody>
            {jobs.map((j) => (
              <tr key={j.id} onClick={() => router.push(`/admin/imports/${j.id}`)} className="cursor-pointer border-t border-slate-100 hover:bg-slate-50">
                <td className="px-6 py-2"><Link href={`/admin/imports/${j.id}`} className="hover:underline">{j.file_name}</Link></td>
                <td className="px-2 py-2 capitalize text-slate-500">{j.type}</td>
                <td className="px-2 py-2"><Badge tone={statusTone(j.status)}>{statusLabel(j.status)}</Badge></td>
                <td className="px-6 py-2 text-right text-xs text-slate-400">{fmtDateTime(j.created_at)}</td>
              </tr>
            ))}
            {jobs.length === 0 && <tr><td className="px-6 py-4 text-slate-500">No imports yet.</td></tr>}
          </tbody>
        </table>
      </Card>
    </>
  );
}

function ScriptHelp() {
  return (
    <div className="mt-3 space-y-2 text-sm text-slate-600">
      <p>Import dialogues straight from the files in Google Drive. Upload together, for one language:</p>
      <ul className="list-disc space-y-1 pl-5">
        <li><b>Scripts</b>: each dialogue&rsquo;s sheet (D00001 &hellip;) from <i>File &rsaquo; Download &rsaquo; Microsoft Excel (.xlsx)</i>.</li>
        <li><b>Audio</b>: the language folder of each dialogue (e.g. D00001 &rsaquo; FIL) downloaded as a .zip, or its .mp3 files.</li>
        <li><b>CCL Dialogue Master File</b> (.xlsx or .csv): needed for new dialogues, for the title, topic and difficulty.</li>
      </ul>
      <p>The AI then splits every segment into meaning units, using the script&rsquo;s model answer. A teacher reviews them in the
        dialogue editor before the dialogue can be published. Up to 100 MB per upload; import a few dialogues at a time.</p>
    </div>
  );
}
