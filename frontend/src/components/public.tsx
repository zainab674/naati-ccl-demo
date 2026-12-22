import { AudioLines, ChevronDown, ClipboardCheck, GraduationCap, MessageSquare, Star, Timer } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

import { type Faq, type Feature, PLAN_PAGES, type PlanContent, type PublicPlan, type Review } from "@/lib/content";
import { cx } from "./cx";
import { HeaderAuthLinks } from "./HeaderAuthLinks";
import { Logo } from "./Logo";
import { BrandName } from "./Theme";

const btn = "inline-flex h-11 items-center justify-center gap-2 rounded-full px-5 text-sm font-semibold transition-colors";
export const btnPrimary = cx(btn, "bg-brand-600 text-white hover:bg-brand-700");
export const btnSecondary = cx(btn, "bg-white text-ink ring-1 ring-slate-300 hover:bg-slate-50");
/** Green sign-up button of the course pages on edubenchmark.com. */
export const btnSignup = cx(btn, "bg-signup text-[15px] text-white shadow-[0_2px_3px_rgb(0_0_0/0.2)] hover:bg-signup-dark");

const navLink = "text-[13px] font-semibold uppercase tracking-wide text-ink transition-colors hover:text-brand-600";

/** Content width of the public pages: a narrow centred column, like the main site's. */
export const container = "mx-auto max-w-4xl";
/** Wider column of the home page (PublicPage wide). */
export const wideContainer = "mx-auto max-w-6xl";
/** Header and footer over wideContainer: they carry their own side padding, so their edges line up with the content. */
const wideBar = "mx-auto max-w-[75rem]";
/** Narrower column of the course sales pages (the OET course page is about 640px wide). */
export const courseColumn = "mx-auto max-w-3xl";

/** Benchmark Education's contact page on the main site (NEXT_PUBLIC_CONTACT_URL overrides it). */
export const CONTACT_URL = process.env.NEXT_PUBLIC_CONTACT_URL || "https://edubenchmark.com/contact-us";

/** White bar with uppercase links, dropdown menus and a red sign-in, like the header on edubenchmark.com. */
export function PublicHeader({ wide }: { wide?: boolean }) {
  return (
    <header className="sticky top-0 z-30 h-16 border-b border-slate-200 bg-white">
      <div className={cx(wide ? wideBar : container, "flex h-full items-center justify-between gap-4 px-4 sm:px-6")}>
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
        <HeaderAuthLinks />
      </div>
    </header>
  );
}

/** Floating buttons: "Pricing" bottom-left and "Contact us" bottom-right, as on the main site. */
function FloatingButtons() {
  return (
    <>
      <Link href="/pricing" className="fixed bottom-5 left-4 z-40 rounded-md bg-[#1c5aa6] px-3 py-1.5 text-xs font-bold uppercase text-white shadow-md ring-1 ring-white/60 transition-colors hover:bg-navy">
        Pricing
      </Link>
      <a href={CONTACT_URL} className="group fixed bottom-5 right-5 z-40 flex items-center gap-2" aria-label="Contact us">
        <span className="hidden rounded bg-white px-3 py-1.5 text-xs font-medium text-ink shadow-md ring-1 ring-slate-200 sm:block">Contact us</span>
        <span className="flex size-10 items-center justify-center rounded bg-[#1c5aa6] text-white shadow-md transition-colors group-hover:bg-navy">
          <MessageSquare className="size-5" />
        </span>
      </a>
    </>
  );
}

const footHead = "text-[15px] font-bold text-white";
const footLink = "block py-1 text-[13px] text-white/85 hover:text-white";

