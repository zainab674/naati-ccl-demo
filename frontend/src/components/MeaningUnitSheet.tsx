"use client";

import { Plus, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";

import AdminAudio from "@/components/AdminAudio";
import { Badge, Button, Card, cx, inputClass } from "@/components/ui";
import { api } from "@/lib/api";

type MU = { id?: string; meaning_unit_number: number; meaning: string; reference_interpretation: string; weight: number; active: boolean };
export type SheetSegment = {
  id: string; segment_number: number; direction: string; transcript: string; model_answer: string;
  mu_status: string; active: boolean; media_status: string; meaning_units: MU[];
};
// base: the saved units the edits started from. When they change underneath (saved elsewhere), the edits are dropped.
type Draft = { base: string; units: MU[] };

/** Every segment's meaning units on one page, saved and approved with one button. Units are numbered by position. */
export default function MeaningUnitSheet<D extends { id: string; version: number; segments: SheetSegment[] }>(
  { dialogue, onSaved, onError }: { dialogue: D; onSaved: (d: D) => void; onError: (e: string) => void }) {
  const [drafts, setDrafts] = useState<Record<string, Draft>>({});
  const [busy, setBusy] = useState(false);

  const rows = dialogue.segments.filter((s) => s.active).map((seg) => {
    const base = JSON.stringify(seg.meaning_units);
    const draft = drafts[seg.id]?.base === base ? drafts[seg.id] : null;
    const units = draft ? draft.units : seg.meaning_units.filter((m) => m.active);
    // Still being split, or a failed split nobody has filled in: nothing to save yet.
    const waiting = seg.mu_status === "ai_pending" || (seg.mu_status === "ai_failed" && units.length === 0);
    return { seg, base, units, edited: !!draft, waiting };
  });
  const edited = rows.filter((r) => r.edited).length;
  const toApprove = rows.filter((r) => !r.waiting && r.seg.mu_status !== "reviewed").length;
  const waiting = rows.filter((r) => r.waiting).length;
  const toSave = rows.filter((r) => !r.waiting && (r.edited || r.seg.mu_status !== "reviewed"));

  useEffect(() => {
    if (!edited) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [edited]);

  const save = async () => {
    setBusy(true);
    onError("");
    try {
      const saved = await api<D>(`/admin/dialogues/${dialogue.id}/meaning-units`, { method: "PUT", json: {
        version: dialogue.version,
        segments: toSave.map((r) => ({ segment_id: r.seg.id,
          meaning_units: r.units.map((m, i) => ({ ...m, meaning_unit_number: i + 1 })) })),
      } });
      setDrafts({});
      onSaved(saved);
    } catch (e) { onError((e as Error).message); }
    setBusy(false);
  };
  const incomplete = toSave.find((r) => r.units.length === 0 || r.units.some((m) => !m.meaning.trim() || !(m.weight > 0)));

  return (
    <div>
      <div className="space-y-3">
        {rows.map(({ seg, base, units, edited: changed, waiting: idle }) => {
          const set = (next: MU[]) => setDrafts((all) => ({ ...all, [seg.id]: { base, units: next } }));
          const patch = (i: number, p: Partial<MU>) => set(units.map((m, j) => (j === i ? { ...m, ...p } : m)));
          return (
            <Card key={seg.id} className="p-5">
              <div className="mb-2 flex flex-wrap items-center gap-2 text-sm">
                <span className="font-semibold">Segment {seg.segment_number}</span>
                <Badge>{seg.direction}</Badge>
                {changed && <Badge tone="brand">Edited</Badge>}
                {seg.mu_status === "ai_draft" && <Badge tone="amber">Review</Badge>}
                {seg.mu_status === "ai_pending" && <Badge tone="amber">AI splitting…</Badge>}
                {seg.mu_status === "ai_failed" && <Badge tone="red">AI failed</Badge>}
                {seg.media_status === "ready" && <span className="text-xs"><AdminAudio src={`/api/admin/segments/${seg.id}/audio/index.m3u8`} label="Play audio" /></span>}
              </div>
              <div className="mb-3 grid gap-3 text-sm md:grid-cols-2">
                <div><div className="text-xs text-slate-500">Source transcript</div><p dir="auto">{seg.transcript}</p></div>
                <div><div className="text-xs text-slate-500">Model answer</div><p dir="auto">{seg.model_answer || "None"}</p></div>
              </div>
              {seg.mu_status === "ai_pending" ? <p className="text-sm text-slate-500">The AI is splitting this segment. This page updates by itself.</p> : (
                <>
                  {idle && <p className="mb-2 text-sm text-rose-700">The AI could not split this segment. Add its meaning units here, or try the AI again under One segment at a time.</p>}
                  <div className="space-y-2">
                    {units.map((m, i) => (
                      <div key={m.id ?? `new-${i}`} className="grid grid-cols-[1.25rem_1fr_2rem] items-start gap-2 md:grid-cols-[1.25rem_1fr_1fr_4.5rem_2rem]">
                        <span className="row-span-3 pt-2.5 text-sm tabular-nums text-slate-400 md:row-span-1">{i + 1}</span>
                        <textarea dir="auto" rows={2} value={m.meaning} onChange={(e) => patch(i, { meaning: e.target.value })}
                          aria-label={`Segment ${seg.segment_number}, meaning unit ${i + 1}: meaning`} placeholder="Meaning that must be conveyed" className={cx(inputClass, "mt-0 h-auto py-2")} />
                        <textarea dir="auto" rows={2} value={m.reference_interpretation} onChange={(e) => patch(i, { reference_interpretation: e.target.value })}
                          aria-label={`Segment ${seg.segment_number}, meaning unit ${i + 1}: reference`} placeholder="Reference interpretation (optional)" className={cx(inputClass, "col-start-2 mt-0 h-auto py-2 md:col-start-auto")} />
                        <input type="number" min={0.1} step={0.5} value={m.weight} onChange={(e) => patch(i, { weight: Number(e.target.value) })}
                          aria-label={`Segment ${seg.segment_number}, meaning unit ${i + 1}: weight`} title="Weight" className={cx(inputClass, "col-start-2 mt-0 !w-20 md:col-start-auto md:!w-full")} />
                        <button onClick={() => set(units.filter((_, j) => j !== i))} aria-label={`Remove meaning unit ${i + 1} of segment ${seg.segment_number}`}
                          className="col-start-3 row-start-1 mt-2.5 text-slate-400 hover:text-rose-600 md:col-start-auto md:row-start-auto"><Trash2 className="size-4" /></button>
                      </div>
                    ))}
                  </div>
                  <div className="mt-2 flex gap-2">
                    <Button size="sm" variant="ghost" onClick={() => set([...units, { meaning_unit_number: units.length + 1, meaning: "", reference_interpretation: "", weight: 1, active: true }])}>
                      <Plus className="size-4" /> Add meaning unit</Button>
                    {changed && <Button size="sm" variant="ghost" onClick={() => setDrafts((all) => { const next = { ...all }; delete next[seg.id]; return next; })}>Undo changes</Button>}
                  </div>
                </>
              )}
            </Card>
          );
        })}
      </div>
      <div className="sticky bottom-0 z-10 mt-3 flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 bg-white px-5 py-3 text-sm shadow">
        <span className="text-slate-600">
          {incomplete ? <span className="text-rose-700">Segment {incomplete.seg.segment_number}: every meaning unit needs a meaning and a weight, and a segment needs at least one.</span>
            : toSave.length === 0 ? "Everything here is saved and approved."
            : [edited && `${edited} edited`, toApprove && `${toApprove} to approve`].filter(Boolean).join(" · ")}
          {waiting > 0 && ` ${waiting} not split yet, left out.`}
        </span>
        <Button size="sm" onClick={save} loading={busy} disabled={toSave.length === 0 || !!incomplete}>
          {toApprove ? "Save and approve all" : "Save changes"}</Button>
      </div>
    </div>
  );
}
