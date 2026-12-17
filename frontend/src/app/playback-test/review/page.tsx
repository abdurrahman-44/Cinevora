import { notFound } from "next/navigation";
import { VideoPlayer } from "@/components/VideoPlayer";

// This route is isolated from the public catalog and exists only in development.
export default async function ReviewPlaybackPage({ searchParams }: { searchParams: Promise<{ asset?: string }> }) {
  const { asset } = await searchParams;
  const localAsset = asset && process.env.CINEVORA_REVIEW_ASSETS?.split(",").includes(asset)
    ? asset : process.env.CINEVORA_REVIEW_LOCAL_ASSET;
  const resolution = process.env.CINEVORA_REVIEW_SOURCE === "blender-bbb-240" ? 240
    : process.env.CINEVORA_REVIEW_SOURCE === "blender-bbb-480" ? 480 : null;
  const validLocalAsset = localAsset && /^[0-9a-f]{64}$/.test(localAsset) ? localAsset : null;
  if (process.env.NODE_ENV !== "development" || (!resolution && !validLocalAsset)) notFound();
  const src = validLocalAsset ? `http://127.0.0.1:8000/api/v1/media/${validLocalAsset}`
    : `https://video.blender.org/object-storage/web_videos/6402b77c-b61f-4a06-96ca-c8420a2becf4-${resolution}.mp4`;
  const title = validLocalAsset ? "Local source review" : "Big Buck Bunny";
  return (
    <main className="watch-page">
      <header className="watch-header"><a href="/">Back to Cinevora</a><span className="brand">SOURCE REVIEW</span></header>
      <section className="watch-content">
        <p className="movie-meta">DEVELOPMENT REVIEW · NOT A PUBLIC CATALOG ENTRY</p>
        <h1>{title}</h1>
        {!validLocalAsset && <p className="watch-description">© copyright 2008, Blender Foundation / www.bigbuckbunny.org · {" "}
          <a href="https://creativecommons.org/licenses/by/3.0/">CC BY 3.0</a>
        </p>}
        <VideoPlayer movieId={`review-${validLocalAsset ?? resolution}`} title={title} src={src} />
      </section>
    </main>
  );
}
