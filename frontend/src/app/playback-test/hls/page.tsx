import { notFound } from "next/navigation";
import { VideoPlayer } from "@/components/VideoPlayer";

export default function HlsPlaybackTestPage() {
  if (process.env.NODE_ENV !== "development") notFound();
  return (
    <main className="watch-page">
      <header className="watch-header"><a href="/">Back to Cinevora</a><span className="brand">LOCAL PLAYER TEST</span></header>
      <section className="watch-content">
        <p className="movie-meta">DEVELOPMENT TEST FIXTURE · NOT A CATALOG TITLE</p>
        <h1>Adaptive playback test</h1>
        <VideoPlayer movieId="local-hls-smoke-test" title="Local HLS smoke test" src="/api/test-hls/master.m3u8" />
      </section>
    </main>
  );
}
