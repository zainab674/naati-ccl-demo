/** Theme data shared by the server (root layout) and the client (ThemeProvider). No "use client" here. */

export type Theme = {
  brand_color: string; name: string; tagline: string; logo_url: string | null; hero_url?: string | null; palette: Record<string, string>;
};

export const DEFAULT_THEME: Theme = { brand_color: "#17805f", name: "Benchmark Education", tagline: "NAATI CCL PREP", logo_url: null, hero_url: null, palette: {} };

/** CSS that overrides the default brand palette (globals.css) with the admin's chosen one. */
export function paletteCss(palette: Record<string, string>, brandColor = DEFAULT_THEME.brand_color) {
  let vars = Object.entries(palette).filter(([k, v]) => /^\d+$/.test(k) && /^#[0-9a-f]{6}$/i.test(v))
    .map(([k, v]) => `--color-brand-${k}:${v};`).join("");
  // The sidebar stays OET navy (edubenchmark.com/oet) with the default green, and takes the brand's darkest shade otherwise.
  const dark = palette["950"];
  if (vars && dark && /^#[0-9a-f]{6}$/i.test(dark) && brandColor.toLowerCase() !== DEFAULT_THEME.brand_color) vars += `--color-sidebar:${dark};`;
  return vars ? `:root:root{${vars}}` : "";
}
