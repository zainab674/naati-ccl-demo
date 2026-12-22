"use client";

import { CircleCheck, CircleX, Timer } from "lucide-react";
import { motion, useInView } from "motion/react";
import { type CSSProperties, useRef } from "react";

import { cx } from "../cx";
import { EASE, useReduced } from "./motion";

/**
 * Example of one segment's feedback, built from the same vocabulary as SegmentResultCard.
 * The content is the worked example from docs/SCORING_BRIEF.md and is labelled "Example" on the page.
 * Deduction values mirror the default scoring config; this is illustration only, not live scoring.
 * The marking plays out in order: source, each Meaning Unit, timing.
 */
const ROWS = [
  { ok: true, label: "MU 1", text: "Your appointment", said: "Ang appointment ninyo" },
  { ok: true, label: "MU 2", text: "is on Tuesday", said: "ay sa Martes" },
  { ok: false, label: "MU 3 · Distortion", text: "at 10:30 in the morning", said: "alas-diyes ng umaga", fix: "alas-diyes y medya ng umaga", ded: "−1" },
];

// Deterministic bar heights for the recording strip (no randomness, so server and client render the same).
const BARS = [3, 5, 8, 6, 9, 7, 4, 8, 10, 6, 7, 9, 5, 8, 6, 9, 7, 5, 8, 4, 6, 3];
// The rows rise in one after another with CSS alone, so the card is never blank while scripts load.
const delay = (i: number) => ({ "--d": `${250 + i * 160}ms` }) as CSSProperties;

export function FeedbackPreview() {
  const ref = useRef<HTMLElement>(null);
  const inView = useInView(ref, { once: true, amount: 0.4 });
  const reduce = useReduced();

  return (
    <figure ref={ref} aria-label="Example of segment feedback" className="relative">
      <div className="overflow-hidden rounded-lg bg-white text-ink shadow-[0_20px_50px_-25px_rgb(0_0_0/0.35)] ring-1 ring-slate-200">
        <div className="flex items-center justify-between gap-3 border-b border-slate-200 bg-slate-50 px-5 py-4">
          <div className="flex items-center gap-2.5">
            <span className="rounded-md bg-brand-600 px-2 py-0.5 text-xs font-semibold text-white">Segment 4</span>
            <span className="text-xs text-slate-500">Sample answer</span>
          </div>
          <span className="rounded-md bg-amber-100 px-2 py-0.5 text-[11px] font-semibold text-amber-800">Example</span>
        </div>

        <div className="space-y-4 px-5 py-5">
          <p style={delay(0)} className="rise text-[15px] leading-relaxed text-slate-800">
            &ldquo;Your appointment is on Tuesday at 10:30 in the morning.&rdquo;
          </p>

          <ul className="divide-y divide-slate-200 overflow-hidden rounded-md ring-1 ring-slate-200">
            {ROWS.map((r, i) => (
              <li key={r.label} style={delay(i + 1)} className={cx("rise relative flex items-start gap-3 px-4 py-3", !r.ok && "bg-rose-50")}>
                {!r.ok && !reduce && (
                  <motion.span aria-hidden className="absolute inset-0 ring-2 ring-inset ring-rose-400/70"
                    initial={{ opacity: 0 }} animate={inView ? { opacity: [0, 1, 0] } : undefined}
                    transition={{ delay: 1.0, duration: 1.2, ease: "easeOut" }} />
                )}
                {r.ok
                  ? <CircleCheck className="mt-0.5 size-4 shrink-0 text-emerald-600" />
                  : <CircleX className="mt-0.5 size-4 shrink-0 text-rose-600" />}
                <div className="min-w-0 flex-1 text-sm">
                  <div className="flex flex-wrap items-baseline gap-x-2">
                    <span className={cx("text-xs font-semibold", r.ok ? "text-slate-400" : "text-rose-600")}>{r.label}</span>
                    <span className="font-medium text-ink">{r.text}</span>
                  </div>
                  <div className="mt-0.5 text-slate-500">You said: <bdi lang="fil" className={cx(!r.ok && "text-rose-600 line-through decoration-rose-400/60")}>{r.said}</bdi></div>
                  {r.fix && <div className="mt-0.5 text-emerald-700">Suggested: <bdi lang="fil">{r.fix}</bdi></div>}
                </div>
                <span className={cx("text-sm font-semibold tabular-nums", r.ded ? "text-rose-600" : "text-slate-300")}>{r.ded ?? "0"}</span>
              </li>
            ))}
          </ul>

          <div style={delay(4)} className="rise rounded-md bg-slate-50 px-4 py-3 ring-1 ring-slate-200">
            <div className="flex items-center justify-between gap-3 text-sm">
              <span className="flex items-center gap-2 font-medium text-ink"><Timer className="size-4 text-amber-600" />Started after 6.2 s</span>
              <span className="font-semibold tabular-nums text-rose-600">−0.5</span>
            </div>
            <div aria-hidden className="relative mt-3 flex h-7 items-end gap-[3px]">
              {!reduce && (
                <motion.div className="pointer-events-none absolute inset-y-[-4px] left-0 w-full"
                  initial={{ x: "26%", opacity: 0 }}
                  animate={inView ? { x: ["26%", "100%"], opacity: [0, 1, 1, 0] } : undefined}
                  transition={{ delay: 1.6, duration: 3.4, ease: "easeInOut", repeat: Infinity, repeatDelay: 0.8 }}>
                  <span className="block h-full w-0.5 rounded-full bg-ink" />
                </motion.div>
              )}
              <div className="mr-1 h-full w-[26%] rounded-sm border border-dashed border-amber-400 bg-amber-50" />
              {BARS.map((h, i) => (
                <motion.span key={i} className="max-w-2 flex-1 origin-bottom rounded-full bg-gradient-to-t from-brand-600 to-brand-300"
                  style={{ height: `${h * 10}%` }}
                  initial={false}
                  animate={reduce || !inView ? undefined : { scaleY: [0.2, 1] }}
                  transition={{ delay: 0.9 + i * 0.025, duration: 0.5, ease: EASE }} />
              ))}
            </div>
          </div>
        </div>

        <div className="flex items-center justify-between border-t border-brand-700 bg-brand-600 px-5 py-4">
          <span className="text-sm font-medium text-white/90">Segment deductions</span>
          <span className="font-display text-xl font-semibold tabular-nums text-white">−1.5</span>
        </div>
      </div>
    </figure>
  );
}
