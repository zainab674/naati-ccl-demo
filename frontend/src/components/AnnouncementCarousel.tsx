"use client";

import { CalendarClock, ChevronLeft, ChevronRight, ExternalLink } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { fmtDateTime } from "@/lib/api";
import { cx } from "./ui";

export type Announcement = {
  id: string; kind: string; kind_label: string; title: string; body: string; event_at: string | null;
  link_url: string; link_label: string; language_name: string | null;
};

const ROTATE_MS = 7000;

/** Dashboard announcement strip: live sessions, 1-on-1 classes and news. Rotates until the student interacts with it. */
export default function AnnouncementCarousel({ items }: { items: Announcement[] }) {
  const [i, setI] = useState(0);
  const [paused, setPaused] = useState(false);
  const n = items.length;
  useEffect(() => {
    if (n < 2 || paused) return;
    const t = setInterval(() => setI((x) => (x + 1) % n), ROTATE_MS);
    return () => clearInterval(t);
  }, [n, paused]);
  if (!n) return null;
  const a = items[Math.min(i, n - 1)];
  const go = (to: number) => { setPaused(true); setI((to + n) % n); };
  const external = a.link_url.startsWith("http");

  // A thin one-line card in the top bar, like a small ad (client, 2026-12-17/18): the details and link beside it,
  // arrows only when there are several.
  return (
    <section aria-roledescription="carousel" aria-label="Announcements"
      className="flex min-w-0 items-center py-1.5 sm:h-10 sm:py-0 gap-1 rounded-xl border-l-4 border-brand-600 bg-white pl-2 pr-1.5 text-sm text-ink shadow-sm ring-1 ring-slate-200"
      onMouseEnter={() => setPaused(true)} onFocus={() => setPaused(true)}>
      {n > 1 && <button onClick={() => go(i - 1)} aria-label="Previous announcement" className="rounded p-0.5 text-brand-700 hover:bg-brand-100">
        <ChevronLeft className="size-4" /></button>}
      <div className="flex min-w-0 flex-1 flex-wrap items-center gap-x-2 gap-y-0.5 overflow-hidden px-1 sm:flex-nowrap" aria-live={paused ? "polite" : "off"}>
        <span className="shrink-0 rounded-full bg-brand-600 px-2 py-0.5 text-[11px] font-semibold text-white">{a.kind_label}</span>
        <strong className="min-w-0 truncate font-semibold md:max-w-[32ch] md:shrink-0" title={a.title}>{a.title}</strong>
        {a.body && <span className="hidden min-w-0 truncate text-slate-500 md:inline" title={a.body}>{a.body}</span>}
        {a.event_at && <span className="inline-flex shrink-0 items-center gap-1 text-xs text-brand-800/80"><CalendarClock className="size-3.5" /> {fmtDateTime(a.event_at)}</span>}
        {a.language_name && <span className="hidden shrink-0 text-xs sm:inline text-brand-800/70">{a.language_name}</span>}
      </div>
      {a.link_url && (external
        ? <a href={a.link_url} target="_blank" rel="noreferrer" className="inline-flex shrink-0 items-center gap-1 rounded-full bg-brand-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-brand-700">
            {a.link_label || "Open"} <ExternalLink className="size-3" /></a>
        : <Link href={a.link_url} className="inline-flex shrink-0 items-center rounded-full bg-brand-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-brand-700">
            {a.link_label || "Open"}</Link>)}
      {n > 1 && (
        <>
          <span className="hidden shrink-0 gap-1 px-1 sm:flex">
            {items.map((x, k) => (
              <button key={x.id} onClick={() => go(k)} aria-label={`Announcement ${k + 1} of ${n}`} aria-current={k === i}
                className={cx("h-1.5 rounded-full transition-all", k === i ? "w-3 bg-brand-600" : "w-1.5 bg-brand-300 hover:bg-brand-500")} />
            ))}
          </span>
          <button onClick={() => go(i + 1)} aria-label="Next announcement" className="rounded p-0.5 text-brand-700 hover:bg-brand-100">
            <ChevronRight className="size-4" /></button>
        </>
      )}
    </section>
  );
}
