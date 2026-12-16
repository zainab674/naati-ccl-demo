import type { Metadata } from "next";
import { Montserrat, Open_Sans } from "next/font/google";

import { ThemeProvider } from "@/components/Theme";
import { getTheme } from "@/lib/content";
import { DEFAULT_THEME, paletteCss } from "@/lib/theme";
import "./globals.css";

// Open Sans, as on edubenchmark.com, so the CCL platform matches Benchmark Education's main site.
const openSans = Open_Sans({ variable: "--font-open-sans", subsets: ["latin", "latin-ext"], style: ["normal", "italic"] });
// Montserrat for headings in the signed-in platform, as on edubenchmark.com/oet/dashboard.
const montserrat = Montserrat({ variable: "--font-montserrat", subsets: ["latin", "latin-ext"], weight: ["600", "700"] });

export async function generateMetadata(): Promise<Metadata> {
  const name = (await getTheme())?.name || DEFAULT_THEME.name;
  return {
    title: { default: `${name} | NAATI CCL Practice`, template: `%s | ${name}` },
    description:
      "NAATI CCL practice dialogues and mock tests in English and Filipino, Hindi, Mandarin, Punjabi, Arabic, Nepali, Vietnamese, Urdu, Gujarati, Malayalam, Japanese, Portuguese or Spanish, with detailed feedback on every deduction.",
  };
}

export default async function RootLayout({ children }: LayoutProps<"/">) {
  // The admin's theme (Settings > Theme) is read per request, so a change shows on the next page load.
  const theme = (await getTheme()) ?? DEFAULT_THEME;
  const css = paletteCss(theme.palette, theme.brand_color);
  return (
    <html lang="en" className={`${openSans.variable} ${montserrat.variable} h-full antialiased`}>
      {/* Not `css && ...`: an empty string would render a text node in <head>, break hydration and drop the CSS. */}
      <head>{css ? <style id="brand-theme">{css}</style> : null}</head>
      <body className="min-h-full font-sans"><ThemeProvider theme={theme}>{children}</ThemeProvider></body>
    </html>
  );
}
