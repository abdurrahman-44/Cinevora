import { notFound } from "next/navigation";
import { VideoPlayer } from "@/components/VideoPlayer";

export default function PlaybackTestPage() {
  if (process.env.NODE_ENV !== "development") notFound();
  return (
    <main className="watch-page">
      <header className="watch-header"><a href="/">Back to Cinevora</a><span className="brand">LOCAL PLAYER TEST</span></header>
      <section className="watch-content">
        <p className="movie-meta">DEVELOPMENT TEST FIXTURE · NOT A CATALOG TITLE</p>
        <h1>Playback smoke test</h1>
        <p className="watch-description">A locally generated synthetic clip used to verify browser decoding, playback, seeking, and resume behavior.</p>
        <VideoPlayer movieId="local-playback-smoke-test" title="Local playback smoke test" src="/api/test-media" />
      </section>
    </main>
  );
}
