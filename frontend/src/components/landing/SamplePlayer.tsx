"use client";

import { Pause, Play } from "lucide-react";
import { useEffect, useRef, useState } from "react";

/**
 * Plays the real example clip from the test player's equipment check (a spoken sentence, then the chime) over its own
 * waveform. The waveform picture is used as a mask, so it takes the brand colour; the played part fills in from the left.
 */
const MASK = "url(/exam/example-waveform.png)";
const mask = { maskImage: MASK, WebkitMaskImage: MASK, maskSize: "100% 165%", WebkitMaskSize: "100% 165%", maskPosition: "center", WebkitMaskPosition: "center" } as const;

export function SamplePlayer() {
  const audio = useRef<HTMLAudioElement>(null);
  const played = useRef<HTMLDivElement>(null);
  const [playing, setPlaying] = useState(false);
  const [failed, setFailed] = useState(false);

  // The fill follows the audio directly through the DOM, without re-rendering on every frame.
  useEffect(() => {
    if (!playing) return;
    let frame = 0;
    const tick = () => {
      const a = audio.current;
      if (a && played.current && a.duration) {
        played.current.style.clipPath = `inset(0 ${100 - (a.currentTime / a.duration) * 100}% 0 0)`;
      }
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [playing]);

  const toggle = () => {
    const a = audio.current;
    if (!a) return;
    if (!a.paused) { a.pause(); return; }
    setFailed(false);
    a.play().catch(() => setFailed(true));
  };

  return (
    <div>
      <div className="flex items-center gap-4 rounded-2xl bg-white p-4 ring-1 ring-slate-200 sm:gap-6 sm:p-6">
        <button type="button" onClick={toggle} aria-label={playing ? "Pause the example segment" : "Play the example segment"}
          className="flex size-14 shrink-0 items-center justify-center rounded-full bg-brand-600 text-white transition hover:bg-brand-700 focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-brand-600 active:scale-95 sm:size-16">
          {playing ? <Pause className="size-6 fill-current" /> : <Play className="ml-1 size-6 fill-current" />}
        </button>
        <div aria-hidden className="relative h-20 min-w-0 flex-1 sm:h-28">
          <div className="absolute inset-0 bg-slate-300" style={mask} />
          <div ref={played} className="absolute inset-0 bg-brand-600" style={{ ...mask, clipPath: "inset(0 100% 0 0)" }} />
        </div>
      </div>
      {failed && <p role="alert" className="mt-3 text-sm text-brand-700">The clip could not be played. Please check your connection and try again.</p>}
      <audio ref={audio} src="/exam/example-segment.mp3" preload="none"
        onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)} onEnded={() => setPlaying(false)} />
    </div>
  );
}
