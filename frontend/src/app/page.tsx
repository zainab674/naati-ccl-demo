import { ArrowRight, Check } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import type { CSSProperties } from "react";

import { cx } from "@/components/cx";
import { FeedbackPreview } from "@/components/landing/FeedbackPreview";
import { MotionRoot, Reveal, Stagger, StaggerItem } from "@/components/landing/motion";
import { Banner, btnPrimary, btnSecondary, FaqList, PlanCard, PublicPage, Reviews } from "@/components/public";
import { type Faq, getContent, getLanguages, getPlans, getTheme, type HomeContent, type PlanContent, type Review } from "@/lib/content";

export async function generateMetadata(): Promise<Metadata> {
  const [home, theme] = await Promise.all([getContent<HomeContent>("home"), getTheme()]);
  const name = theme?.name || "Benchmark Education";
  return {
    title: { absolute: home?.seo_title ? `${home.seo_title} | ${name}` : `${name} | NAATI CCL Practice` },
    description: home?.seo_description,
    openGraph: { title: home?.seo_title, description: home?.seo_description, type: "website" },
  };
}

// Light and flat, in Benchmark Education's red and white (edubenchmark.com): bold sans headings, red strips
// between sections, square-cornered boxes.
const h2 = "text-3xl font-bold tracking-tight text-ink sm:text-4xl";
const lead = "text-lg leading-relaxed text-slate-600";
type Stat = { value: string; label: string };

