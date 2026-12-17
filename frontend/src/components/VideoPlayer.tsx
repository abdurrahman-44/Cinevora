"use client";

import { useCallback, useEffect, useRef, useState, type CSSProperties } from "react";
import { accountRequest, jsonRequest } from "@/lib/account";
import { useCatalogSubtitles } from "@/lib/subtitles";
import { isHlsSource, useHlsPlayback } from "./useHlsPlayback";
import styles from "./VideoPlayer.module.css";

type Progress = { currentTime: number; completed: boolean };
type RemoteProgress = { current_time: number; duration: number; completed: boolean };

type VideoPlayerProps = {
  movieId: string;
  title: string;
  src: string;
  profileId?: string | null;
  onComplete?: () => void;
  autoPlay?: boolean;
  catalogSubtitles?: boolean;
};

const progressKey = (movieId: string, profileId?: string | null) =>
  profileId ? `cinevora:playback:${profileId}:${movieId}` : `cinevora:playback:${movieId}`;

function formatTime(seconds: number): string {
  const safeSeconds = Math.max(0, Math.floor(seconds));
  const hours = Math.floor(safeSeconds / 3600);
  const minutes = Math.floor((safeSeconds % 3600) / 60);
  const remainingSeconds = safeSeconds % 60;
  return hours > 0
    ? `${hours}:${String(minutes).padStart(2, "0")}:${String(remainingSeconds).padStart(2, "0")}`
    : `${minutes}:${String(remainingSeconds).padStart(2, "0")}`;
}

