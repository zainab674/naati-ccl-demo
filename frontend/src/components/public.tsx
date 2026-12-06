import { Check, ChevronDown, MessageSquare, Star } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

import type { Faq, PlanContent, PublicPlan, Review } from "@/lib/content";
import { cx } from "./cx";
import { Logo } from "./Logo";
import { BrandName } from "./Theme";

const btn = "inline-flex h-11 items-center justify-center gap-2 rounded px-5 text-sm font-semibold transition-colors";
export const btnPrimary = cx(btn, "bg-brand-600 text-white hover:bg-brand-700");
export const btnSecondary = cx(btn, "bg-white text-ink ring-1 ring-slate-300 hover:bg-slate-50");

const navLink = "text-[13px] font-semibold uppercase tracking-wide text-ink transition-colors hover:text-brand-600";

/** Content width of the public pages: a narrow centred column, like the main site's. */
export const container = "mx-auto max-w-4xl";

/** Benchmark Education's contact page on the main site (NEXT_PUBLIC_CONTACT_URL overrides it). */
export const CONTACT_URL = process.env.NEXT_PUBLIC_CONTACT_URL || "https://edubenchmark.com/contact-us";

/** White bar with uppercase links, dropdown menus and a red sign-in, like the header on edubenchmark.com. */
export function PublicHeader() {
  return (
    <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur">
      <div className={cx(container, "flex h-16 items-center justify-between gap-4 px-4 sm:px-6")}>
        <Link href="/" aria-label="Home"><Logo compact /></Link>
        <nav className="hidden items-center gap-6 md:flex">
          <div className="group relative">
            <button type="button" className={cx(navLink, "flex items-center gap-0.5 py-5")} aria-haspopup="true">
              Courses <ChevronDown className="size-3.5" />
            </button>
            <div className="invisible absolute left-0 top-full min-w-44 border-t-2 border-brand-600 bg-white py-1 opacity-0 shadow-lg ring-1 ring-slate-200 transition group-focus-within:visible group-focus-within:opacity-100 group-hover:visible group-hover:opacity-100">
              <Link href="/self-study" className="block px-4 py-2 text-sm text-ink hover:bg-slate-50 hover:text-brand-600">Self-Study</Link>
              <Link href="/coaching" className="block px-4 py-2 text-sm text-ink hover:bg-slate-50 hover:text-brand-600">Coaching</Link>
            </div>
          </div>
          <Link href="/pricing" className={navLink}>Pricing</Link>
          <Link href="/#faq" className={navLink}>FAQ</Link>
          <a href={CONTACT_URL} className={navLink}>Contact</a>
        </nav>
        <div className="flex items-center gap-3">
          <Link href="/login" className="whitespace-nowrap px-2 py-2 text-[13px] font-semibold uppercase tracking-wide text-brand-600 hover:text-brand-700">Login</Link>
          <Link href="/signup" className={cx(btnPrimary, "h-9 whitespace-nowrap px-4")}>Start free</Link>
        </div>
      </div>
    </header>
  );
}

/** Floating "Contact us" button in the bottom-right corner, as on the main site. */
export function ContactButton() {
  return (
    <a href={CONTACT_URL} className="group fixed bottom-5 right-5 z-40 flex items-center gap-2" aria-label="Contact us">
      <span className="hidden rounded bg-white px-3 py-1.5 text-xs font-medium text-ink shadow-md ring-1 ring-slate-200 sm:block">Contact us</span>
      <span className="flex size-10 items-center justify-center rounded bg-brand-600 text-white shadow-md transition-colors group-hover:bg-brand-700">
        <MessageSquare className="size-5" />
      </span>
    </a>
  );
}

export function PublicFooter({ disclaimer }: { disclaimer?: string }) {
  return (
    <footer className="bg-[#212121] text-slate-300">
      <div className={cx(container, "flex flex-col gap-6 px-4 py-10 sm:flex-row sm:items-start sm:justify-between sm:px-6")}>
        <div className="max-w-sm">
          <Logo light />
          {disclaimer && <p className="mt-4 text-xs leading-relaxed text-slate-400">{disclaimer}</p>}
        </div>
        <nav className="flex flex-wrap gap-x-6 gap-y-2 text-sm">
          <Link href="/self-study" className="hover:text-white">Self-Study</Link>
          <Link href="/coaching" className="hover:text-white">Coaching</Link>
          <Link href="/pricing" className="hover:text-white">Pricing</Link>
          <Link href="/terms" className="hover:text-white">Terms</Link>
          <Link href="/privacy" className="hover:text-white">Privacy</Link>
          <a href={CONTACT_URL} className="hover:text-white">Contact</a>
        </nav>
      </div>
      <div className="border-t border-white/10 py-4 text-center text-xs text-slate-400">
        © {new Date().getFullYear()} <BrandName />
      </div>
    </footer>
  );
}

export function PublicPage({ children, disclaimer }: { children: ReactNode; disclaimer?: string }) {
  return (
    <div className="flex min-h-screen flex-col bg-white">
      <PublicHeader />
      <main className="flex-1">{children}</main>
      <PublicFooter disclaimer={disclaimer} />
      <ContactButton />
    </div>
  );
}

