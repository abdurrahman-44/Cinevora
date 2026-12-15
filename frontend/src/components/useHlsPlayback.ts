"use client";

import { useEffect, useRef, useState, type RefObject } from "react";
import type Hls from "hls.js";

type Track = { id: number; label: string };

export function isHlsSource(src: string): boolean {
  return /\.m3u8(?:[?#]|$)/i.test(src);
}

export function useHlsPlayback(
  videoRef: RefObject<HTMLVideoElement | null>, src: string, retry: number, onFatal: () => void,
) {
  const instance = useRef<Hls | null>(null);
  const [levels, setLevels] = useState<Track[]>([]);
  const [audioTracks, setAudioTracks] = useState<Track[]>([]);
  const [subtitleTracks, setSubtitleTracks] = useState<Track[]>([]);
  const [level, setLevel] = useState(-1);
  const [audio, setAudio] = useState(-1);
  const [subtitle, setSubtitle] = useState(-1);

  useEffect(() => {
    const video = videoRef.current;
    if (!video || !isHlsSource(src)) return;
    let disposed = false;
    let player: Hls | null = null;
    let recoveredMedia = false;
    let retriedNetwork = false;
    setLevels([]);
    setAudioTracks([]);
    setSubtitleTracks([]);
    setLevel(-1);
    setAudio(-1);
    setSubtitle(-1);

    void import("hls.js").then(({ default: HlsJs }) => {
      if (disposed) return;
      if (!HlsJs.isSupported()) {
        if (video.canPlayType("application/vnd.apple.mpegurl")) video.src = src;
        else onFatal();
        return;
      }
      player = new HlsJs({ capLevelToPlayerSize: true });
      instance.current = player;
      const hls = player;
      hls.on(HlsJs.Events.MANIFEST_PARSED, () => {
        setLevels(hls.levels.map((item, id) => ({ id, label: item.height ? `${item.height}p` : `Level ${id + 1}` })));
      });
      hls.on(HlsJs.Events.AUDIO_TRACKS_UPDATED, (_, data) => {
        setAudioTracks(data.audioTracks.map((item, id) => ({ id, label: item.name || item.lang || `Audio ${id + 1}` })));
        setAudio(hls.audioTrack);
      });
      hls.on(HlsJs.Events.AUDIO_TRACK_SWITCHED, (_, data) => setAudio(data.id));
      hls.on(HlsJs.Events.SUBTITLE_TRACKS_UPDATED, (_, data) => {
        setSubtitleTracks(data.subtitleTracks.map((item, id) => ({ id, label: item.name || item.lang || `Subtitle ${id + 1}` })));
        setSubtitle(hls.subtitleTrack);
      });
      hls.on(HlsJs.Events.SUBTITLE_TRACK_SWITCH, (_, data) => setSubtitle(data.id));
      hls.on(HlsJs.Events.ERROR, (_, data) => {
        if (!data.fatal || disposed) return;
        if (data.type === HlsJs.ErrorTypes.NETWORK_ERROR && !retriedNetwork) {
          retriedNetwork = true;
          hls.startLoad();
        } else if (data.type === HlsJs.ErrorTypes.MEDIA_ERROR && !recoveredMedia) {
          recoveredMedia = true;
          hls.recoverMediaError();
        } else {
          onFatal();
          hls.destroy();
          instance.current = null;
          player = null;
        }
      });
      hls.loadSource(src);
      hls.attachMedia(video);
    }).catch(() => { if (!disposed) onFatal(); });

    return () => {
      disposed = true;
      player?.destroy();
      instance.current = null;
      video.removeAttribute("src");
      video.load();
    };
  }, [videoRef, src, retry, onFatal]);

  return {
    levels, audioTracks, subtitleTracks, level, audio, subtitle,
    selectLevel: (id: number) => { if (instance.current) instance.current.currentLevel = id; setLevel(id); },
    selectAudio: (id: number) => { if (instance.current) instance.current.audioTrack = id; setAudio(id); },
    selectSubtitle: (id: number) => {
      if (instance.current) {
        instance.current.subtitleTrack = id;
        instance.current.subtitleDisplay = id >= 0;
      }
      setSubtitle(id);
    },
  };
}
