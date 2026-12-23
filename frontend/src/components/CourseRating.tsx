"use client";

import { Star } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { createPortal } from "react-dom";

import { Button, cx, ErrorNote, inputClass, SuccessNote } from "@/components/ui";
import { api } from "@/lib/api";

type Review = { rating: number | null; review: string };

const STARS = Array.from({ length: 10 }, (_, i) => i + 1);
const MAX_REVIEW = 2000;

/** "Rate This Course": a rating out of 10 and an optional review, one per student and course, editable later. */
export default function CourseRating({ courseId }: { courseId: string }) {
  const [saved, setSaved] = useState<Review | null>(null);
  const [rating, setRating] = useState<number | null>(null);
  const [hover, setHover] = useState<number | null>(null);
  const [review, setReview] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let stale = false;
    api<Review>(`/courses/${courseId}/review`)
      .then((r) => { if (!stale) { setSaved(r); setRating(r.rating); setReview(r.review); } })
      .catch((e) => { if (!stale) setError(e.message); });
    return () => { stale = true; };
  }, [courseId]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!rating) { setError("Click a star to choose your rating first."); return; }
    setBusy(true);
    setError("");
    try {
      const r = await api<Review>(`/courses/${courseId}/review`, { method: "PUT", json: { rating, review } });
      setSaved(r);
      setReview(r.review);
      setDone(true);
    } catch (err) { setError((err as Error).message); }
    setBusy(false);
  };

  const lit = hover ?? rating ?? 0;
  return (
    <form onSubmit={submit} className="rounded-xl border border-brand-200 bg-brand-50 p-6 text-slate-700">
      <div className="flex items-center gap-3">
        <span className="flex size-12 shrink-0 items-center justify-center rounded-lg bg-brand-100"><Star className="size-6 text-brand-600" /></span>
        <h2 className="!m-0 text-xl font-semibold !text-brand-600">Rate This Course</h2>
      </div>
      <p className="mt-3 text-sm">How was your learning experience? Your honest feedback helps us improve the course and support future CCL candidates.</p>

      <fieldset className="mt-4" onMouseLeave={() => setHover(null)}>
        <legend className="text-sm font-semibold">How would you rate this course?</legend>
        <p className="mt-0.5 text-sm text-slate-500">Click a star to select your rating out of 10.</p>
        <div className="mt-2 grid max-w-md grid-cols-5 gap-y-2 sm:grid-cols-10">
          {STARS.map((n) => (
            <label key={n} onMouseEnter={() => setHover(n)}
              className="flex cursor-pointer flex-col items-center gap-1 rounded-md py-1 text-xs has-focus-visible:ring-2 has-focus-visible:ring-brand-500">
              <input type="radio" name="course-rating" value={n} checked={rating === n} aria-label={`${n} out of 10`} className="sr-only"
                onChange={() => { setRating(n); setDone(false); setError(""); }} />
              <Star aria-hidden className={cx("size-7 text-brand-600", n <= lit && "fill-current")} strokeWidth={1.7} />
              <span className={cx(rating === n && "font-bold text-brand-700")}>{n}</span>
            </label>
          ))}
        </div>
        <p className="mt-1 text-xs text-slate-500">1 – Very dissatisfied · 10 – Very satisfied</p>
      </fieldset>

      <label className="mt-4 block text-sm font-semibold">Add a Review <span className="font-normal text-slate-500">(optional)</span>
        <textarea value={review} maxLength={MAX_REVIEW} placeholder="What did you find useful? What could be better?"
          onChange={(e) => { setReview(e.target.value); setDone(false); }} className={cx(inputClass, "mt-1 h-28 bg-white py-2 font-normal")} />
      </label>

      {error && <div className="mt-3"><ErrorNote>{error}</ErrorNote></div>}
      {done && <div className="mt-3" role="status"><SuccessNote>Thank you! Your feedback has been saved.</SuccessNote></div>}
      <Button type="submit" className="mt-4" loading={busy} disabled={!saved}>{saved?.rating ? "Update Review" : "Submit Review"}</Button>
    </form>
  );
}

/** The lesson text with its pasted "Rate This Course" block (marked by the class ccl-rating) swapped for an empty slot. */
function withRatingSlot(html: string) {
  if (!html.includes("ccl-rating")) return { html, marked: false };
  const doc = new DOMParser().parseFromString(html, "text/html");
  const stars = doc.querySelector(".ccl-rating");
  const block = stars?.closest("section") ?? stars;
  if (!block) return { html, marked: false };
  const slot = doc.createElement("div");
  slot.setAttribute("data-course-rating", "");
  slot.style.marginTop = "2rem";
  block.replaceWith(slot);
  return { html: doc.body.innerHTML, marked: true };
}

/** Lesson text (already sanitised by the server). Forms cannot survive the sanitiser, so where the pasted design has its
    "Rate This Course" block the working form takes its place. On the course's last lesson the form follows the text when
    the text has no such block. Give it a key per lesson: the text is read once. */
export function LessonHtml({ html, courseId, last }: { html: string; courseId: string; last: boolean }) {
  const [content] = useState(() => withRatingSlot(html));
  const [slot, setSlot] = useState<Element | null>(null);
  const find = useCallback((el: HTMLDivElement | null) => setSlot(el?.querySelector("[data-course-rating]") ?? null), []);

  return (
    <>
      {html && <div ref={find} className="lesson-html mt-4 text-slate-700" dangerouslySetInnerHTML={{ __html: content.html }} />}
      {slot && createPortal(<CourseRating courseId={courseId} />, slot)}
      {last && !content.marked && <div className="mt-8"><CourseRating courseId={courseId} /></div>}
    </>
  );
}