export function VideoPlayer({ movieId, title, src, profileId = null, onComplete, autoPlay = false, catalogSubtitles = false }: VideoPlayerProps) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const lastSavedAt = useRef(0);
  const lastRemoteSavedAt = useRef(0);
  const markedComplete = useRef(false);
  const autoPlayed = useRef(false);
  const [duration, setDuration] = useState(0);
  const [currentTime, setCurrentTime] = useState(0);
  const [resumeAt, setResumeAt] = useState(0);
  const [progressLoaded, setProgressLoaded] = useState(false);
  const [error, setError] = useState(false);
  const [retry, setRetry] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const [pictureInPicture, setPictureInPicture] = useState(false);
  const [watched, setWatched] = useState(false);
  const [marking, setMarking] = useState(false);
  const [markError, setMarkError] = useState("");
  const onFatal = useCallback(() => setError(true), []);
  const hls = useHlsPlayback(videoRef, src, retry, onFatal);
  const subtitles = useCatalogSubtitles(catalogSubtitles ? movieId : null, profileId);
  const captionSettings = subtitles.settings;
  const captionStyle = {
    "--caption-color": { white: "#fff", yellow: "#fff273", cyan: "#bef9ff" }[captionSettings.color],
    "--caption-bg": `rgba(0,0,0,${captionSettings.opacity})`,
    "--caption-size": { small: "0.82em", normal: "1em", large: "1.27em" }[captionSettings.size],
  } as CSSProperties;

  const saveProgress = useCallback(async (video: HTMLVideoElement, completed = false, flush = false) => {
    if (!Number.isFinite(video.currentTime) || video.currentTime < 0) return false;
    const duration = Number.isFinite(video.duration) && video.duration > 0 ? video.duration : undefined;
    const currentTime = completed && duration ? duration : video.currentTime;
    const progress: Progress = { currentTime, completed };
    try {
      window.localStorage.setItem(progressKey(movieId, profileId), JSON.stringify(progress));
    } catch {
      // Playback remains available when browser storage is disabled or full.
    }
    if (!profileId) return true;
    const now = Date.now();
    if (!flush && now - lastRemoteSavedAt.current < 15_000) return true;
    lastRemoteSavedAt.current = now;
    try {
      await accountRequest(`/profiles/${encodeURIComponent(profileId)}/progress/${encodeURIComponent(movieId)}`,
        { ...jsonRequest("PUT", { current_time: currentTime, duration, completed, flush }), keepalive: flush });
      return true;
    } catch {
      return false; // Keep the local copy while the profile API is unavailable.
    }
  }, [movieId, profileId]);

  const syncMetadata = useCallback(() => {
    const video = videoRef.current;
    if (!video || !Number.isFinite(video.duration) || video.duration <= 0 || video.videoWidth <= 0 || video.videoHeight <= 0) {
      setError(true);
      return;
    }
    setDuration(video.duration);
    if (resumeAt > 0 && resumeAt < video.duration - 5) {
      setCurrentTime(resumeAt);
    } else {
      setResumeAt(0);
    }
  }, [resumeAt]);

  useEffect(() => {
    setProgressLoaded(false);
    setError(false);
    setDuration(0);
    setCurrentTime(0);
    setResumeAt(0);
    setWatched(false);
    setMarkError("");
    markedComplete.current = false;
    autoPlayed.current = false;
    lastSavedAt.current = 0;
    lastRemoteSavedAt.current = 0;
    const controller = new AbortController();
    const readLocal = (): Partial<Progress> | null => {
      try {
        const stored = window.localStorage.getItem(progressKey(movieId, profileId));
        return stored ? JSON.parse(stored) as Partial<Progress> : null;
      } catch {
        return null;
      }
    };
    const load = async () => {
      let progress = readLocal();
      if (profileId) {
        try {
          const remote = await accountRequest<RemoteProgress | null>(
            `/profiles/${encodeURIComponent(profileId)}/progress/${encodeURIComponent(movieId)}`,
            { signal: controller.signal },
          );
          progress = remote ? { currentTime: remote.current_time, completed: remote.completed } : null;
          if (!remote) {
            try { window.localStorage.removeItem(progressKey(movieId, profileId)); } catch { /* optional storage */ }
          }
        } catch {
          // Keep local progress available when the profile API cannot be reached.
        }
      }
      if (controller.signal.aborted) return;
      markedComplete.current = progress?.completed === true;
      setWatched(markedComplete.current);
      if (progress && progress.completed !== true && Number.isFinite(progress.currentTime) && (progress.currentTime ?? 0) > 2) {
        setResumeAt(progress.currentTime ?? 0);
      }
      setProgressLoaded(true);
    };
    void load();
    return () => controller.abort();
  }, [movieId, src, retry, profileId]);

  useEffect(() => {
    const video = videoRef.current;
    if (progressLoaded && video && video.readyState >= HTMLMediaElement.HAVE_METADATA) syncMetadata();
  }, [retry, src, syncMetadata, progressLoaded]);

  useEffect(() => {
    const video = videoRef.current;
    if (!autoPlay || !progressLoaded || !duration || !video || autoPlayed.current) return;
    autoPlayed.current = true;
    if (resumeAt > 2 && resumeAt < video.duration - 5) video.currentTime = resumeAt;
    setResumeAt(0);
    void video.play().catch(() => { /* Browser autoplay policy may require a click. */ });
  }, [autoPlay, duration, progressLoaded, resumeAt]);

  useEffect(() => {
    setPictureInPicture(document.pictureInPictureEnabled);
  }, []);

  const seekTo = (seconds: number) => {
    const video = videoRef.current;
    if (!video || !Number.isFinite(seconds)) return;
    video.currentTime = Math.min(Math.max(seconds, 0), Math.max(0, video.duration - 0.25));
    setCurrentTime(video.currentTime);
  };

  const onTimeUpdate = () => {
    const video = videoRef.current;
    if (!video) return;
    setCurrentTime(video.currentTime);
    if (!progressLoaded) return;
    const now = Date.now();
    if (now - lastSavedAt.current >= 10_000) {
      void saveProgress(video, markedComplete.current);
      lastSavedAt.current = now;
    }
  };

  useEffect(() => {
    if (!profileId) return;
    const flush = () => {
      if (document.visibilityState === "hidden" && videoRef.current && progressLoaded) {
        void saveProgress(videoRef.current, markedComplete.current, true);
      }
    };
    document.addEventListener("visibilitychange", flush);
    return () => document.removeEventListener("visibilitychange", flush);
  }, [profileId, progressLoaded, saveProgress]);

  const togglePlayback = async () => {
    const video = videoRef.current;
    if (!video) return;
    if (video.paused) {
      try {
        await video.play();
      } catch {
        setError(true);
      }
    } else {
      video.pause();
    }
  };

  const togglePictureInPicture = async () => {
    const video = videoRef.current;
    if (!video || !document.pictureInPictureEnabled) return;
    try {
      if (document.pictureInPictureElement === video) {
        await document.exitPictureInPicture();
      } else {
        await video.requestPictureInPicture();
      }
    } catch {
      // Picture-in-picture is an optional browser capability.
    }
  };

  const applyResume = () => {
    seekTo(resumeAt);
    setResumeAt(0);
  };

  const markAsWatched = async () => {
    const video = videoRef.current;
    if (!video || !profileId) return;
    setMarking(true); setMarkError("");
    markedComplete.current = true;
    video.pause();
    const saved = await saveProgress(video, true, true);
    setMarking(false);
    if (saved) { setWatched(true); setResumeAt(0); }
    else { markedComplete.current = false; setMarkError("Could not mark this title as watched. Try again."); }
  };

  return (
    <div className={styles.shell} data-testid="video-player-shell">
      <video
        key={retry}
        ref={videoRef}
        className={`video-player ${styles.captions}`}
        style={captionStyle}
        src={isHlsSource(src) ? undefined : src}
        controls
        playsInline
        preload="metadata"
        aria-label={`Play ${title}`}
        data-testid="video-player"
        onLoadedMetadata={() => { if (progressLoaded) syncMetadata(); }}
        onTimeUpdate={onTimeUpdate}
        onPlay={() => {
          setIsPlaying(true);
          if (markedComplete.current && videoRef.current) {
            markedComplete.current = false; setWatched(false); videoRef.current.currentTime = 0;
          }
        }}
        onPlaying={() => setIsPlaying(true)}
        onPause={() => {
          setIsPlaying(false);
          if (videoRef.current && progressLoaded) void saveProgress(videoRef.current, markedComplete.current, true);
        }}
        onEnded={() => {
          setIsPlaying(false);
          markedComplete.current = true; setWatched(true);
          if (videoRef.current && progressLoaded) void saveProgress(videoRef.current, true, true);
          setResumeAt(0);
          onComplete?.();
        }}
        onError={() => setError(true)}
      >
        {subtitles.track && subtitles.objectUrl && <track key={subtitles.objectUrl} kind="captions"
          label={subtitles.track.label} srcLang={subtitles.track.language_code} src={subtitles.objectUrl}
          default onLoad={(event) => { event.currentTarget.track.mode = "showing"; }} />}
      </video>
      <div className={styles.controls} aria-label="Playback controls">
        <button type="button" aria-label={isPlaying ? "Pause" : "Play"} onClick={togglePlayback} disabled={error}>
          {isPlaying ? "Pause" : "Play"}
        </button>
        <button type="button" aria-label="Rewind 10 seconds" onClick={() => seekTo(currentTime - 10)} disabled={!duration}>−10s</button>
        <button type="button" aria-label="Forward 10 seconds" onClick={() => seekTo(currentTime + 10)} disabled={!duration}>+10s</button>
        <label className={styles.speed}>Speed
          <select aria-label="Playback speed" value={speed} onChange={(event) => {
            const nextSpeed = Number(event.target.value);
            setSpeed(nextSpeed);
            if (videoRef.current) videoRef.current.playbackRate = nextSpeed;
          }}>
            {[0.75, 1, 1.25, 1.5, 2].map((rate) => <option key={rate} value={rate}>{rate}×</option>)}
          </select>
        </label>
        {pictureInPicture && <button type="button" onClick={togglePictureInPicture}>Picture in picture</button>}
        {profileId && <button type="button" onClick={() => void markAsWatched()} disabled={!duration || !progressLoaded || marking || watched}>
          {watched ? "Marked as watched" : marking ? "Saving…" : "Mark as watched"}
        </button>}
        {hls.levels.length > 0 && <label className={styles.speed}>Quality
          <select aria-label="Stream quality" value={hls.level} onChange={(event) => hls.selectLevel(Number(event.target.value))}>
            <option value={-1}>Auto</option>
            {hls.levels.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
          </select>
        </label>}
        {hls.audioTracks.length > 1 && <label className={styles.speed}>Audio
          <select aria-label="Audio track" value={hls.audio} onChange={(event) => hls.selectAudio(Number(event.target.value))}>
            {hls.audioTracks.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
          </select>
        </label>}
        {hls.subtitleTracks.length > 0 && <label className={styles.speed}>Subtitles
          <select aria-label="Subtitle track" value={hls.subtitle} onChange={(event) => {
            subtitles.select(""); hls.selectSubtitle(Number(event.target.value));
          }}>
            <option value={-1}>Off</option>
            {hls.subtitleTracks.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
          </select>
        </label>}
        {subtitles.tracks.length > 0 && <label className={styles.speed}>Catalog subtitles
          <select aria-label="Catalog subtitles" value={subtitles.track ? subtitles.selected : ""} onChange={(event) => {
            hls.selectSubtitle(-1); subtitles.select(event.target.value);
          }}>
            <option value="">Off</option>
            {subtitles.tracks.map((track) => <option key={track.id} value={track.id}>{track.label}</option>)}
          </select>
        </label>}
      </div>
      {subtitles.error && <p role="status">{subtitles.error.message}</p>}
      {subtitles.track && <details className={styles.captionSettings}>
        <summary>Subtitle settings and credit</summary>
        <div className={styles.controls}>
          <label className={styles.speed}>Subtitle size<select value={captionSettings.size}
            onChange={(event) => subtitles.update({ size: event.target.value as typeof captionSettings.size })}>
            <option value="small">Small</option><option value="normal">Normal</option><option value="large">Large</option>
          </select></label>
          <label className={styles.speed}>Subtitle color<select value={captionSettings.color}
            onChange={(event) => subtitles.update({ color: event.target.value as typeof captionSettings.color })}>
            <option value="white">White</option><option value="yellow">Yellow</option><option value="cyan">Cyan</option>
          </select></label>
          <label className={styles.speed}>Subtitle background
            <input type="range" min={0} max={1} step={0.05} value={captionSettings.opacity}
              onChange={(event) => subtitles.update({ opacity: Number(event.target.value) })} />
          </label>
          <label className={styles.speed}>Subtitle delay (seconds)
            <input type="number" min={-5} max={5} step={0.25} value={captionSettings.delay}
              onChange={(event) => subtitles.update({ delay: Math.min(5, Math.max(-5, Number(event.target.value))) })} />
          </label>
        </div>
        <p>{subtitles.track.attribution} · <a href={subtitles.track.license_url}>{subtitles.track.license_type}</a></p>
      </details>}
      <label className={styles.seek}>
        <span>{formatTime(currentTime)} <span aria-hidden="true">/</span> {formatTime(duration)}</span>
        <input
          type="range"
          aria-label="Seek"
          min={0}
          max={duration || 1}
          step={0.1}
          value={duration ? Math.min(currentTime, duration) : 0}
          disabled={!duration || error}
          onChange={(event) => seekTo(Number(event.target.value))}
        />
      </label>
      <div className={styles.status} aria-live="polite">
        <span>{duration > 0 ? `${formatTime(duration)} total` : "Loading media metadata…"}</span>
        <span>{duration > 0 ? "Playback ready" : "Checking source"}</span>
      </div>
      {markError && <p className={styles.error} role="alert">{markError}</p>}
      {resumeAt > 2 && duration > resumeAt + 5 && !error && (
        <div className={styles.resume}>
          <span>Continue from {formatTime(resumeAt)}?</span>
          <button type="button" onClick={applyResume}>Resume</button>
          <button type="button" onClick={() => { seekTo(0); setResumeAt(0); }}>Start over</button>
        </div>
      )}
      {error && (
        <div className={styles.error} role="alert">
          <p>This source could not be played in this browser.</p>
          <button type="button" onClick={() => { setError(false); setRetry((value) => value + 1); }}>Retry source</button>
        </div>
      )}
    </div>
  );
}
