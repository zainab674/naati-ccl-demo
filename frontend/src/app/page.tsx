import { ArrowRight, AudioLines, Check, ChevronDown, ClipboardCheck, GraduationCap, Timer } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import type { CSSProperties } from "react";

import { cx } from "@/components/cx";
import { FeedbackPreview } from "@/components/landing/FeedbackPreview";
import { MotionRoot, Reveal, Stagger, StaggerItem } from "@/components/landing/motion";
import { SamplePlayer } from "@/components/landing/SamplePlayer";
import { btnPrimary, btnSecondary, EnrolButton, PublicPage, Reviews, wideContainer } from "@/components/public";
import { type Faq, getContent, getLanguages, getPlans, getTheme, type HomeContent, PLAN_PAGES, type PlanContent, type Review } from "@/lib/content";

export async function generateMetadata(): Promise<Metadata> {
  const [home, theme] = await Promise.all([getContent<HomeContent>("home"), getTheme()]);
  const name = theme?.name || "Benchmark Education";
  return {
    title: { absolute: home?.seo_title ? `${home.seo_title} | ${name}` : `${name} | NAATI CCL Practice` },
    description: home?.seo_description,
    openGraph: { title: home?.seo_title, description: home?.seo_description, type: "website" },
  };
}

// Benchmark Education's red, white and charcoal. Buttons are pills, panels share one small radius (rounded-2xl).
const h2 = "text-balance text-3xl font-bold tracking-tight text-ink sm:text-4xl";
const lead = "text-pretty text-lg leading-relaxed text-slate-600";
const section = "scroll-mt-20 px-4 py-16 sm:px-6 sm:py-24";
const bigBtn = cx(btnPrimary, "h-12! px-7! text-[15px]! active:scale-[0.98]");

const FEATURE_ICONS = [AudioLines, ClipboardCheck, Timer, GraduationCap];

