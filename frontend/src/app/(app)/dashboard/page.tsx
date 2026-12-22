"use client";

import { ArrowRight, BookOpen, CalendarDays, ClipboardList, Compass, Headphones, Sparkles } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import AnnouncementCarousel from "@/components/AnnouncementCarousel";
import { useHeaderSlot, useUser } from "@/components/AppShell";
import AttemptRow from "@/components/AttemptRow";
import OnboardingTour, { type TourStep } from "@/components/OnboardingTour";
import { Card, cx, ErrorNote, LinkButton, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { courseAction, type Dashboard, type Performance, type TopicAverage } from "@/lib/student";

const TOUR: TourStep[] = [
  { title: "Welcome to NAATI CCL Prep", body: "A quick tour of where everything is. It takes under a minute, and you can open it again any time from the Take the tour link on your dashboard." },
  { target: "courses", title: "1. Start with a course", body: "Courses teach the CCL test step by step: how it works, note-taking, and tips. Start with the introduction course if you are new." },
  { target: "dialogue", title: "2. Practise dialogues", body: "Interpret one dialogue at a time. Your recording is marked by AI: you get each error, an explanation and a better version." },
  { target: "mock", title: "3. Take a full mock test", body: "Two dialogues in the real test format, scored out of 90, so you know where you stand before the exam." },
  { target: "performance", title: "4. Track your progress", body: "Your average scores and the categories to work on appear here after each practice dialogue or mock test." },
  { target: "attempts", title: "5. Review your attempts", body: "Every attempt you submit is listed here. Open one to replay your recording and read the feedback segment by segment." },
  { target: "nav-/resources", title: "6. Study resources", body: "Glossaries, ebooks, worksheets and videos for your language are in the Learning Hub." },
  { target: "nav-account", title: "7. Your account", body: "Set your language and test date, and manage your plan and payments here." },
  { title: "You are ready", body: "A good first step: open a course, then try one practice dialogue. Good luck with your CCL!" },
];

export default function DashboardPage() {
  const [d, setD] = useState<Dashboard | null>(null);
  const [error, setError] = useState("");
  const [tour, setTour] = useState(false);
  const { user } = useUser();

  useEffect(() => { api<Dashboard>("/dashboard").then(setD).catch((e) => setError(e.message)); }, []);
  // The announcement strip sits in the top bar, in the row of the Admin button (client, 2026-12-18).
  useHeaderSlot(d?.announcements.length ? <AnnouncementCarousel items={d.announcements} /> : null, [d]);

  if (error) return <ErrorNote>{error}</ErrorNote>;
  if (!d) return <Spinner />;

  return (
    <>
      <QuickActions d={d} onTour={() => setTour(true)} />

      {!d.user.has_active_plan && (
        <Card className="mb-6 flex flex-wrap items-center justify-between gap-4 bg-brand-50 p-5 ring-brand-100">
          <div className="text-sm text-brand-900">You&apos;re on the free plan: the introduction course and free dialogues are open. Choose a plan for every dialogue and full mock tests.</div>
          <LinkButton href="/pricing">See plans</LinkButton>
        </Card>
      )}

      {/* The score cards and chart always show; empty ones say "No data yet" (client, 2026-12-16). Scores of a language
          not validated yet are already left out by the API, so those students see the empty view with a note. */}
      <PerformanceSummary d={d} />
      <RecentAttempts d={d} />
      <OnboardingTour steps={TOUR} storageKey={`ccl-tour-done:${user.id}`} open={tour} onClose={() => setTour(false)} />
    </>
  );
}

function QuickActions({ d, onTour }: { d: Dashboard; onTour: () => void }) {
  const weakest = d.scores_shown ? d.performance.focus[0]?.topic : undefined;
  const course = d.recommended_course ? courseAction(d.recommended_course) : null;
  const cards = [
    { tour: "courses", icon: BookOpen, title: "Continue a Course", text: "Build your skills with step-by-step lessons and practical tips.",
      label: "Go to Courses", href: course?.href ?? "/courses" },
    { tour: "dialogue", icon: Headphones, title: "Practise a Dialogue", text: "Sharpen your interpreting skills with AI-scored practice dialogues.",
      label: "Practise Dialogue", href: `/mock-tests?mode=dialogue${weakest ? `&topic=${encodeURIComponent(weakest)}` : ""}` },
    { tour: "mock", icon: ClipboardList, title: "Take a Mock Test", text: "Experience a full CCL test and get a detailed performance report.",
      label: "Start Mock Test", href: "/mock-tests?mode=full" },
  ];
  const days = d.user.days_to_exam;
  // Client, Round 3: the greeting back on top, then a panel with a left-aligned heading and solid brand-colour cards,
  // each with a white pill button. The whole card is the link; the pill is its label.
  return (
    <section className="mb-8">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="!text-[#111] text-2xl font-bold sm:text-[1.75rem]">Welcome back, {d.user.first_name}!</h1>
          <p className="mt-1 text-sm text-slate-600">Here&apos;s a summary of your CCL exam preparation progress and recommendations.</p>
        </div>
        {days !== null && days >= 0 && (
          <span className="inline-flex items-center gap-1.5 rounded-full bg-brand-50 px-3 py-1.5 text-sm font-semibold text-brand-700">
            <CalendarDays className="size-4" /> {days} day{days === 1 ? "" : "s"} to your test
          </span>
        )}
      </div>
      <div className="mt-5 rounded-[14px] border-2 border-oet-panel-line bg-white p-5 sm:p-6">
        <h2 className="text-xl font-bold text-[#111] sm:text-2xl">What would you like to do today?</h2>
        <p className="mt-1 text-sm text-slate-600">Choose a learning activity to build your interpreting skills and track your progress.
          {" "}<button onClick={onTour} className="inline-flex items-center gap-1 font-semibold text-brand-700 hover:underline"><Compass className="size-3.5" /> Take the tour</button></p>
        <div className="mt-5 grid gap-5 md:grid-cols-3">
          {cards.map((c) => {
            const Icon = c.icon;
            return (
              <Link key={c.title} href={c.href} data-tour={c.tour} aria-label={`${c.title}: ${c.label}`}
                className="group flex flex-col items-start rounded-[12px] bg-brand-600 p-6 text-white transition hover:-translate-y-0.5 hover:bg-brand-700 hover:shadow-lg focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-brand-500">
                <Icon className="size-10" strokeWidth={1.5} aria-hidden />
                <h3 className="mt-4 text-lg font-bold leading-tight">{c.title}</h3>
                <p className="mb-5 mt-2 text-sm leading-relaxed text-white/90">{c.text}</p>
                <span className="mt-auto inline-flex h-10 items-center gap-2 rounded-full bg-white px-5 text-sm font-semibold text-ink">
                  {c.label} <ArrowRight className="size-4 transition-transform group-hover:translate-x-0.5" aria-hidden />
                </span>
              </Link>
            );
          })}
        </div>
      </div>
    </section>
  );
}

/** A score, or a short brand-coloured bar when there is none yet. */
function Score({ value, max, big }: { value: number | null; max: number; big?: boolean }) {
  return (
    <div className={cx("flex items-center justify-center gap-2 font-bold tabular-nums text-ink", big ? "text-4xl" : "text-2xl")}>
      {value === null
        ? <span role="img" aria-label="No score yet" className={cx("inline-block rounded-full bg-brand-600", big ? "h-1.5 w-10" : "h-1 w-6")} />
        : <span>{value}</span>}
      <span>/ {max}</span>
    </div>
  );
}

const PRACTISE = { href: "/mock-tests?mode=dialogue", label: "Practise Dialogues" };
const MOCK = { href: "/mock-tests?mode=full", label: "Take a Mock Test" };

/** Shown in place of a score that does not exist yet, with the activity that produces one. */
function NoData({ to = PRACTISE }: { to?: { href: string; label: string } }) {
  return (
    <div className="flex flex-col items-center gap-2">
      <span className="inline-block rounded-lg bg-white/80 px-3 py-1 text-xs font-medium text-slate-600 ring-1 ring-brand-100">No data yet</span>
      <Link href={to.href} className="inline-flex items-center gap-1 text-sm font-semibold text-brand-700 hover:underline">
        {to.label} <ArrowRight className="size-3.5" aria-hidden /></Link>
    </div>
  );
}

function Average({ title, value, max }: { title: string; value: number | null; max: number }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 rounded-xl bg-brand-100/60 p-4 text-center">
      <strong className="text-lg text-ink">{title}</strong>
      <Score value={value} max={max} />
      {value === null
        ? <NoData />
        : <div className="h-1.5 w-full overflow-hidden rounded-full bg-white"><div className="h-full bg-brand-600" style={{ width: `${(100 * value) / max}%` }} /></div>}
    </div>
  );
}