/** Navy footer with link columns, like the main site's. */
export function PublicFooter({ disclaimer, wide }: { disclaimer?: string; wide?: boolean }) {
  return (
    <footer className="bg-navy-deep text-white">
      <div className={cx(wide ? wideBar : container, "grid gap-8 px-4 py-12 sm:grid-cols-3 sm:px-6")}>
        <div>
          <h2 className={footHead}>NAATI CCL Courses</h2>
          <nav className="mt-3">
            <Link href="/self-study" className={footLink}>Self-Study</Link>
            <Link href="/coaching" className={footLink}>Coaching</Link>
            <Link href="/pricing" className={footLink}>Pricing</Link>
            <Link href="/signup" className={footLink}>Free practice dialogue</Link>
          </nav>
        </div>
        <div>
          <h2 className={footHead}>Quick Links</h2>
          <nav className="mt-3">
            <Link href="/#faq" className={footLink}>FAQ</Link>
            <Link href="/privacy" className={footLink}>Privacy Policy</Link>
            <Link href="/terms" className={footLink}>Terms and Conditions</Link>
            <Link href="/login" className={footLink}>Login</Link>
          </nav>
        </div>
        <div>
          <h2 className={footHead}>Contact Us</h2>
          <div className="mt-3"><Logo light /></div>
          <a href={CONTACT_URL} className={cx(footLink, "mt-2")}>Get in touch</a>
        </div>
      </div>
      {disclaimer && <p className={cx(wide ? wideBar : container, "px-4 pb-6 text-xs italic leading-relaxed text-white/60 sm:px-6")}>{disclaimer}</p>}
      <div className="border-t border-white/10 py-4 text-center text-xs text-white/60">
        © {new Date().getFullYear()} <BrandName />
      </div>
    </footer>
  );
}

export function PublicPage({ children, disclaimer, wide }: { children: ReactNode; disclaimer?: string; wide?: boolean }) {
  return (
    <div className="flex min-h-screen flex-col bg-white">
      <PublicHeader wide={wide} />
      <main className="flex-1">{children}</main>
      <PublicFooter disclaimer={disclaimer} wide={wide} />
      <FloatingButtons />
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
    <section id={id} className={cx("scroll-mt-32 px-4 py-16 sm:px-6 sm:py-20", muted && "bg-[#f7f9fc]")}>
      <div className={container}>
        {title && <h2 className="text-2xl font-bold tracking-tight sm:text-3xl">{title}</h2>}
        {subtitle && <p className="mt-2 max-w-2xl text-slate-600">{subtitle}</p>}
        <div className={title ? "mt-10" : ""}>{children}</div>
      </div>
    </section>
  );
}

/* ---------- Course sales pages (after edubenchmark.com/course/oet) ---------- */

/** Navy title bar, then a green sub-nav of white jump buttons that stays under the header while scrolling. */
export function CourseTitleBar({ title, links }: { title: string; links: { label: string; href: string }[] }) {
  return (
    <>
      <div className="bg-navy px-4 py-3 text-center sm:px-6">
        <h1 className="text-xl font-bold uppercase tracking-wide text-white sm:text-2xl">{title}</h1>
      </div>
      <nav aria-label="On this page" className="sticky top-16 z-20 bg-forest px-4 py-2.5">
        <ul className="flex flex-wrap justify-center gap-2.5">
          {links.map((l) => (
            <li key={l.href}>
              <a href={l.href} className="inline-block rounded bg-white px-3.5 py-1 text-sm font-bold text-navy-ink shadow-sm transition-colors hover:bg-sky">{l.label}</a>
            </li>
          ))}
        </ul>
      </nav>
    </>
  );
}

