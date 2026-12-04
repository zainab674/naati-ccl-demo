import type { Metadata } from "next";
import { Geist, Inter, Playfair_Display } from "next/font/google";

import { ThemeProvider } from "@/components/Theme";
import { getTheme } from "@/lib/content";
import { DEFAULT_THEME, paletteCss } from "@/lib/theme";
import "./globals.css";

const inter = Inter({ variable: "--font-inter", subsets: ["latin", "latin-ext"] });
const geist = Geist({ variable: "--font-geist", subsets: ["latin", "latin-ext"] });
const playfair = Playfair_Display({ variable: "--font-playfair", subsets: ["latin", "latin-ext"], style: ["normal", "italic"] });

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
  const css = paletteCss(theme.palette);
  return (
    <html lang="en" className={`${inter.variable} ${geist.variable} ${playfair.variable} h-full antialiased`}>
      {/* Not `css && ...`: an empty string would render a text node in <head>, break hydration and drop the CSS. */}
      <head>{css ? <style id="brand-theme">{css}</style> : null}</head>
      <body className="min-h-full font-sans"><ThemeProvider theme={theme}>{children}</ThemeProvider></body>
    </html>
  );
}