function PerformanceSummary({ d }: { d: Dashboard }) {
  const p = d.performance;
  const hasScores = [p.total_average, p.easy_average, p.difficult_average].some((v) => v !== null)
    || p.categories.some((c) => c.average !== null);
  return (
    <section data-tour="performance" className="rounded-[14px] border-2 border-oet-panel-line bg-oet-panel p-5 sm:p-6">
      {!d.scores_validated && d.scores_shown && (
        <p className="mb-4 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">Staff view: students of this language do not see these scores (turned off in Admin &gt; Settings &gt; Scores).</p>
      )}
      <h2 className="text-xl font-bold text-[#111] sm:text-2xl">Performance Summary</h2>
      <p className="mt-1 text-sm text-slate-600">Your overall results and performance by category. Complete a practice dialogue or mock test to see your scores.
        Estimated scores, not official NAATI results.</p>
      {/* scores_shown follows the student's chosen language; scores of attempts in a validated language can still
          appear, and then this note would contradict them. */}
      {!d.scores_shown && !hasScores && (
        <p className="mt-3 rounded-lg bg-white px-3 py-2 text-sm text-slate-600 ring-1 ring-brand-100">You get feedback on every practice attempt: the errors found,
          why they matter and a suggested version. Estimated scores will appear here once scoring for your language has been checked
          against certified examiners.</p>
      )}

      <div className="mt-5 grid gap-5 rounded-[12px] bg-white p-4 sm:p-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.35fr)]">
        <div className="grid gap-4 sm:grid-cols-[1.15fr_1fr]">
          <div className="flex min-h-56 flex-col items-center justify-center gap-4 rounded-xl bg-brand-100/60 p-5 text-center">
            <strong className="text-lg text-ink">Total Average</strong>
            <Score value={p.total_average} max={d.mock_max} big />
            {p.total_average === null ? <NoData to={MOCK} /> : (
              <div className="w-full">
                <div className="h-2 overflow-hidden rounded-full bg-white"><div className="h-full bg-brand-600" style={{ width: `${(100 * p.total_average) / d.mock_max}%` }} /></div>
                <div className="mt-2 text-xs text-slate-600">Average of last {p.mocks_counted} mock test{p.mocks_counted === 1 ? "" : "s"}</div>
              </div>
            )}
          </div>
          <div className="grid gap-4">
            <Average title="Easy" value={p.easy_average} max={d.dialogue_max} />
            <Average title="Difficult" value={p.difficult_average} max={d.dialogue_max} />
          </div>
        </div>

        <div className="border-t border-brand-100 pt-5 lg:border-l lg:border-t-0 lg:pl-5 lg:pt-0">
          <h3 className="text-lg font-bold text-ink">Your Performance per Category</h3>
          <p className="text-xs text-slate-600">Average of the last {d.average_over ?? "few"} completed practice dialogues per category · Out of {d.dialogue_max}</p>
          <CategoryChart p={p} max={d.dialogue_max} />
        </div>
      </div>

      {(p.total_average !== null || p.easy_average !== null || p.difficult_average !== null) && (
        <div className="mt-5 rounded-xl bg-white p-5">
          <strong className="flex items-center gap-1.5"><Sparkles className="size-4 text-brand-600" /> {p.message.title}</strong>
          <p className="mt-2 text-sm leading-relaxed text-slate-600">{p.message.text}</p>
        </div>
      )}
      {p.focus.length > 0 && (
        <div className="mt-4 rounded-xl bg-white p-5">
          <strong className="flex items-center gap-1.5"><Sparkles className="size-4 text-brand-600" /> Focus on These Topics</strong>
          <p className="mt-2 text-sm text-slate-600">Prioritise {p.focus.map((f, i) => (
            <span key={f.topic}>{i > 0 && (i === p.focus.length - 1 ? " and " : ", ")}<strong>{f.topic} ({f.average}/{d.dialogue_max})</strong></span>
          ))} to strengthen your performance.</p>
        </div>
      )}
    </section>
  );
}