/** Grey call-to-action panel under the title bar: a mark on the left, the pitch, a green button on the right. */
export function CourseCta({ heading, text, note, cta }: { heading: string; text?: string; note?: string; cta: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-4 border border-[#e6e6e6] bg-[#fafafa] px-4 py-5 text-center sm:flex-row sm:px-5 sm:text-left">
      <AudioLines aria-hidden className="hidden size-14 shrink-0 text-signup sm:block" strokeWidth={1.5} />
      <div className="flex-1 sm:text-center">
        <h2 className="text-lg font-bold text-navy-ink sm:text-xl">{heading}</h2>
        {text && <p className="mt-1 text-[13px] font-semibold leading-snug text-navy-ink">{text}</p>}
        {note && <p className="mt-1.5 text-xs font-semibold text-forest">{note}</p>}
      </div>
      <div className="shrink-0">{cta}</div>
    </div>
  );
}

const FEATURE_ICONS = [AudioLines, ClipboardCheck, Timer, GraduationCap];

/** The feature list that opens item by item: green icon, uppercase title, a green rule under each row. */
export function FeatureAccordion({ items }: { items: Feature[] }) {
  return (
    <div>
      {items.map((f, i) => {
        const Icon = FEATURE_ICONS[i % FEATURE_ICONS.length];
        return (
          <details key={f.title} className="group border-b border-forest/70">
            <summary className="flex cursor-pointer list-none items-center gap-3 px-2 py-3.5 marker:hidden [&::-webkit-details-marker]:hidden">
              <Icon aria-hidden className="size-6 shrink-0 text-signup" />
              <span className="flex-1 text-[15px] uppercase text-ink sm:text-base">{f.title}</span>
              <ChevronDown aria-hidden className="size-4 shrink-0 text-ink transition-transform group-open:rotate-180" />
            </summary>
            <p className="px-2 pb-4 pl-11 text-sm leading-relaxed text-slate-700">{f.body}</p>
          </details>
        );
      })}
    </div>
  );
}

/** Small navy section heading used down the course pages ("Testimonials", "Frequently Asked Questions"). */
export function CourseHeading({ children }: { children: ReactNode }) {
  return <h2 className="text-2xl font-bold text-black">{children}</h2>;
}

/** "Ready to start studying?" box with one green button. */
export function ReadyBox({ cta, heading = "Ready to start studying?" }: { cta: ReactNode; heading?: string }) {
  return (
    <div className="mx-auto flex max-w-lg flex-col items-center justify-center gap-4 rounded bg-sky px-6 py-5 shadow-[0_2px_4px_rgb(0_0_0/0.15)] sm:flex-row sm:gap-7">
      <p className="text-lg font-bold text-navy-ink/85">{heading}</p>
      {cta}
    </div>
  );
}

/** "Have a question not on the list above?" line under the FAQ. */
export function AskUs({ email }: { email?: string }) {
  return (
    <div className="text-center">
      <p className="text-lg font-bold text-forest">Have a question not on the list above?</p>
      <p className="mt-0.5 text-[15px] font-semibold text-ink">
        {email
          ? <>Email us at <a href={`mailto:${email}`} className="text-navy-ink hover:underline">{email}</a> for a quick answer!</>
          : <><a href={CONTACT_URL} className="text-navy-ink hover:underline">Contact us</a> for a quick answer!</>}
      </p>
    </div>
  );
}

/** The small print under the plan columns. */
export function PlanNotes() {
  return (
    <p className="mt-6 text-center text-xs leading-relaxed text-navy-ink">
      Start with a free account; you pay only when you enrol.<br />
      By clicking Enrol you agree to our <Link href="/terms" className="font-semibold hover:underline">Terms and Conditions</Link>
      {" "}| <Link href="/privacy" className="font-semibold hover:underline">Privacy Policy</Link>
    </p>
  );
}

/**
 * Plan column in the style of the course page: mint panel, big navy name, price, items between thin rules, green button.
 * The admin's plan settings (Admin > Plans and pricing) come first; site_content.json text fills anything left empty.
 */
export function PlanCard({ plan, content, highlight: forced }: { plan?: PublicPlan; content: PlanContent | null; highlight?: boolean }) {
  const key = plan?.key ?? "";
  const name = plan?.name || content?.title || "";
  const contact = !plan || plan.contact_only;
  const highlight = forced ?? plan?.highlight;
  const tagline = plan?.tagline || content?.tagline;
  const features = plan?.features?.length ? plan.features : content?.included ?? [];
  return (
    <div className={cx("relative flex flex-col rounded-md border bg-mint px-4 pb-6 pt-5 text-center text-navy-ink",
      highlight ? "border-signup shadow-[0_0_0_1px_var(--color-signup)]" : "border-mint-line")}>
      {highlight && (
        <div className="absolute -top-3 left-1/2 -translate-x-1/2 rounded-full bg-signup px-3 py-0.5 text-[11px] font-bold uppercase tracking-wide text-white">Most popular</div>
      )}
      <h3 className="text-3xl font-bold">{name}</h3>
      <div className="mt-1 text-xl font-bold">
        {plan?.price_display || <span className="text-sm font-semibold text-[#9b1c1c]">{contact ? "Contact us for pricing" : "See price at checkout"}</span>}
      </div>
      {tagline && <p className="mt-2 text-sm">{tagline}</p>}
      <ul className="mt-2 flex-1">
        {features.map((f) => (
          <li key={f} className="mx-auto max-w-[17rem] border-t border-navy-ink/60 py-2.5 text-[15px] first:mt-2">{f}</li>
        ))}
      </ul>
      <div className="mt-5 flex flex-col items-center gap-2">
        <EnrolButton planKey={key} contact={contact} contactEmail={plan?.contact_email || content?.contact_email} label={plan?.cta_label || content?.cta} />
        {PLAN_PAGES.includes(key) && <Link href={`/${key}`} className="text-xs font-semibold text-navy-ink underline-offset-2 hover:underline">Plan details</Link>}
      </div>
    </div>
  );
}

export function EnrolButton({ planKey, contact, contactEmail, label, light, className }: { planKey: string; contact: boolean; contactEmail?: string; label?: string; light?: boolean; className?: string }) {
  const cls = className ? className : light ? cx(btn, "bg-white text-forest hover:bg-mint") : btnSignup;
  if (contact) {
    // A plan without a live price can't be bought online, so an "Enrol now" label would mislead here.
    const text = label && /contact/i.test(label) ? label : "Contact us";
    return <a href={contactEmail ? `mailto:${contactEmail}` : CONTACT_URL} className={cls}>{text}</a>;
  }
  return <Link href={`/enrol/${planKey}`} className={cls}>{label || "Enrol now"}</Link>;
}

/** Testimonial cards in a sideways-scrolling row: initial in a circle, green name, centred text. */
export function Reviews({ reviews }: { reviews: Review[] }) {
  if (!reviews.length) return null;
  return (
    <div className="-mx-1 flex snap-x gap-3 overflow-x-auto px-1 pb-3 pt-8">
      {reviews.map((r, i) => (
        <figure key={i} className="relative w-44 shrink-0 snap-start rounded border border-mint-line bg-mint px-3 pb-4 pt-10 text-center shadow-sm">
          <div aria-hidden className="absolute -top-7 left-1/2 flex size-14 -translate-x-1/2 items-center justify-center rounded-full bg-navy text-xl font-bold text-white ring-4 ring-white">
            {r.name.trim().charAt(0).toUpperCase()}
          </div>
          {r.placeholder && <div className="mb-2 inline-block rounded bg-amber-100 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-amber-800">Placeholder</div>}
          <figcaption className="text-[15px] font-bold leading-tight text-forest">{r.name}</figcaption>
          {r.rating ? <div className="mt-1 flex justify-center gap-0.5 text-amber-500">{Array.from({ length: r.rating }).map((_, j) => <Star key={j} className="size-3.5 fill-current" />)}</div> : null}
          <blockquote className="mt-2 text-[13px] leading-relaxed text-ink">{r.text}</blockquote>
        </figure>
      ))}
    </div>
  );
}

/** Light-blue question rows with a caret; the answer opens underneath. */
export function FaqList({ faq }: { faq: Faq }) {
  return (
    <div className="space-y-2.5">
      {faq.map((f) => (
        <details key={f.q} className="group">
          <summary className="flex cursor-pointer list-none items-center justify-between gap-4 rounded-sm bg-sky px-3 py-3 text-[15px] text-navy-ink shadow-[0_2px_2px_rgb(0_0_0/0.12)] marker:hidden [&::-webkit-details-marker]:hidden">
            {f.q}
            <ChevronDown aria-hidden className="size-4 shrink-0 transition-transform group-open:rotate-180" />
          </summary>
          <p className="px-3 pb-2 pt-3 text-sm font-semibold leading-relaxed text-navy-ink">{f.a}</p>
        </details>
      ))}
    </div>
  );
}
