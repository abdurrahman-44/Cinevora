"use client";

import { Bookmark, House, Search, UserRound, Users } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import styles from "./app-shell.module.css";

type InstallEvent = Event & {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
};

const links = [
  { label: "Home", href: "/", Icon: House },
  { label: "Search", href: "/discover", Icon: Search },
  { label: "My List", href: "/my-list", Icon: Bookmark },
  { label: "Parties", href: "/party", Icon: Users },
  { label: "Account", href: "/account", Icon: UserRound },
];

export function AppShell() {
  const path = usePathname();
  const [offer, setOffer] = useState<InstallEvent | null>(null);
  useEffect(() => {
    if (process.env.NODE_ENV !== "production") return;
    const capture = (event: Event) => {
      event.preventDefault();
      setOffer(event as InstallEvent);
    };
    const installed = () => setOffer(null);
    window.addEventListener("beforeinstallprompt", capture);
    window.addEventListener("appinstalled", installed);
    if ("serviceWorker" in navigator && window.isSecureContext) {
      void navigator.serviceWorker.register("/service-worker.js").catch(() => {
        // The website remains available if local browser policy disables service workers.
      });
    }
    return () => {
      window.removeEventListener("beforeinstallprompt", capture);
      window.removeEventListener("appinstalled", installed);
    };
  }, []);
  if (path.startsWith("/admin") || path.startsWith("/studio") || path.startsWith("/playback-test")) return null;

  async function install() {
    if (!offer) return;
    setOffer(null);
    try {
      await offer.prompt();
      await offer.userChoice;
    } catch {
      // The browser may revoke an outstanding installation offer.
    }
  }
  return <>
    {offer && <div className={styles.install}><button onClick={() => void install()}>Install Cinevora</button>
      <button aria-label="Dismiss installation offer" onClick={() => setOffer(null)}>×</button></div>}
    <nav className={styles.nav} aria-label="Mobile navigation">
      {links.map(({ href, label, Icon }) => {
        const active = href === "/" ? path === "/" : path === href || path.startsWith(`${href}/`);
        return <Link key={href} href={href} prefetch={false} aria-current={active ? "page" : undefined}>
          <Icon size={19} aria-hidden="true" /><span>{label}</span>
        </Link>;
      })}
    </nav>
    <div className={styles.mobileSpace} aria-hidden="true" />
  </>;
}
