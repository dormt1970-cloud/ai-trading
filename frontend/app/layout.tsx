import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import "@fontsource/ibm-plex-sans/400.css";
import "@fontsource/ibm-plex-sans/500.css";
import "@fontsource/ibm-plex-sans/600.css";
import "@fontsource/ibm-plex-sans-hebrew/400.css";
import "@fontsource/ibm-plex-sans-hebrew/500.css";
import "@fontsource/ibm-plex-sans-hebrew/600.css";
import "./globals.css";
import { LangProvider } from "@/lib/i18n";
import { LiveProvider } from "@/lib/live";
import { Shell } from "@/components/Shell";

export const metadata: Metadata = { title: "AI Trading (Demo)", robots: { index: false } };
export const viewport: Viewport = { width: "device-width", initialScale: 1, viewportFit: "cover", themeColor: "#121315" };

export default function Layout({ children }: { children: ReactNode }) {
  return <html lang="en"><body><LangProvider><LiveProvider><Shell>{children}</Shell></LiveProvider></LangProvider></body></html>;
}