export default async function HomePage() {
  const [home, faq, reviews, plans, selfStudy, coaching, languages, theme] = await Promise.all([
    getContent<HomeContent>("home"), getContent<Faq>("faq"), getContent<Review[]>("reviews"), getPlans(),
    getContent<PlanContent>("self-study"), getContent<PlanContent>("coaching"), getLanguages(), getTheme(),
  ]);
  const cta = home?.hero_cta || "Start free";
  // Filipino is the launch language, so it leads.
  const langs = [...languages].sort((a, b) => Number(b.code.startsWith("fil")) - Number(a.code.startsWith("fil")));
  const photo = theme?.hero_url;

  return (
    <MotionRoot>
    <PublicPage disclaimer={home?.disclaimer} wide>
      {/* Hero: the pitch beside a worked feedback example. An admin photo (Settings > Theme) goes behind it when uploaded. */}
      <section className={cx("relative isolate overflow-hidden px-4 py-12 sm:px-6 sm:py-16 lg:py-20", photo ? "bg-[#1f2a36]" : "bg-gradient-to-b from-brand-50 to-white")}>
        {photo && (
          <>
            {/* eslint-disable-next-line @next/next/no-img-element -- admin-uploaded photo served by the API */}
            <img src={photo} alt="" className="absolute inset-0 -z-20 size-full object-cover" />
            <div className="absolute inset-0 -z-10 bg-[#1f2a36]/80 lg:bg-transparent lg:bg-gradient-to-r lg:from-[#1f2a36]/95 lg:via-[#1f2a36]/80 lg:to-[#1f2a36]/30" />
          </>
        )}
        <div className={cx(wideContainer, "grid items-center gap-12 lg:grid-cols-[1.1fr_1fr] lg:gap-16")}>
          <div className="rise">
            <h1 className={cx("max-w-[18ch] text-balance text-4xl font-bold leading-[1.1] tracking-tight sm:text-5xl", photo ? "text-white" : "text-ink")}>
              {home?.hero_title || "Prepare for the NAATI CCL test"}
            </h1>
            {home?.hero_subtitle && (
              <p className={cx("mt-5 max-w-[46ch] text-pretty text-lg leading-relaxed", photo ? "text-white/90" : "text-slate-600")}>{home.hero_subtitle}</p>
            )}
            <div className="mt-8 flex flex-wrap items-center gap-x-7 gap-y-4">
              <Link href="/signup" className={bigBtn}>{cta} <ArrowRight className="size-4" /></Link>
              <a href="#example" className={cx("py-2 text-[15px] font-semibold underline decoration-2 underline-offset-[6px] transition-colors",
                photo ? "text-white decoration-white/50 hover:decoration-white" : "text-ink decoration-brand-300 hover:decoration-brand-600")}>
                Hear an example
              </a>
            </div>
          </div>
          <div className="rise mx-auto w-full max-w-xl lg:max-w-none" style={{ "--d": "150ms" } as CSSProperties}><FeedbackPreview /></div>
        </div>
      </section>

      {langs.length > 0 && (
        <section className="border-y border-slate-200 px-4 py-10 sm:px-6">
          <div className={wideContainer}>
            <h2 className="text-lg font-bold text-ink">{langs.length > 1 ? `English paired with ${langs.length} languages` : `English and ${langs[0].name}`}</h2>
            <ul className="mt-5 grid grid-cols-2 gap-x-6 gap-y-5 sm:grid-cols-4 lg:grid-cols-7">
              {langs.map((l) => (
                <li key={l.code} className="leading-tight">
                  <span className="block font-semibold text-ink">{l.name}</span>
                  {l.native_name && l.native_name !== l.name && <span className="mt-1 block text-sm text-slate-500"><bdi lang={l.code}>{l.native_name}</bdi></span>}
                </li>
              ))}
            </ul>
          </div>
        </section>
      )}

      {/* The real clip from the player's equipment check: a sentence, then the chime. */}
      <section id="example" className={section}>
        <div className={wideContainer}>
          <Reveal className="max-w-2xl">
            <h2 className={h2}>Listen, wait for the chime, interpret</h2>
            <p className={cx(lead, "mt-4")}>Each segment plays, then a chime tells you to start. Your answer is recorded automatically. Press play to hear a short example.</p>
          </Reveal>
          <Reveal className="mt-10" delay={0.1}><SamplePlayer /></Reveal>
        </div>
      </section>

      {home?.features?.length ? (
        <section className={cx(section, "bg-[#f7f9fc]")}>
          <div className={cx(wideContainer, "grid gap-10 lg:grid-cols-[1fr_1.7fr] lg:gap-16")}>
            <div>
              <h2 className={cx(h2, "lg:sticky lg:top-28")}>Practice that shows you what to fix</h2>
            </div>
            <Stagger className="grid gap-x-10 gap-y-10 sm:grid-cols-2">
              {home.features.map((f, i) => {
                const Icon = FEATURE_ICONS[i % FEATURE_ICONS.length];
                return (
                  <StaggerItem key={f.title}>
                    <Icon aria-hidden className="size-7 text-brand-600" strokeWidth={1.75} />
                    <h3 className="mt-4 text-lg font-bold text-ink">{f.title}</h3>
                    <p className="mt-2 text-pretty leading-relaxed text-slate-600">{f.body}</p>
                  </StaggerItem>
                );
              })}
            </Stagger>
          </div>
        </section>
      ) : null}

      {/* Facts only: the CCL test format. */}
      <section className="px-4 pt-16 sm:px-6 sm:pt-24">
        <Reveal className={cx(wideContainer, "rounded-2xl bg-brand-600 px-6 py-10 text-white sm:px-12 sm:py-14")}>
          <h2 className="max-w-[24ch] text-balance text-3xl font-bold tracking-tight sm:text-4xl">Mock tests in the same format as the CCL</h2>
          <dl className="mt-10 grid gap-8 sm:grid-cols-3">
            {[["2", "dialogues in every mock test"], ["45", "marks for each dialogue"], ["90", "marks in total, as an estimated score"]].map(([n, label]) => (
              <div key={label} className="flex flex-col-reverse justify-end">
                <dt className="mt-2 max-w-[26ch] text-base">{label}</dt>
                <dd className="text-5xl font-bold tabular-nums tracking-tight sm:text-6xl">{n}</dd>
              </div>
            ))}
          </dl>
        </Reveal>
      </section>

      {home?.how_it_works?.length ? (
        <section id="how" className={section}>
          <div className={wideContainer}>
            <Reveal><h2 className={h2}>How it works</h2></Reveal>
            <Stagger className="mt-12 grid gap-10 md:auto-cols-fr md:grid-flow-col md:gap-8" gap={0.12}>
              {home.how_it_works.map((s, i) => (
                <StaggerItem key={s.title} className="border-t-2 border-brand-600 pt-6">
                  <h3 className="text-xl font-bold text-ink"><span className="mr-2 text-brand-600">{i + 1}.</span>{s.title}</h3>
                  <p className="mt-3 max-w-[38ch] text-pretty leading-relaxed text-slate-600">{s.body}</p>
                </StaggerItem>
              ))}
            </Stagger>
          </div>
        </section>
      ) : null}

      {plans.length > 0 && (
        <section id="plans" className={cx(section, "bg-[#f7f9fc]")}>
          <div className={wideContainer}>
            <Reveal className="max-w-2xl">
              <h2 className={h2}>Choose how you prepare</h2>
              <p className={cx(lead, "mt-4")}>Start free, then pick the plan that suits you.</p>
            </Reveal>
            <Stagger className={cx("mt-12 grid items-stretch gap-6", plans.length >= 3 ? "md:grid-cols-2 lg:grid-cols-3" : plans.length === 2 && "md:grid-cols-2")} gap={0.1}>
              {plans.map((p) => {
                const content = p.key === "self-study" ? selfStudy : p.key === "coaching" ? coaching : null;
                const included = p.features?.length ? p.features : content?.included ?? [];
                const tagline = p.tagline || content?.tagline;
                return (
                  <StaggerItem key={p.key} className={cx("flex flex-col rounded-2xl bg-white p-6 sm:p-8", p.highlight ? "ring-2 ring-brand-600" : "ring-1 ring-slate-200")}>
                    <h3 className="text-2xl font-bold text-ink">{p.name || content?.title}</h3>
                    {tagline && <p className="mt-2 text-pretty leading-relaxed text-slate-600">{tagline}</p>}
                    {p.price_display && <p className="mt-5 text-3xl font-bold tracking-tight text-ink">{p.price_display}</p>}
                    <ul className="mt-6 flex-1 space-y-3">
                      {included.map((f) => (
                        <li key={f} className="flex gap-3 text-slate-700"><Check aria-hidden className="mt-1 size-4 shrink-0 text-brand-600" strokeWidth={2.5} />{f}</li>
                      ))}
                    </ul>
                    <div className="mt-8 flex flex-wrap items-center gap-x-6 gap-y-3">
                      <EnrolButton planKey={p.key} contact={p.contact_only} contactEmail={p.contact_email || content?.contact_email} label={p.cta_label || content?.cta}
                        className={p.highlight || plans.length === 1 ? bigBtn : cx(btnSecondary, "h-12! px-7! text-[15px]! active:scale-[0.98]")} />
                      {PLAN_PAGES.includes(p.key) && (
                        <Link href={`/${p.key}`} aria-label={`${p.name || content?.title} plan details`} className="py-1 text-sm font-semibold text-ink underline decoration-brand-300 decoration-2 underline-offset-4 hover:decoration-brand-600">Plan details</Link>
                      )}
                    </div>
                  </StaggerItem>
                );
              })}
            </Stagger>
          </div>
        </section>
      )}

      {reviews?.length ? (
        <section className={section}>
          <div className={wideContainer}>
            <Reveal><h2 className={h2}>What students say</h2></Reveal>
            <Reveal className="mt-10" delay={0.1}><Reviews reviews={reviews} /></Reveal>
          </div>
        </section>
      ) : null}

      {faq?.length ? (
        <section id="faq" className={section}>
          <div className="mx-auto max-w-3xl">
            <h2 className={cx(h2, "sm:text-center")}>Frequently asked questions</h2>
            <div className="mt-10 divide-y divide-slate-200">
              {faq.map((f) => (
                <details key={f.q} className="group">
                  <summary className="flex cursor-pointer list-none items-center justify-between gap-6 py-5 text-lg font-semibold text-ink transition-colors marker:hidden hover:text-brand-700 [&::-webkit-details-marker]:hidden">
                    {f.q}
                    <ChevronDown aria-hidden className="size-5 shrink-0 text-brand-600 transition-transform group-open:rotate-180" />
                  </summary>
                  <p className="max-w-[65ch] pb-6 leading-relaxed text-slate-600">{f.a}</p>
                </details>
              ))}
            </div>
          </div>
        </section>
      ) : null}

      <section className="bg-brand-50 px-4 py-16 sm:px-6 sm:py-20">
        <div className={cx(wideContainer, "flex flex-col items-start justify-between gap-8 md:flex-row md:items-center")}>
          <div>
            <h2 className={h2}>Try a free practice dialogue today</h2>
            <p className={cx(lead, "mt-3")}>No payment needed to start.</p>
          </div>
          <Link href="/signup" className={cx(bigBtn, "shrink-0")}>{cta} <ArrowRight className="size-4" /></Link>
        </div>
      </section>
    </PublicPage>
    </MotionRoot>
  );
}
