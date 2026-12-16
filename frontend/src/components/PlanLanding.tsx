import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { cx } from "@/components/cx";
import {
  AskUs, btnSignup, courseColumn, CourseCta, CourseHeading, CourseTitleBar, EnrolButton, FaqList, FeatureAccordion,
  PlanCard, PlanNotes, PublicPage, ReadyBox, Reviews,
} from "@/components/public";
import { type Faq, getContent, getPlans, type HomeContent, PLAN_PAGES, planGrid, type PlanContent, type Review } from "@/lib/content";

export async function planMetadata(key: string): Promise<Metadata> {
  const c = await getContent<PlanContent>(key);
  return { title: c?.seo_title ?? c?.title, description: c?.seo_description,
    openGraph: { title: c?.seo_title, description: c?.seo_description } };
}

/**
 * Product sales page laid out like the course pages on edubenchmark.com (e.g. /course/oet): navy title bar, green
 * jump links, a call-to-action panel, the feature list, the plan columns, testimonials, FAQ and a last call to action.
 */
export default async function PlanLanding({ planKey }: { planKey: string }) {
  const [c, plans, reviews, faq, home, ...others] = await Promise.all([
    getContent<PlanContent>(planKey), getPlans(), getContent<Review[]>("reviews"), getContent<Faq>("faq"),
    getContent<HomeContent>("home"), ...PLAN_PAGES.map((k) => getContent<PlanContent>(k)),
  ]);
  const plan = plans.find((p) => p.key === planKey);
  // A plan the admin hid (Admin > Plans and pricing) has no sales page.
  if (!c || !plan) notFound();
  const enrol = <EnrolButton planKey={planKey} contact={plan.contact_only} contactEmail={plan.contact_email || c.contact_email}
    label={plan.cta_label || c.cta} />;

  const links = [
    { label: "Plans", href: "#plans" },
    ...(home?.features?.length ? [{ label: "Features", href: "#features" }] : []),
    ...(reviews?.length ? [{ label: "Reviews", href: "#reviews" }] : []),
    ...(faq?.length ? [{ label: "FAQ", href: "#faq" }] : []),
  ];

  return (
    <PublicPage disclaimer={home?.disclaimer}>
      <CourseTitleBar title={`NAATI CCL ${c.title}`} links={links} />

      <div className={cx(courseColumn, "px-4 pt-2 sm:px-0")}>
        <CourseCta
          heading={c.tagline || `${c.title} with Benchmark`}
          text="Dialogues and mock tests scored like the real NAATI CCL test: two dialogues, 90 marks, feedback on every deduction."
          note="English and your community language"
          cta={<Link href="/signup" className={cx(btnSignup, "h-auto py-2 text-sm")}>Try a free practice dialogue</Link>}
        />
        {c.description && <p className="mt-4 px-1 text-sm leading-relaxed text-navy-ink sm:text-[15px]">{c.description}</p>}

        {home?.features?.length ? (
          <section id="features" className="mt-10 scroll-mt-32"><FeatureAccordion items={home.features} /></section>
        ) : null}
      </div>

      <section id="plans" className="scroll-mt-32 px-4 pt-14 sm:px-6">
        <div className={cx("mx-auto grid gap-6 pt-3", plans.length >= 3 ? "max-w-5xl" : "max-w-3xl", planGrid(plans.length))}>
          {plans.map((p) => (
            <PlanCard key={p.key} plan={p} content={others[PLAN_PAGES.indexOf(p.key)] ?? null} />
          ))}
        </div>
        <PlanNotes />
      </section>

      {reviews?.length ? (
        <section id="reviews" className={cx(courseColumn, "scroll-mt-32 px-4 pt-16 sm:px-0")}>
          <CourseHeading>Testimonials</CourseHeading>
          <Reviews reviews={reviews} />
        </section>
      ) : null}

      {faq?.length ? (
        <section id="faq" className={cx(courseColumn, "scroll-mt-32 px-4 pt-16 sm:px-0")}>
          <CourseHeading>Frequently Asked Questions (FAQ)</CourseHeading>
          <div className="mt-5"><FaqList faq={faq} /></div>
          <div className="mt-10"><AskUs email={c.contact_email} /></div>
        </section>
      ) : null}

      <div className="px-4 py-14"><ReadyBox cta={enrol} /></div>
    </PublicPage>
  );
}
