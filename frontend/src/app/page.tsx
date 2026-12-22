import { ArrowRight, Check, ClipboardCheck, GraduationCap, Headphones, Timer } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import type { CSSProperties } from "react";

import { cx } from "@/components/cx";
import { FeedbackPreview } from "@/components/landing/FeedbackPreview";
import { MotionRoot, Reveal, Stagger, StaggerItem } from "@/components/landing/motion";
import { Banner, btnPrimary, container, FaqList, PlanCard, PublicPage, Reviews } from "@/components/public";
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

// Outlined course tiles; the three colours echo the OET / PTE / IELTS tiles on the main site.
const TILE = { red: "border-brand-600 text-brand-600", teal: "border-[#1f6778] text-[#1f6778]", green: "border-[#0b6b4f] text-[#0b6b4f]" };
const WHY_ICONS = [Headphones, ClipboardCheck, Timer, GraduationCap];

export default async function HomePage() {
  const [home, faq, reviews, plans, selfStudy, coaching, languages, theme] = await Promise.all([
    getContent<HomeContent>("home"), getContent<Faq>("faq"), getContent<Review[]>("reviews"), getPlans(),
    getContent<PlanContent>("self-study"), getContent<PlanContent>("coaching"), getLanguages(), getTheme(),
  ]);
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
      {/* Hero: the admin's photo (Settings > Theme) behind quick-link buttons; a brand gradient until one is uploaded. */}
      <section className="relative isolate overflow-hidden bg-[#1f2a36] px-4 py-20 sm:px-6 sm:py-28">
        {theme?.hero_url ? (
          <>
            {/* eslint-disable-next-line @next/next/no-img-element -- admin-uploaded photo served by the API */}
            <img src={theme.hero_url} alt="" className="absolute inset-0 -z-20 size-full object-cover" />
            <div className="absolute inset-0 -z-10 bg-gradient-to-b from-black/30 via-black/20 to-black/40" />
          </>
        ) : (
          <div className="absolute inset-0 -z-10 bg-gradient-to-br from-[#2c3e50] via-[#1f2a36] to-[#141c24]" />
        )}
        <div className={cx(container, "rise text-center")}>
          <p className="text-sm font-bold uppercase tracking-wider text-white/85">NAATI CCL practice &amp; mock tests</p>
          <h1 className="mx-auto mt-3 max-w-[22ch] text-balance text-3xl font-bold leading-tight text-white [text-shadow:0_2px_8px_rgb(0_0_0/0.35)] sm:text-5xl">
            {home?.hero_title || "Prepare for the NAATI CCL test"}
          </h1>
          {home?.hero_subtitle && <p className="mx-auto mt-4 max-w-[52ch] text-lg text-white/90 [text-shadow:0_1px_4px_rgb(0_0_0/0.3)]">{home.hero_subtitle}</p>}
          <div className="mx-auto mt-10 grid max-w-3xl gap-3 text-left sm:grid-cols-2">
            {[
              { label: "Free practice dialogue", href: "/signup" },
              { label: "Self-Study course", href: "/self-study" },
              { label: "Coaching with a teacher", href: "/coaching" },
              { label: "Plans & pricing", href: "/pricing" },
            ].map((q) => (
              <Link key={q.href} href={q.href}
                className="group flex items-center justify-between gap-3 rounded bg-black/45 py-2 pl-4 pr-2 ring-1 ring-white/15 backdrop-blur-sm transition-colors hover:bg-black/60">
                <span className="text-[15px] font-bold uppercase tracking-wide text-white">{q.label}</span>
                <span className="shrink-0 rounded-full bg-brand-600 px-3 py-1.5 text-xs font-bold text-white transition-colors group-hover:bg-brand-700">Click Here</span>
              </Link>
            ))}
          </div>
        </div>
      </section>

      <Banner>NAATI CCL Practice, Mock Tests &amp; Coaching</Banner>

      {/* Course tiles, like the OET / PTE / IELTS tiles on the main site. */}
      <section className="px-4 py-12 sm:px-6">
        <Stagger className={cx(container, "grid gap-6 sm:grid-cols-3")} gap={0.08}>
          {[
            { word: "Self-Study", tone: TILE.red, text: selfStudy?.tagline || "Practise at your own pace with every dialogue and mock test.", href: "/self-study", cta: "Self-Study" },
            { word: "Mock Tests", tone: TILE.teal, text: "Two dialogues and 90 marks, scored like the real test, with feedback on every deduction.", href: "/signup", cta: "Try free" },
            { word: "Coaching", tone: TILE.green, text: coaching?.tagline || "Everything in Self-Study, plus guidance from our teachers.", href: "/coaching", cta: "Coaching" },
          ].map((c) => (
            <StaggerItem key={c.word} className="flex flex-col items-center bg-[#f7f7f7] p-4 text-center">
              <div className={cx("flex h-20 w-full items-center justify-center border-[3px] bg-white text-2xl font-bold uppercase sm:text-[26px]", c.tone)}>{c.word}</div>
              <p className="mt-3 flex-1 text-sm leading-relaxed text-slate-700">{c.text}</p>
              <Link href={c.href} className="mt-4 inline-flex h-9 items-center bg-ink px-4 text-[13px] font-bold text-white transition-colors hover:bg-black">{c.cta}</Link>
            </StaggerItem>
          ))}
        </Stagger>
      </section>

      {/* Pill links on the left, "Why choose us?" on the right, as on the main site. */}
      <section className="px-4 pb-16 sm:px-6">
        <div className={cx(container, "grid gap-10 md:grid-cols-2")}>
          <Reveal className="space-y-8">
            {langs.length > 0 && (
              <div>
                <h2 className="text-xl font-semibold text-ink">Languages (with English)</h2>
                <ul className="mt-3 flex flex-wrap gap-1.5">
                  {langs.map((l) => (
                    <li key={l.code}><Link href="/signup" className="inline-block rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-semibold uppercase text-ink hover:border-brand-600 hover:text-brand-600">{l.name}</Link></li>
                  ))}
                </ul>
              </div>
            )}
            <div>
              <h2 className="text-xl font-semibold text-ink">CCL Practice Links</h2>
              <ul className="mt-3 flex flex-wrap gap-1.5">
                {[["Free practice dialogue", "/signup"], ["Mock tests", "/signup"], ["Self-Study", "/self-study"], ["Coaching", "/coaching"],
                  ["Pricing", "/pricing"], ["How it works", "#how"], ["FAQ", "#faq"], ["Login", "/login"]].map(([label, href]) => (
                  <li key={label}><Link href={href} className="inline-block rounded bg-[#1f6778] px-2.5 py-1.5 text-xs font-semibold uppercase text-white hover:bg-[#174f5c]">{label}</Link></li>
                ))}
              </ul>
            </div>
            <div className="grid grid-cols-2 gap-3">
              {stats.map((s) => (
                <div key={s.label} className="border border-slate-200 border-t-[3px] border-t-brand-600 bg-white px-3 py-4 text-center">
                  <div className="text-2xl font-bold text-ink">{s.value}</div>
                  <div className="mt-1 text-xs text-slate-600">{s.label}</div>
                </div>
              ))}
            </div>
          </Reveal>
          {home?.features?.length ? (
            <Reveal delay={0.1}>
              <h2 className="text-center text-xl font-bold text-[#2c3e50]">Why Choose Us?</h2>
              <div className="mt-4">
                {home.features.map((f, i) => {
                  const Icon = WHY_ICONS[i % WHY_ICONS.length];
                  return (
                    <div key={f.title} className={cx("p-4", ["bg-[#f5f5f5]", "bg-[#ebebeb]", "bg-[#e0e0e0]", "bg-[#d6d6d6]"][i % 4])}>
                      <h3 className="flex items-center gap-2 border-b border-slate-300/70 pb-1.5 text-lg text-ink"><Icon className="size-5 text-brand-600" />{f.title}</h3>
                      <p className="mt-2 text-[13px] leading-relaxed text-slate-800">{f.body}</p>
                    </div>
                  );
                })}
              </div>
            </Reveal>
          ) : null}
        </div>
      </section>

      <Banner>See exactly where you lost marks</Banner>
      <section className="bg-[#f7f9fc] px-4 py-14 sm:px-6">
        <div className={cx(container, "grid items-center gap-10 md:grid-cols-2")}>
          <Reveal>
            <p className={lead}>Every Meaning Unit is checked for omissions, insertions and distortions, and your timing is measured from the recording.</p>
            <ul className="mt-5 space-y-2 text-slate-700">
              {["Record after the chime, like the real test", "Deductions explained segment by segment", "Start delay and long pauses measured from your audio"].map((t) => (
                <li key={t} className="flex gap-2"><Check className="mt-1 size-4 shrink-0 text-brand-600" />{t}</li>
              ))}
            </ul>
            <Link href="/signup" className={cx(btnPrimary, "mt-7 h-11 px-6")}>{cta} <ArrowRight className="size-4" /></Link>
          </Reveal>
          <div className="rise" style={{ "--d": "150ms" } as CSSProperties}><FeedbackPreview /></div>
        </div>
      </section>

      {home?.how_it_works?.length ? (
        <>
          <Banner>How it works</Banner>
          <section id="how" className="scroll-mt-20 px-4 py-16 sm:px-6">
            <Stagger className={cx(container, "grid gap-10 md:grid-cols-3")} gap={0.12}>
              {home.how_it_works.map((s, i) => (
                <StaggerItem key={s.title}>
                  <div className="flex size-12 items-center justify-center rounded bg-[#2c3e50] text-xl font-bold text-white">{i + 1}</div>
                  <h3 className="mt-5 text-xl font-bold text-ink">{s.title}</h3>
                  <p className="mt-2 max-w-[34ch] leading-relaxed text-slate-600">{s.body}</p>
                </StaggerItem>
              ))}
            </Stagger>
          </section>
        </>
      ) : null}

      <section id="plans" className="scroll-mt-20 bg-[#f7f9fc] px-4 py-16 sm:px-6 sm:py-20">
        <div className={container}>
          <Reveal className="mx-auto max-w-2xl text-center">
            <h2 className={h2}>Plans</h2>
            <p className={cx(lead, "mt-3")}>Start free, then choose the plan that suits how you like to prepare.</p>
          </Reveal>
          <Stagger className={cx("mt-12 grid gap-6", plans.length >= 3 ? "md:grid-cols-2 lg:grid-cols-3" : "md:grid-cols-2")} gap={0.1}>
            {plans.map((p) => (
              <StaggerItem key={p.key} className="flex [&>div]:flex-1">
                <PlanCard plan={p} content={p.key === "self-study" ? selfStudy : p.key === "coaching" ? coaching : null} />
              </StaggerItem>
            ))}
          </Stagger>
        </div>
      </section>

      {reviews?.length ? (
        <section className="px-4 py-16 sm:px-6 sm:py-20">
          <div className={container}>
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

      <section className="bg-[#1f2a36] px-4 py-16 text-center sm:px-6 sm:py-20">
        <h2 className="mx-auto max-w-[24ch] text-balance text-3xl font-bold text-white sm:text-4xl">Try a free practice dialogue today</h2>
        <p className="mt-3 text-lg text-white/90">No payment needed to start.</p>
        <div className="mt-8 flex justify-center">
          <Link href="/signup" className="inline-flex h-12 items-center gap-2 rounded-full bg-brand-600 px-8 text-[15px] font-bold text-white transition-colors hover:bg-brand-700">
            {cta} <ArrowRight className="size-4" />
          </Link>
        </div>
      </section>
    </PublicPage>
    </MotionRoot>
  );
}
