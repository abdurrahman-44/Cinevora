"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { isHlsSource, useHlsPlayback } from "./useHlsPlayback";
import styles from "./VideoPlayer.module.css";

type Progress = { currentTime: number; completed: boolean };

type VideoPlayerProps = {
  movieId: string;
  title: string;
  src: string;
};

const progressKey = (movieId: string) => `cinevora:playback:${movieId}`;

function formatTime(seconds: number): string {
  const safeSeconds = Math.max(0, Math.floor(seconds));
  const hours = Math.floor(safeSeconds / 3600);
  const minutes = Math.floor((safeSeconds % 3600) / 60);
  const remainingSeconds = safeSeconds % 60;
  return hours > 0
    ? `${hours}:${String(minutes).padStart(2, "0")}:${String(remainingSeconds).padStart(2, "0")}`
    : `${minutes}:${String(remainingSeconds).padStart(2, "0")}`;
}

export function VideoPlayer({ movieId, title, src }: VideoPlayerProps) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const lastSavedAt = useRef(0);
  const [duration, setDuration] = useState(0);
  const [currentTime, setCurrentTime] = useState(0);
  const [resumeAt, setResumeAt] = useState(0);
  const [progressLoaded, setProgressLoaded] = useState(false);
  const [error, setError] = useState(false);
  const [retry, setRetry] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const [pictureInPicture, setPictureInPicture] = useState(false);
  const onFatal = useCallback(() => setError(true), []);
  const hls = useHlsPlayback(videoRef, src, retry, onFatal);

  const saveProgress = useCallback((video: HTMLVideoElement, completed = false) => {
    if (!Number.isFinite(video.currentTime) || video.currentTime < 0) return;
    const progress: Progress = { currentTime: video.currentTime, completed };
    try {
      window.localStorage.setItem(progressKey(movieId), JSON.stringify(progress));
    } catch {
      // Playback remains available when browser storage is disabled or full.
    }
  }, [movieId]);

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
    let stored: string | null = null;
    try {
      stored = window.localStorage.getItem(progressKey(movieId));
    } catch {
      // Continue with an empty progress state when browser storage is unavailable.
    }
    if (stored) {
      try {
        const progress = JSON.parse(stored) as Partial<Progress>;
        if (progress.completed !== true && Number.isFinite(progress.currentTime) && (progress.currentTime ?? 0) > 2) {
          setResumeAt(progress.currentTime ?? 0);
        }
      } catch {
        try {
          window.localStorage.removeItem(progressKey(movieId));
        } catch {
          // Ignore unavailable browser storage.
        }
      }
    }
    setProgressLoaded(true);
  }, [movieId, src, retry]);

  useEffect(() => {
    const video = videoRef.current;
    if (progressLoaded && video && video.readyState >= HTMLMediaElement.HAVE_METADATA) syncMetadata();
  }, [retry, src, syncMetadata, progressLoaded]);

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
    const now = Date.now();
    if (now - lastSavedAt.current >= 10_000) {
      saveProgress(video);
      lastSavedAt.current = now;
    }
  };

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

  return (
    <div className={styles.shell} data-testid="video-player-shell">
      <video
        key={retry}
        ref={videoRef}
        className="video-player"
        src={isHlsSource(src) ? undefined : src}
        controls
        playsInline
        preload="metadata"
        aria-label={`Play ${title}`}
        data-testid="video-player"
        onLoadedMetadata={() => { if (progressLoaded) syncMetadata(); }}
        onTimeUpdate={onTimeUpdate}
        onPlay={() => setIsPlaying(true)}
        onPlaying={() => setIsPlaying(true)}
        onPause={() => {
          setIsPlaying(false);
          if (videoRef.current) saveProgress(videoRef.current);
        }}
        onEnded={() => {
          setIsPlaying(false);
          if (videoRef.current) saveProgress(videoRef.current, true);
          setResumeAt(0);
        }}
        onError={() => setError(true)}
      />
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
          <select aria-label="Subtitle track" value={hls.subtitle} onChange={(event) => hls.selectSubtitle(Number(event.target.value))}>
            <option value={-1}>Off</option>
            {hls.subtitleTracks.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
          </select>
        </label>}
      </div>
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