function CategoryChart({ p, max }: { p: Performance; max: number }) {
  const m = p.markers;
  const lines = [{ label: `Conditional ${m.conditional}`, value: m.conditional, color: "#eab308" }, { label: `Pass ${m.pass}`, value: m.pass, color: "#dc2626" },
    { label: `Safe ${m.safe}`, value: m.safe, color: "#16a34a" }];
  const low = (c: TopicAverage) => c.average !== null && c.average < m.conditional;
  const empty = p.categories.every((c) => c.average === null);
  return (
    <div className="relative mt-4" role="img" aria-label={empty ? "No category scores yet" : `Average score per category out of ${max}`}>
      {p.categories.map((c) => (
        <div key={c.topic} className="my-2 grid grid-cols-[6.5rem_minmax(0,1fr)_3.25rem] items-center gap-2 sm:grid-cols-[9.5rem_minmax(0,1fr)_3.75rem] sm:gap-3">
          <div className={cx("text-right text-xs", low(c) ? "font-bold text-rose-700" : "text-slate-700")}>{c.topic}</div>
          <div className="relative h-3 rounded-full bg-slate-200/70" title={c.average === null ? `${c.topic}: not practised yet` : `${c.topic}: ${c.average} out of ${max}`}>
            {c.average !== null && <div className={cx("h-full rounded-full", low(c) ? "bg-rose-500" : "bg-brand-500")} style={{ width: `${(100 * c.average) / max}%` }} />}
            {lines.map((l) => <span key={l.label} className="absolute -top-1.5 h-6 border-l-2 border-dashed" style={{ left: `${(100 * l.value) / max}%`, borderColor: l.color }} />)}
          </div>
          <span className={cx("text-xs tabular-nums", c.average === null ? "text-slate-500" : "text-sm font-bold", low(c) && "text-rose-700")}>{c.average ?? "No data"}</span>
        </div>
      ))}
      {empty && (
        <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
          <div className="pointer-events-auto flex items-center gap-3 rounded-full bg-white px-4 py-2 text-sm shadow-md">
            <span className="font-medium text-ink">No data yet</span>
            <Link href={PRACTISE.href} className="inline-flex items-center gap-1 font-semibold text-brand-700 hover:underline">
              {PRACTISE.label} <ArrowRight className="size-3.5" aria-hidden /></Link>
          </div>
        </div>
      )}
      <div className="mt-4 flex flex-wrap justify-end gap-5 text-xs text-slate-600">
        {lines.map((l) => <span key={l.label} className="flex items-center gap-1.5"><i className="inline-block h-3.5 border-l-2 border-dashed" style={{ borderColor: l.color }} />{l.label}</span>)}
      </div>
    </div>
  );
}

