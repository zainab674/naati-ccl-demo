/** Theme data shared by the server (root layout) and the client (ThemeProvider). No "use client" here. */

export type Theme = {
  brand_color: string; name: string; tagline: string; logo_url: string | null; hero_url?: string | null; palette: Record<string, string>;
};

export const DEFAULT_THEME: Theme = { brand_color: "#d6303c", name: "Benchmark Education", tagline: "NAATI CCL PREP", logo_url: null, hero_url: null, palette: {} };

/** The sidebar colour for a theme: charcoal (globals.css) with the default Benchmark red, OET navy with Benchmark
 *  green (edubenchmark.com/oet), otherwise the brand's darkest shade. null = keep the globals.css charcoal. */
export function sidebarColor(brandColor: string, palette: Record<string, string>): string | null {
  const brand = brandColor.toLowerCase();
  if (brand === DEFAULT_THEME.brand_color) return null;
  if (brand === "#17805f") return "#0c3a5e";
  const dark = palette["950"];
  return dark && /^#[0-9a-f]{6}$/i.test(dark) ? dark : null;
}

/** CSS that overrides the default brand palette (globals.css) with the admin's chosen one. */
export function paletteCss(palette: Record<string, string>, brandColor = DEFAULT_THEME.brand_color) {
  let vars = Object.entries(palette).filter(([k, v]) => /^\d+$/.test(k) && /^#[0-9a-f]{6}$/i.test(v))
    .map(([k, v]) => `--color-brand-${k}:${v};`).join("");
  const sidebar = sidebarColor(brandColor, palette);
  if (vars && sidebar) vars += `--color-sidebar:${sidebar};`;
  return vars ? `:root:root{${vars}}` : "";
}
