"use client";

import { useAccount } from "@/components/AppProviders";
import { useProfileSelection } from "@/lib/account";
import { posterSrc } from "@/lib/artwork";
import type { DiscoveryTitle } from "@/lib/discovery";
import styles from "./discovery.module.css";

export function useViewerProfile() {
  const account = useAccount();
  const hydrated = useProfileSelection((state) => state.hydrated);
  const owner = useProfileSelection((state) => state.accountId);
  const selected = useProfileSelection((state) => state.profileId);
  return { profileId: owner === account.data?.id ? selected : null, ready: hydrated && !account.isLoading };
}

export function TitleCard({ item }: { item: DiscoveryTitle }) {
  return <article className={styles.card}>
    <a className={styles.poster} href={`/watch/${item.id}`} aria-label={`Watch ${item.title}`}>
      <img src={posterSrc(item.poster_url)} alt="" loading="lazy" />
    </a>
    <div className={styles.cardBody}><p className={styles.meta}>{item.release_year ?? "Independent"} · {item.genres.slice(0, 2).join(" / ")}</p>
      <h3><a href={`/watch/${item.id}`}>{item.title}</a></h3>
      {item.reasons.length > 0 && <p className={styles.reason}>{item.reasons.join(" · ")}</p>}
      <p className={styles.credit}>{item.attribution} · <a href={item.license_url}>{item.license_type}</a></p>
    </div>
  </article>;
}

export function TitleRail({ title, items }: { title: string; items: DiscoveryTitle[] }) {
  if (!items.length) return null;
  return <section className={styles.rail} aria-label={title}><h2>{title}</h2>
    <div className={styles.railItems}>{items.map((item) => <TitleCard key={item.id} item={item} />)}</div>
  </section>;
}
