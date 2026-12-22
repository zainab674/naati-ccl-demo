/** Server-side reads of public content from the backend (rendered per request so admin edits show immediately). */
import { connection } from "next/server";

const API_URL = process.env.API_URL || "http://127.0.0.1:8000";

export type Feature = { title: string; body: string };
export type HomeContent = {
  seo_title: string; seo_description: string; hero_title: string; hero_subtitle: string; hero_cta: string;
  features: Feature[]; how_it_works: Feature[]; disclaimer: string;
};
export type Faq = { q: string; a: string }[];
export type Review = { name: string; text: string; rating?: number; placeholder?: boolean };
export type PlanContent = {
  seo_title: string; seo_description: string; title: string; tagline: string; description: string;
  included: string[]; cta: string; contact_email?: string;
};
export type LegalContent = { title: string; draft?: boolean; updated?: string; sections: { heading: string; body: string }[] };
/** A plan as set in Admin > Plans and pricing (active plans only, in the admin's order). */
export type PublicPlan = {
  key: string; name: string; description: string; features: string[]; price_display: string; contact_only: boolean;
  tagline: string; cta_label: string; contact_email: string; highlight: boolean;
};

/** Plans with their own sales page (/self-study, /coaching); other plans link to the pricing page. */
export const PLAN_PAGES = ["self-study", "coaching"];

/** Grid columns for a row of plan cards: two side by side, three or more in threes on wide screens. */
export const planGrid = (n: number) => (n >= 3 ? "sm:grid-cols-2 lg:grid-cols-3" : n === 2 ? "sm:grid-cols-2" : "");

async function getJson<T>(path: string): Promise<T | null> {
  await connection();
  try {
    const r = await fetch(`${API_URL}/api${path}`, { cache: "no-store" });
    if (!r.ok) return null;
    return (await r.json()) as T;
  } catch {
    return null; // backend unreachable: pages render their empty states instead of failing
  }
}

export async function getContent<T>(key: string): Promise<T | null> {
  const r = await getJson<{ value: T }>(`/public/content/${key}`);
  return r?.value ?? null;
}

export async function getPlans(): Promise<PublicPlan[]> {
  return (await getJson<PublicPlan[]>("/public/plans")) ?? [];
}

export const SITE_URL = process.env.NEXT_PUBLIC_SITE_URL || "http://localhost:3000";

/** The admin-chosen theme (Settings > Theme); null when the backend is unreachable (defaults apply). */
export async function getTheme() {
  return getJson<import("./theme").Theme>("/public/theme");
}

export type PublicLanguage = { code: string; name: string; native_name: string };

/** Community languages offered (each paired with English), for the public pages. */
export async function getLanguages(): Promise<PublicLanguage[]> {
  return (await getJson<PublicLanguage[]>("/public/languages?offered=true")) ?? [];
}
