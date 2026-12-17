"use client";

import { ArrowLeft, ArrowRight, X } from "lucide-react";
import { useCallback, useEffect, useLayoutEffect, useState } from "react";
import { createPortal } from "react-dom";

import { Button } from "./ui";

/** One step: what to point at (a [data-tour] name; none = a centred card) and what to say. */
export type TourStep = { target?: string; title: string; body: string };

const PAD = 8;       // space between the highlighted element and the spotlight edge
const CARD_W = 340;
const GAP = 16;      // space between the spotlight and the card (the arrow sits in it)

/** The first visible element with data-tour=name (the sidebar exists twice: desktop and the mobile drawer). */
function findTarget(name?: string): HTMLElement | null {
  if (!name) return null;
  for (const el of Array.from(document.querySelectorAll<HTMLElement>(`[data-tour="${name}"]`))) {
    const r = el.getBoundingClientRect();
    // Skip copies that are hidden or slid off screen (the closed mobile drawer).
    if (r.width > 0 && r.height > 0 && r.right > 0 && r.left < window.innerWidth && getComputedStyle(el).visibility !== "hidden") return el;
  }
  return null;
}

type Place = { rect: DOMRect | null; side: "right" | "left" | "bottom" | "top"; top: number; left: number; arrow: number };

function place(rect: DOMRect | null, cardH: number): Place {
  const vw = window.innerWidth, vh = window.innerHeight;
  const w = Math.min(CARD_W, vw - 24);
  if (!rect) return { rect, side: "bottom", top: Math.max(12, vh / 2 - cardH / 2), left: vw / 2 - w / 2, arrow: -1 };
  const clamp = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, v));
  const midY = rect.top + rect.height / 2, midX = rect.left + rect.width / 2;
  // Beside a narrow element (sidebar links) when there is room; else below or above it.
  if (rect.width < vw * 0.4 && rect.right + PAD + GAP + w < vw - 12) {
    const top = clamp(midY - cardH / 2, 12, vh - cardH - 12);
    return { rect, side: "right", top, left: rect.right + PAD + GAP, arrow: midY - top };
  }
  const left = clamp(midX - w / 2, 12, vw - w - 12);
  if (rect.bottom + PAD + GAP + cardH < vh - 12) return { rect, side: "bottom", top: rect.bottom + PAD + GAP, left, arrow: midX - left };
  if (rect.top - PAD - GAP - cardH > 12) return { rect, side: "top", top: rect.top - PAD - GAP - cardH, left, arrow: midX - left };
  return { rect, side: "bottom", top: clamp(vh - cardH - 12, 12, vh), left, arrow: -1 };  // tall element: card over it
}

/** A guided tour: a spotlight on each part of the page, with a card and an arrow saying what it is for.
 *  Shown once per user (remembered in this browser); `open` restarts it. */