function RecentAttempts({ d }: { d: Dashboard }) {
  const [tab, setTab] = useState<"passed" | "other">(d.recent[0]?.outcome === "passed" || !d.recent.length ? "passed" : "other");  // where the newest attempt is
  // Without visible scores there is nothing to sort by, so all attempts are listed together.
  const rows = d.scores_shown ? d.recent.filter((a) => a.outcome === tab || (tab === "other" && !a.outcome)) : d.recent;
  const tabClass = (on: boolean) => cx("border-b-[3px] px-1 py-3 text-sm font-bold", on ? "border-brand-600 text-brand-700" : "border-transparent text-slate-500");
  return (
    <section data-tour="attempts" className="mt-6 rounded-[14px] border-2 border-oet-panel-line bg-white p-6">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-[#111]">Recent Attempts</h2>
          <p className="text-sm text-slate-500">Review your completed dialogues and mock tests.</p>
        </div>
        <Link href="/attempts" className="shrink-0 text-sm text-brand-600 hover:underline">All attempts</Link>
      </div>
      {d.scores_shown && (
        <div role="tablist" aria-label="Attempt results" className="mt-3 flex gap-7 border-b border-slate-200">
          <button role="tab" aria-selected={tab === "passed"} className={tabClass(tab === "passed")} onClick={() => setTab("passed")}>Passed</button>
          <button role="tab" aria-selected={tab === "other"} className={tabClass(tab === "other")} onClick={() => setTab("other")}>Failed / Conditional</button>
        </div>
      )}
      {rows.length === 0 ? <p className="mt-4 text-sm text-slate-500">{d.recent.length ? (tab === "passed" ? "No passed attempts yet. See Failed / Conditional for the others." : "No failed or conditional attempts. See Passed for the others.") : "Your finished attempts will appear here."}</p>
        : <div className="-mx-6 mt-1 divide-y divide-slate-100">{rows.map((a) => <AttemptRow key={a.id} a={a} />)}</div>}
    </section>
  );
}