export default async function HomePage() {
  const [home, faq, reviews, plans, selfStudy, coaching, languages] = await Promise.all([
    getContent<HomeContent>("home"), getContent<Faq>("faq"), getContent<Review[]>("reviews"), getPlans(),
    getContent<PlanContent>("self-study"), getContent<PlanContent>("coaching"), getLanguages(),
  ]);
  const plan = (k: string) => plans.find((p) => p.key === k);
  const cta = home?.hero_cta || "Start free";
  // Filipino is the launch language, so it leads.
  const langs = [...languages].sort((a, b) => Number(b.code.startsWith("fil")) - Number(a.code.startsWith("fil")));

  // Facts only: the CCL test format (2 dialogues, 90 marks), the live language count, and the free start.
  const stats: Stat[] = [
    ...(languages.length ? [{ value: String(languages.length), label: "Languages paired with English" }] : []),
    { value: "2", label: "Dialogues in every mock test" },
    { value: "90", label: "Marks, scored like the real test" },
    { value: "Free", label: "Practice dialogue to start" },
  ];

  return (
    <MotionRoot>
    <PublicPage disclaimer={home?.disclaimer}>
      {/* Hero */}
      <section className="border-b border-slate-200 bg-[#f7f9fc] px-4 py-16 sm:px-6 sm:py-20">
        <div className="mx-auto grid max-w-6xl items-center gap-12 lg:grid-cols-12">
          <div className="rise lg:col-span-6">
            <p className="text-sm font-bold uppercase tracking-wider text-brand-600">NAATI CCL practice &amp; mock tests</p>
            <h1 className="mt-4 text-balance text-4xl font-bold leading-tight tracking-tight text-ink sm:text-5xl">
              {home?.hero_title || "Prepare for the NAATI CCL test"}
            </h1>
            {home?.hero_subtitle && <p className={cx(lead, "mt-5 max-w-[46ch]")}>{home.hero_subtitle}</p>}
            <div className="mt-8 flex flex-wrap gap-3">
              <Link href="/signup" className={cx(btnPrimary, "h-12 px-7 text-[15px]")}>{cta} <ArrowRight className="size-4" /></Link>
              <Link href="#plans" className={cx(btnSecondary, "h-12 px-7 text-[15px]")}>See plans</Link>
            </div>
            {langs.length > 0 && (
              <div className="mt-8">
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">English ⇄</p>
                <ul className="mt-2 flex flex-wrap gap-2">
                  {langs.map((l) => (
                    <li key={l.code} className="rounded border border-slate-300 bg-white px-2.5 py-1 text-sm text-slate-700">{l.name}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
          <div className="rise lg:col-span-6" style={{ "--d": "150ms" } as CSSProperties}><FeedbackPreview /></div>
        </div>
      </section>

      <Banner>Practice dialogues, mock tests and detailed feedback</Banner>

      {/* Facts, in bordered boxes like the course tiles on the main site. */}
      <section className="px-4 py-14 sm:px-6">
        <Stagger className="mx-auto grid max-w-6xl grid-cols-2 gap-5 md:grid-cols-4" gap={0.08}>
          {stats.map((s) => (
            <StaggerItem key={s.label} className="border-2 border-brand-600 bg-white px-5 py-6 text-center">
              <div className="text-4xl font-bold text-brand-600">{s.value}</div>
              <div className="mt-2 text-sm text-slate-600">{s.label}</div>
            </StaggerItem>
          ))}
        </Stagger>
      </section>

      <section className="bg-[#f7f9fc] px-4 py-16 sm:px-6 sm:py-20">
        <div className="mx-auto max-w-3xl text-center">
          <Reveal>
            <h2 className={h2}>See exactly where you lost marks</h2>
            <p className={cx(lead, "mt-4")}>Every Meaning Unit is checked for omissions, insertions and distortions, and your timing is measured from the recording.</p>
          </Reveal>
        </div>
      </section>

      {home?.features?.length ? (
        <section className="px-4 py-16 sm:px-6 sm:py-20">
          <div className="mx-auto max-w-6xl">
            <Reveal><h2 className={h2}>What you get</h2></Reveal>
            <Stagger className="mt-10 grid gap-6 md:grid-cols-2" gap={0.08}>
              {home.features.map((f) => (
                <StaggerItem key={f.title} className="rounded border-t-4 border-brand-600 bg-white p-7 shadow-sm ring-1 ring-slate-200">
                  <h3 className="flex items-start gap-2 text-lg font-bold text-ink"><Check className="mt-1 size-5 shrink-0 text-brand-600" />{f.title}</h3>
                  <p className="mt-2 leading-relaxed text-slate-600">{f.body}</p>
                </StaggerItem>
              ))}
            </Stagger>
          </div>
        </section>
      ) : null}

      {home?.how_it_works?.length ? (
        <>
          <Banner>How it works</Banner>
          <section className="px-4 py-16 sm:px-6 sm:py-20">
            <Stagger className="mx-auto grid max-w-6xl gap-10 md:grid-cols-3" gap={0.12}>
              {home.how_it_works.map((s, i) => (
                <StaggerItem key={s.title}>
                  <div className="flex size-12 items-center justify-center rounded bg-brand-600 text-xl font-bold text-white">{i + 1}</div>
                  <h3 className="mt-5 text-xl font-bold text-ink">{s.title}</h3>
                  <p className="mt-2 max-w-[34ch] leading-relaxed text-slate-600">{s.body}</p>
                </StaggerItem>
              ))}
            </Stagger>
          </section>
        </>
      ) : null}

      <section id="plans" className="scroll-mt-20 bg-[#f7f9fc] px-4 py-16 sm:px-6 sm:py-20">
        <div className="mx-auto max-w-6xl">
          <Reveal className="mx-auto max-w-2xl text-center">
            <h2 className={h2}>Plans</h2>
            <p className={cx(lead, "mt-3")}>Start free, then choose the plan that suits how you like to prepare.</p>
          </Reveal>
          <Stagger className="mx-auto mt-12 grid max-w-5xl gap-6 md:grid-cols-2" gap={0.1}>
            <StaggerItem className="flex [&>div]:flex-1"><PlanCard plan={plan("self-study")} content={selfStudy} highlight /></StaggerItem>
            <StaggerItem className="flex [&>div]:flex-1"><PlanCard plan={plan("coaching")} content={coaching} /></StaggerItem>
          </Stagger>
        </div>
      </section>

      {reviews?.length ? (
        <section className="px-4 py-16 sm:px-6 sm:py-20">
          <div className="mx-auto max-w-6xl">
            <Reveal><h2 className={h2}>What students say</h2></Reveal>
            <Reveal className="mt-10" delay={0.1}><Reviews reviews={reviews} /></Reveal>
          </div>
        </section>
      ) : null}

      {faq?.length ? (
        <section id="faq" className="scroll-mt-20 px-4 py-16 sm:px-6 sm:py-20">
          <div className="mx-auto max-w-3xl">
            <Reveal><h2 className={cx(h2, "text-center")}>Frequently asked questions</h2></Reveal>
            <Reveal className="mt-10" delay={0.1}><FaqList faq={faq} /></Reveal>
          </div>
        </section>
      ) : null}

      <section className="bg-brand-600 px-4 py-16 text-center sm:px-6 sm:py-20">
        <h2 className="mx-auto max-w-[24ch] text-balance text-3xl font-bold text-white sm:text-4xl">Try a free practice dialogue today</h2>
        <p className="mt-3 text-lg text-white/90">No payment needed to start.</p>
        <div className="mt-8 flex justify-center">
          <Link href="/signup" className="inline-flex h-12 items-center gap-2 rounded bg-white px-8 text-[15px] font-bold text-brand-700 transition-colors hover:bg-brand-50">
            {cta} <ArrowRight className="size-4" />
          </Link>
        </div>
      </section>
    </PublicPage>
    </MotionRoot>
  );
}
