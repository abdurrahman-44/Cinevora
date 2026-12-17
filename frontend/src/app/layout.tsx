import type { Metadata, Viewport } from "next";
import { AppProviders } from "@/components/AppProviders";
import { AppShell } from "@/components/AppShell";
import "./globals.css";

export const metadata: Metadata = {
  title: "Cinevora — Unlimited Entertainment. Zero Subscriptions.",
  description: "Discover independent films with transparent rights and verified playback.",
  applicationName: "Cinevora",
  icons: { icon: "/favicon.svg", shortcut: "/favicon.svg", apple: "/pwa/apple-touch-icon.png" },
  appleWebApp: { capable: true, title: "Cinevora", statusBarStyle: "black" },
};

export const viewport: Viewport = { themeColor: "#08090F", viewportFit: "cover" };

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body><AppProviders>{children}<AppShell /></AppProviders></body></html>;
}