/** Full-width red strip with a white heading, the section divider used on edubenchmark.com. */
export function Banner({ children, as: Tag = "h2" }: { children: ReactNode; as?: "h1" | "h2" }) {
  return (
    <div className="border-b-[3px] border-brand-600 bg-[#1f2a36] px-4 py-3 text-center sm:px-6">
      <Tag className="text-lg font-bold text-white sm:text-xl">{children}</Tag>
    </div>
  );
}

export function Section({ id, title, subtitle, children, muted }: { id?: string; title?: string; subtitle?: string; children: ReactNode; muted?: boolean }) {
  return (
    <section id={id} className={cx("px-4 py-16 sm:px-6 sm:py-20", muted && "bg-[#f7f9fc]")}>
      <div className={container}>
        {title && <h2 className="text-2xl font-bold tracking-tight sm:text-3xl">{title}</h2>}
        {subtitle && <p className="mt-2 max-w-2xl text-slate-600">{subtitle}</p>}
        <div className={title ? "mt-10" : ""}>{children}</div>
      </div>
    </section>
  );
}

/** `highlight` marks the recommended plan with a red outline and header strip. */
export function PlanCard({ plan, content, highlight }: { plan?: PublicPlan; content: PlanContent | null; highlight?: boolean }) {
  const key = plan?.key ?? "";
  const name = content?.title ?? plan?.name ?? "";
  const contact = !plan || plan.contact_only;
  return (
    <div className={cx("flex flex-col overflow-hidden rounded bg-white text-ink", highlight ? "ring-2 ring-brand-600" : "ring-1 ring-slate-200")}>
      {highlight && <div className="bg-brand-600 px-7 py-1.5 text-xs font-bold uppercase tracking-wide text-white">Most popular</div>}
      <div className="flex flex-1 flex-col p-7">
        <h3 className="text-lg font-bold">{name}</h3>
        {content?.tagline && <p className="mt-1 text-sm text-slate-500">{content.tagline}</p>}
        <div className="mt-5 text-2xl font-bold text-brand-600">
          {plan?.price_display || <span className="text-base font-medium text-slate-500">{contact ? "Contact us for pricing" : "See price at checkout"}</span>}
        </div>
        <ul className="mt-6 flex-1 space-y-3 text-sm">
          {(content?.included ?? plan?.features ?? []).map((f) => (
            <li key={f} className="flex gap-2"><Check className="mt-0.5 size-4 shrink-0 text-brand-600" />{f}</li>
          ))}
        </ul>
        <div className="mt-8 flex flex-wrap gap-3">
          <EnrolButton planKey={key} contact={contact} contactEmail={content?.contact_email} label={content?.cta} />
          <Link href={`/${key}`} className="inline-flex h-11 items-center text-sm font-semibold text-brand-700 hover:underline">Details</Link>
        </div>
      </div>
    </div>
  );
}

export function EnrolButton({ planKey, contact, contactEmail, label, light }: { planKey: string; contact: boolean; contactEmail?: string; label?: string; light?: boolean }) {
  const cls = light ? cx(btn, "bg-white text-brand-700 hover:bg-brand-50") : btnPrimary;
  if (contact) {
    return contactEmail
      ? <a href={`mailto:${contactEmail}`} className={cls}>{label || "Contact us"}</a>
      : <span className={cx("inline-flex h-11 items-center text-sm", light ? "text-brand-100" : "text-slate-600")}>Contact <BrandName /> to enrol</span>;
  }
  return <Link href={`/enrol/${planKey}`} className={cls}>{label || "Enrol now"}</Link>;
}

export function Reviews({ reviews }: { reviews: Review[] }) {
  if (!reviews.length) return null;
  return (
    <div className="grid gap-5 md:grid-cols-2 lg:grid-cols-3">
      {reviews.map((r, i) => (
        <figure key={i} className="rounded border-t-4 border-brand-600 bg-white p-6 text-ink shadow-sm ring-1 ring-slate-200">
          {r.placeholder && <div className="mb-3 inline-block rounded bg-amber-100 px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide text-amber-800">Placeholder</div>}
          {r.rating ? <div className="flex gap-0.5 text-amber-500">{Array.from({ length: r.rating }).map((_, j) => <Star key={j} className="size-4 fill-current" />)}</div> : null}
          <blockquote className="mt-3 text-sm text-slate-700">&ldquo;{r.text}&rdquo;</blockquote>
          <figcaption className="mt-4 text-sm font-medium">{r.name}</figcaption>
        </figure>
      ))}
    </div>
  );
}

export function FaqList({ faq }: { faq: Faq }) {
  return (
    <div className="divide-y divide-slate-200 rounded bg-white ring-1 ring-slate-200">
      {faq.map((f) => (
        <details key={f.q} className="group px-6 py-4">
          <summary className="cursor-pointer list-none font-medium marker:hidden">
            <span className="flex items-center justify-between gap-4">{f.q}<span className="text-xl leading-none text-brand-600 transition-transform group-open:rotate-45">+</span></span>
          </summary>
          <p className="mt-3 text-sm text-slate-600">{f.a}</p>
        </details>
      ))}
    </div>
  );
}
