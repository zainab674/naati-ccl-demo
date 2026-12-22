"use client";

import { ArrowLeft, AudioLines, CircleAlert, CircleCheck, History, Info, Loader2, MessageSquareText, Repeat2, Target, type LucideIcon } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import SegmentResultCard, { fmtDed } from "@/components/SegmentResultCard";
import { Badge, Card, cx, ErrorNote, LinkButton, Spinner } from "@/components/ui";
import { api, fmtDate, fmtDateTime } from "@/lib/api";
import type { CriteriaSummary, Results } from "@/lib/results";

const SCORING = ["Pending", "Processing"];

export default function ResultsPage() {
  const { id } = useParams<{ id: string }>();
  const [r, setR] = useState<Results | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let alive = true;
    let timer: ReturnType<typeof setTimeout>;
    let loaded = false;
    const load = async () => {
      try {
        const x = await api<Results>(`/attempts/${id}/results`);
        if (!alive) return;
        setR(x);
        loaded = true;
        if (SCORING.includes(x.scoring_status)) timer = setTimeout(load, 4000);
      } catch (e) {
        if (!alive) return;
        // A dropped connection while waiting for the score must not replace the page: keep it and ask again.
        if (loaded) timer = setTimeout(load, 8000); else setError((e as Error).message);
      }
    };
    load();
    return () => { alive = false; clearTimeout(timer); };
  }, [id]);

  if (error) return <ErrorNote>{error}</ErrorNote>;
  if (!r) return <Spinner />;
  const scoring = SCORING.includes(r.scoring_status);
  const done = r.total_score !== null && !scoring;
  // Students: no score until the language's scoring is validated against examiners. Staff see it, labelled.
  const practiceOnly = !r.score_validated && r.total_score === null && !scoring;
  const totalSegs = r.dialogues.reduce((n, d) => n + d.segments.length, 0);

  return (
    <>
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <Link href="/mock-tests" className="inline-flex items-center gap-2 rounded-full px-4 py-2 text-sm font-semibold text-brand-700 ring-1 ring-brand-300 hover:bg-brand-50">
          <ArrowLeft className="size-4" /> Back to Mock Tests
        </Link>
        <LinkButton href="/attempts" variant="secondary"><History className="size-4" /> All Attempts</LinkButton>
      </div>
      <h1 className="text-2xl font-extrabold tracking-tight text-ink sm:text-3xl">{r.title}</h1>
      <p className="mt-1 mb-6 text-sm text-slate-500">{r.kind === "mock" ? "Mock test" : "Practice dialogue"}{r.submitted_at && ` · Submitted ${fmtDateTime(r.submitted_at)}`}</p>

      {r.demo_scoring && (
        <div className="mb-4 flex items-center gap-2 rounded-lg bg-amber-50 px-4 py-3 text-sm text-amber-800 ring-1 ring-amber-200">
          <Info className="size-4 shrink-0" /> Development mode: speech recognition and/or AI evaluation are simulated. Scores are not meaningful.
        </div>
      )}

      {!r.score_validated && !practiceOnly && !scoring && (
        <div className="mb-4 flex items-center gap-2 rounded-lg bg-amber-50 px-4 py-3 text-sm text-amber-800 ring-1 ring-amber-200">
          <Info className="size-4 shrink-0" /> Staff view: scores for this language are turned off in Admin &gt; Settings &gt; Scores, so students see the feedback below without this score.
        </div>
      )}

      {scoring ? (
        <Card className="flex items-center gap-4 p-6">
          <Loader2 className="size-6 animate-spin text-brand-500" />
          <div><div className="font-semibold">Scoring your answers…</div>
            <div className="text-sm text-slate-500">{totalSegs - r.pending_segments} of {totalSegs} segments done. We will also email you when your results are ready.</div></div>
        </Card>
      ) : practiceOnly ? (
        <Card className="p-6">
          <div className="flex items-start gap-3">
            <Info className="mt-0.5 size-5 shrink-0 text-brand-600" />
            <div>
              <div className="font-semibold">Practice feedback</div>
              <p className="mt-1 text-sm text-slate-600">{r.score_notice}</p>
              <p className="mt-2 text-sm text-slate-600">Open each segment to see what we heard, each error with an explanation, and a suggested version.</p>
            </div>
          </div>
        </Card>
      ) : null}

      {!scoring && (
        <>
          <Card className="grid gap-5 p-4 sm:p-5 lg:grid-cols-[minmax(0,0.8fr)_minmax(0,1.4fr)] lg:gap-6">
            {done ? <ScorePanel r={r} /> : practiceOnly ? null : (
              <div className="flex items-center justify-center rounded-xl bg-brand-50 p-6 text-center text-sm text-slate-600">
                Some segments are waiting for a teacher. Your score appears once they are marked.
              </div>
            )}
            <CriteriaList s={r.summary} wide={practiceOnly} />
          </Card>
          <p className="mt-3 flex items-center gap-1.5 text-sm text-slate-600"><Info className="size-4 shrink-0" />
            This is an AI-generated estimated score and is not an official NAATI CCL result.</p>
        </>
      )}

      <h2 className="mt-8 border-t border-slate-200 pt-6 text-sm font-bold uppercase tracking-wide text-brand-700">Detailed Segment Feedback</h2>
      {r.dialogues.map((d) => (
        <section key={d.dialogue_attempt_id} className={r.kind === "mock" ? "mt-6" : "mt-3"}>
          {r.kind === "mock" && <div className="mb-3 flex flex-wrap items-end justify-between gap-2">
            <div>
              <div className="text-xs font-semibold uppercase tracking-wide text-brand-600">Dialogue {d.position}{d.topic ? ` · ${d.topic}` : ""}</div>
              <h2 className="text-lg font-semibold">{d.title}</h2>
            </div>
            {d.score !== null && (
              <div className="text-right text-sm">
                <span className="text-xl font-semibold tabular-nums">{d.score}</span><span className="text-slate-500">/{d.maximum_score}</span>
                <span className="ml-2 text-slate-500">({fmtDed(d.deductions.accuracy)} accuracy, {fmtDed(d.deductions.language)} language, {fmtDed(d.deductions.fluency)} fluency{d.deductions.repeats ? `, ${fmtDed(d.deductions.repeats)} repeats` : ""})</span>
              </div>
            )}
          </div>}
          {r.kind === "mock" && d.total_repeats > 0 && (
            <p className="mb-3 text-sm text-slate-600">
              <b>{d.total_repeats} segment repeat{d.total_repeats > 1 ? "s" : ""}</b>
              {d.penalised_repeats > 0 ? `, ${d.penalised_repeats} penalised${d.deductions.repeats != null ? ` (${fmtDed(d.deductions.repeats)})` : ""}` : ", no penalty"}
              {d.repeats.length > 0 && <span className="text-slate-500"> · {d.repeats.map((x) => `segment ${x.segment}: ${x.attempts} attempts`).join(", ")}</span>}
            </p>
          )}
          <div className="space-y-2">
            {d.segments.map((s, i) => (
              <SegmentResultCard key={s.segment_attempt_id} seg={s} defaultOpen={i === 0 && !scoring}
                recordingUrl={`/api/attempts/${r.id}/segments/${s.segment_attempt_id}/recording`} />
            ))}
          </div>
        </section>
      ))}

      {r.history.length > 1 && (
        <Card className="mt-8 overflow-hidden">
          <div className="px-5 py-4 font-semibold">Your attempts at this {r.kind === "mock" ? "mock test" : "dialogue"}</div>
          <ul className="divide-y divide-slate-100 border-t border-slate-100">
            {r.history.map((h) => (
              <li key={h.id}>
                <Link href={`/results/${h.id}`} className="flex items-center justify-between px-5 py-3 text-sm hover:bg-slate-50">
                  <span>{h.submitted_at ? fmtDate(h.submitted_at) : ""}{h.id === r.id && <span className="ml-2 text-slate-400">(this attempt)</span>}</span>
                  <span className="flex items-center gap-2 tabular-nums">{h.total_score !== null ? `${h.total_score}/${h.maximum_score}` : practiceOnly ? "Feedback" : "Scoring…"}{h.result && <Badge tone={h.result === "Pass" ? "green" : "red"}>{h.result}</Badge>}</span>
                </Link>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </>
  );
}

function ScorePanel({ r }: { r: Results }) {
  const score = r.total_score!;
  const { pass, safe } = r.thresholds;
  const above = r.kind === "mock" ? r.result === "Pass" : score >= pass;
  const label = !above ? "Below Pass Threshold" : score >= safe ? "Above Safe Threshold" : "Above Pass Threshold";
  const Icon = above ? CircleCheck : CircleAlert;
  return (
    <div className="flex flex-col items-center justify-center rounded-xl bg-brand-50 px-5 py-7 text-center">
      <h2 className="text-xl font-bold text-brand-950">{r.kind === "mock" ? "Mock Test Score" : "Dialogue Score"}</h2>
      <div className="mt-3 flex items-baseline gap-2 tabular-nums">
        <span className="text-6xl font-extrabold tracking-tight text-brand-600 sm:text-7xl">{score}</span>
        <span className="text-3xl font-bold text-slate-500 sm:text-4xl">/ {r.maximum_score}</span>
      </div>
      <div className="mt-5 h-3.5 w-full max-w-64 overflow-hidden rounded-full bg-slate-200" role="img" aria-label={`${score} out of ${r.maximum_score}`}>
        <div className="h-full rounded-full bg-brand-600" style={{ width: `${Math.min(100, (100 * score) / r.maximum_score)}%` }} />
      </div>
      <span className={cx("mt-5 inline-flex items-center gap-2 rounded-xl px-4 py-1.5 text-sm font-semibold",
        above ? "bg-brand-100 text-brand-800" : "bg-amber-100 text-amber-900")}>
        <Icon className="size-4" /> {label}
      </span>
      <div className="mt-3 text-sm text-slate-700">Pass: {pass} <span className="mx-2 text-slate-400">|</span> Safe: {safe}</div>
      {r.reasons.length > 0 && <ul className="mt-3 space-y-1 text-left text-xs text-rose-700">{r.reasons.map((x) => <li key={x}>{x}</li>)}</ul>}
      {r.scoring_status === "Failed" && <Badge tone="amber" className="mt-3">Some segments are waiting for a teacher</Badge>}
    </div>
  );
}

function CriteriaList({ s, wide }: { s: CriteriaSummary; wide?: boolean }) {
  const rows: { icon: LucideIcon; title: string; text: string }[] = [
    { icon: Target, title: "Accuracy and Completeness", text: s.accuracy.text },
    { icon: MessageSquareText, title: "Language Quality", text: s.language.text },
    { icon: AudioLines, title: "Fluency", text: s.fluency.text },
    { icon: Repeat2, title: "Number of Repeats", text: s.repeats.text },
  ];
  return (
    <ul className={cx("grid content-center gap-3", !wide && "lg:border-l lg:border-slate-200 lg:pl-6", wide && "lg:col-span-2")}>
      {rows.map(({ icon: Icon, title, text }) => (
        <li key={title} className="flex items-start gap-4 rounded-xl bg-brand-50 p-3.5">
          <span className="grid size-11 shrink-0 place-items-center rounded-lg bg-brand-100 text-brand-600"><Icon className="size-6" aria-hidden /></span>
          <div className="min-w-0">
            <h3 className="font-bold text-ink">{title}</h3>
            <p className="mt-0.5 text-sm leading-snug text-slate-700">{text}</p>
          </div>
        </li>
      ))}
    </ul>
  );
}
