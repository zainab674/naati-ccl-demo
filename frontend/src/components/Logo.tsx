"use client";

import { DEFAULT_THEME } from "@/lib/theme";
import { cx } from "./cx";
import { useTheme } from "./Theme";

/**
 * The admin's uploaded logo when there is one; otherwise, under the default name, Benchmark Education's own
 * wordmark (the one on edubenchmark.com); for any other name, a letter tile.
 */
export function Logo({ light, compact }: { light?: boolean; compact?: boolean }) {
  const t = useTheme();
  const wordmark = !t.logo_url && t.name.trim() === DEFAULT_THEME.name;
  const tagline = t.tagline && (
    <div className={cx("text-[11px] font-semibold uppercase tracking-wide", light ? "text-white/80" : "text-brand-600")}>{t.tagline}</div>
  );
  if (wordmark) {
    return (
      <div className="flex items-center gap-3">
        {/* eslint-disable-next-line @next/next/no-img-element -- small static brand asset */}
        <img src="/brand/benchmark-logo.webp" alt={t.name} width={110} height={28}
          className={cx("h-7 w-auto", light && "rounded-sm bg-white px-1.5 py-0.5")} />
        {tagline && <div className={cx("border-l pl-3 leading-tight", light ? "border-white/30" : "border-slate-300", compact && "hidden sm:block")}>{tagline}</div>}
      </div>
    );
  }
  return (
    <div className="flex items-center gap-2.5">
      {t.logo_url
        // eslint-disable-next-line @next/next/no-img-element -- admin-uploaded logo served by the API
        ? <img src={t.logo_url} alt="" className="size-8 rounded object-contain" />
        : <div className="flex size-8 items-center justify-center rounded bg-brand-600 text-sm font-bold text-white">{t.name.trim().charAt(0).toUpperCase() || "B"}</div>}
      <div className={cx("leading-tight", compact && "hidden sm:block")}>
        <div className={cx("text-sm font-semibold", light ? "text-white" : "text-ink")}>{t.name}</div>
        {tagline}
      </div>
    </div>
  );
}
