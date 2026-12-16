import type { Metadata } from "next";
import Link from "next/link";

import { cx } from "@/components/cx";
import {
  AskUs, btnSignup, courseColumn, CourseCta, CourseHeading, CourseTitleBar, FaqList, PlanCard, PlanNotes, PublicPage, ReadyBox,
} from "@/components/public";
import { type Faq, getContent, getPlans, type HomeContent, PLAN_PAGES, planGrid, type PlanContent } from "@/lib/content";

export const metadata: Metadata = {
  title: "Pricing",
  description: "Compare the Self-Study and Coaching plans for NAATI CCL preparation.",
};

export default async function PricingPage({ searchParams }: PageProps<"/pricing">) {
  const [plans, faq, home, params, ...pageContent] = await Promise.all([
    getPlans(), getContent<Faq>("faq"), getContent<HomeContent>("home"), searchParams,
    ...PLAN_PAGES.map((k) => getContent<PlanContent>(k)),
  ]);
  const contentFor = (key: string) => pageContent[PLAN_PAGES.indexOf(key)] ?? null;
  const startFree = <Link href="/signup" className={cx(btnSignup, "h-auto py-2 text-sm")}>Start free</Link>;
  return (
    <PublicPage disclaimer={home?.disclaimer}>
      <CourseTitleBar title="NAATI CCL Courses & Pricing" links={[
        { label: "Plans", href: "#plans" }, ...(faq?.length ? [{ label: "FAQ", href: "#faq" }] : []),
      ]} />

      <div className={cx(courseColumn, "px-4 pt-2 sm:px-0")}>
        {params.cancelled && (
          <div className="mb-3 rounded bg-amber-50 px-4 py-3 text-sm text-amber-800 ring-1 ring-amber-200">Checkout was cancelled. You have not been charged.</div>
        )}
        <CourseCta
          heading={plans.length ? plans.map((p) => p.name).join(" or ") : "Plans"}
          text="Start with a free account and a free practice dialogue, then upgrade when you're ready."
          note="Scored like the real test: two dialogues, 90 marks"
          cta={<Link href="/signup" className={cx(btnSignup, "h-auto py-2 text-sm")}>Try a free practice dialogue</Link>}
        />
      </div>

      <section id="plans" className="scroll-mt-32 px-4 pt-12 sm:px-6">
        <div className={cx("mx-auto grid gap-6 pt-3", plans.length >= 3 ? "max-w-5xl" : "max-w-3xl", planGrid(plans.length))}>
          {plans.map((p) => <PlanCard key={p.key} plan={p} content={contentFor(p.key)} />)}
        </div>
        <PlanNotes />
      </section>

      {faq?.length ? (
        <section id="faq" className={cx(courseColumn, "scroll-mt-32 px-4 pt-16 sm:px-0")}>
          <CourseHeading>Frequently Asked Questions (FAQ)</CourseHeading>
          <div className="mt-5"><FaqList faq={faq} /></div>
          <div className="mt-10"><AskUs /></div>
        </section>
      ) : null}

      <div className="px-4 py-14"><ReadyBox cta={startFree} /></div>
    </PublicPage>
  );
}
