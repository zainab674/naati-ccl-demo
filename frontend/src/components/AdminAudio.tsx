"use client";

import Hls from "hls.js";
import { Pause, Play } from "lucide-react";
import { useEffect, useRef, useState } from "react";

/** Play/pause for staff checking a processed (encrypted HLS) audio file: src is the playlist URL of an admin route. */
export default function AdminAudio({ src, label = "Play" }: { src: string; label?: string }) {
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const hlsRef = useRef<Hls | null>(null);
  const [playing, setPlaying] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => () => { hlsRef.current?.destroy(); audioRef.current?.pause(); }, []);

  const toggle = () => {
    setError("");
    let audio = audioRef.current;
    if (audio && !audio.paused) { audio.pause(); return; }
    if (!audio) {
      audio = new Audio();
      audioRef.current = audio;
      audio.onplay = () => setPlaying(true);
      audio.onpause = audio.onended = () => setPlaying(false);
      if (Hls.isSupported()) {
        const hls = new Hls();
        hlsRef.current = hls;
        hls.on(Hls.Events.ERROR, (_e, data) => { if (data.fatal) { setError("Could not play this audio."); setPlaying(false); } });
        hls.loadSource(src);
        hls.attachMedia(audio);
      } else {
        audio.src = src;  // Safari plays HLS natively
      }
    }
    audio.play().catch(() => setError("Could not play this audio."));
  };

  return (
    <span className="inline-flex items-center gap-1.5">
      <button type="button" onClick={toggle} className="inline-flex items-center gap-1 text-brand-600 hover:underline">
        {playing ? <Pause className="size-3" /> : <Play className="size-3" />} {playing ? "Pause" : label}
      </button>
      {error && <span className="text-rose-700">{error}</span>}
    </span>
  );
}
