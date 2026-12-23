"use client";

import { Star } from "lucide-react";
import { useEffect, useState } from "react";

import { Card, ErrorNote, Spinner } from "@/components/ui";
import { api } from "@/lib/api";

type Reviews = { average: number | null; count: number; reviews: { id: string; student: string; email: string; rating: number; review: string; updated_at: string }[] };

/** Admin > course: what students rated the course, newest first. */
export default function CourseReviews({ courseId }: { courseId: string }) {
  const [d, setD] = useState<Reviews | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { api<Reviews>(`/admin/courses/${courseId}/reviews`).then(setD).catch((e) => setError(e.message)); }, [courseId]);
  return (
    <Card className="mt-6 p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-semibold">Ratings and reviews</h2>
        {d && d.count > 0 && <span className="inline-flex items-center gap-1.5 text-sm font-semibold"><Star className="size-4 fill-current text-brand-600" />
          {d.average}/10 <span className="font-normal text-slate-500">from {d.count} rating{d.count === 1 ? "" : "s"}</span></span>}
      </div>
      {error ? <div className="mt-3"><ErrorNote>{error}</ErrorNote></div> : !d ? <Spinner /> : d.count === 0
        ? <p className="mt-2 text-sm text-slate-500">No ratings yet. Students rate the course at the end of its last lesson.</p>
        : (
          <ul className="mt-3 max-h-96 divide-y divide-slate-100 overflow-y-auto">
            {d.reviews.map((r) => (
              <li key={r.id} className="py-3 text-sm">
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <span><span className="font-semibold">{r.student}</span> <span className="text-slate-500">{r.email}</span></span>
                  <span className="text-slate-500"><span className="font-semibold text-ink">{r.rating}/10</span> · {new Date(r.updated_at).toLocaleDateString("en-AU")}</span>
                </div>
                {r.review && <p dir="auto" className="mt-1 whitespace-pre-wrap text-slate-700">{r.review}</p>}
              </li>
            ))}
          </ul>
        )}
    </Card>
  );
}