export default function OnboardingTour({ steps, storageKey, open, onClose }:
  { steps: TourStep[]; storageKey: string; open?: boolean; onClose?: () => void }) {
  const [i, setI] = useState(0);
  const [auto, setAuto] = useState(false);  // first visit: opens by itself
  const show = auto || !!open;
  const [pos, setPos] = useState<Place | null>(null);
  const [card, setCard] = useState<HTMLDivElement | null>(null);

  useEffect(() => {
    let seen = true;
    try { seen = localStorage.getItem(storageKey) === "1"; } catch { /* storage unavailable: don't nag */ }
    if (!seen) { const t = setTimeout(() => setAuto(true), 600); return () => clearTimeout(t); }
  }, [storageKey]);

  const finish = useCallback(() => {
    try { localStorage.setItem(storageKey, "1"); } catch { /* ignore */ }
    setAuto(false); setI(0); setPos(null); onClose?.();
  }, [storageKey, onClose]);

  const step = steps[i];
  const measure = useCallback(() => {
    if (!step) return;
    const el = findTarget(step.target);
    setPos(place(el ? el.getBoundingClientRect() : null, card?.offsetHeight ?? 200));
  }, [step, card]);

  // Bring the step's element into view, then measure; follow scrolling and resizing.
  useLayoutEffect(() => {
    if (!show || !step) return;
    findTarget(step.target)?.scrollIntoView({ block: "center", behavior: "smooth" });
    const f = requestAnimationFrame(measure);
    const t = setTimeout(measure, 450);  // after the smooth scroll
    window.addEventListener("resize", measure);
    window.addEventListener("scroll", measure, true);
    return () => { cancelAnimationFrame(f); clearTimeout(t); window.removeEventListener("resize", measure); window.removeEventListener("scroll", measure, true); };
  }, [show, step, measure]);

  useEffect(() => {
    if (!show) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") finish();
      else if (e.key === "ArrowRight") setI((x) => Math.min(x + 1, steps.length - 1));
      else if (e.key === "ArrowLeft") setI((x) => Math.max(x - 1, 0));
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [show, finish, steps.length]);

  if (!show || !step) return null;
  const r = pos?.rect;
  const last = i === steps.length - 1;
  const w = typeof window !== "undefined" ? Math.min(CARD_W, window.innerWidth - 24) : CARD_W;
  const arrowCls = "absolute size-4 rotate-45 bg-white";
  const arrow = pos && pos.arrow >= 0 ? (
    pos.side === "right" ? <span className={arrowCls} style={{ left: -8, top: Math.max(16, Math.min(pos.arrow - 8, (card?.offsetHeight ?? 200) - 32)) }} />
      : pos.side === "bottom" ? <span className={arrowCls} style={{ top: -8, left: Math.max(16, Math.min(pos.arrow - 8, w - 32)) }} />
      : pos.side === "top" ? <span className={arrowCls} style={{ bottom: -8, left: Math.max(16, Math.min(pos.arrow - 8, w - 32)) }} />
      : null) : null;

  // On <body>, so it covers the fixed sidebar too (inside the page it would sit under it).
  return createPortal(
    <div className="fixed inset-0 z-[100]" role="dialog" aria-modal="true" aria-labelledby="tour-title">
      {/* The dimmed page with a hole over the element (a huge shadow around the spotlight box). */}
      {r ? (
        <div className="pointer-events-none absolute rounded-xl ring-2 ring-brand-400 transition-all duration-300"
          style={{ top: r.top - PAD, left: r.left - PAD, width: r.width + PAD * 2, height: r.height + PAD * 2,
            boxShadow: "0 0 0 9999px rgba(15, 23, 42, 0.6)" }} />
      ) : <div className="absolute inset-0 bg-slate-900/60" />}
      <div className="absolute inset-0" onClick={finish} aria-hidden />
      <div ref={setCard} className="absolute rounded-xl bg-white p-5 shadow-2xl transition-[top,left] duration-300"
        style={{ width: w, top: pos?.top ?? -9999, left: pos?.left ?? -9999 }}>
        {arrow}
        <button onClick={finish} aria-label="Close the tour" className="absolute right-3 top-3 rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-ink">
          <X className="size-4" /></button>
        <p className="text-xs font-semibold uppercase tracking-wide text-brand-600">Step {i + 1} of {steps.length}</p>
        <h2 id="tour-title" className="mt-1 pr-6 text-lg font-bold text-ink">{step.title}</h2>
        <p className="mt-2 text-sm leading-relaxed text-slate-600">{step.body}</p>
        <div className="mt-4 flex items-center justify-between gap-2">
          <div className="flex gap-1" aria-hidden>
            {steps.map((_, k) => <span key={k} className={`h-1.5 rounded-full ${k === i ? "w-4 bg-brand-600" : "w-1.5 bg-slate-300"}`} />)}
          </div>
          <div className="flex gap-2">
            {i === 0 ? <Button size="sm" variant="ghost" onClick={finish}>Skip</Button>
              : <Button size="sm" variant="ghost" onClick={() => setI(i - 1)}><ArrowLeft className="size-4" /> Back</Button>}
            <Button size="sm" autoFocus onClick={() => (last ? finish() : setI(i + 1))}>
              {last ? "Finish" : <>Next <ArrowRight className="size-4" /></>}</Button>
          </div>
        </div>
      </div>
    </div>,
    document.body,
  );
}
