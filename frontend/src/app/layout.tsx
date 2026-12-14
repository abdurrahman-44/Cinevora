import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Cinevora — Unlimited Entertainment. Zero Subscriptions.",
  description: "Discover independent films with transparent rights and verified playback.",
  applicationName: "Cinevora",
  icons: { icon: "/favicon.svg", shortcut: "/favicon.svg" },
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body>{children}</body></html>;
}
