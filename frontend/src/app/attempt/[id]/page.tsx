"use client";

/**
 * The test player. Mirrors the NAATI CCL online test: Information 1, Information 2 (an example segment that checks
 * speakers, microphone and camera), one page per segment, then a summary. On a segment page the student clicks
 * Start, hears the segment, speaks after the chime and clicks Finish attempt. Clicking Start again repeats the
 * segment (limited per dialogue); only the last attempt's recording is kept and scored.
 */
import Hls from "hls.js";
import { AlertTriangle, CheckCircle2, Loader2, Lock, MicOff } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { Fragment, type ReactNode, type RefObject, useCallback, useEffect, useRef, useState } from "react";

import {
  ExamFrame, ExamHeading, ExamLoading, ExamModal, ExamPill, ExamTextBtn, FinishButton, type FooterCell, hhmmss, InlineBtn, InlineFinish,
  InlineNext, KeyboardHint, MicWave, mmss, NextSegIcon, PlayIcon, PrevSegIcon, Rich, RoundBtn, RowIcon, SourceWave, StartButton, StopIcon,
  type WavePart, WebcamBox, XC,
} from "@/components/exam";
import { JobTicker } from "@/components/JobTicker";
import { CONTACT_URL } from "@/components/public";
import { BrandName } from "@/components/Theme";
import { Card, ErrorNote } from "@/components/ui";
import { api, ApiError, type User } from "@/lib/api";
import { ChunkUploader, pickMime, playTestSound } from "@/lib/recorder";

type Seg = {
  segment_attempt_id: string; number: number; direction: string; source_language: string; target_language: string;
  speaker_role: string; attempts: number; record_count: number; answered: boolean; skipped: boolean; has_waveform: boolean;
  duration_seconds: number | null;
  // The dialogue's introduction, on its first segment only: played and drawn in front of the segment as one recording.
  intro: { duration_seconds: number; has_waveform: boolean } | null;
};
type Dlg = {
  dialogue_attempt_id: string; position: number; title: string; description: string; instructions: string;
  topic: string | null; lote: string; repeats_used: number; segments: Seg[];
};
type State = {
  id: string; kind: "mock" | "practice"; title: string; status: string; step: string;
  current: { dialogue_attempt_id: string; segment_attempt_id: string } | null;
  elapsed_seconds: number;
  config: {
    show_timer: boolean; time_limit_minutes: number;
    max_repeats_per_dialogue: number | null; free_repeats_per_dialogue: number; repeat_penalty: number;
    response_window_seconds: number | null; safety_stop_seconds: number; chime_seconds: number; chime_gap_seconds: number; intro_gap_seconds: number;
    camera: { preview?: boolean; required?: boolean; example_record_seconds?: number | null };
    information_1: string; information_1_practice: string; information_2: string; max_upload_mb: number;
  };
  dialogues: Dlg[];
};
type Page = { kind: "info1" } | { kind: "info2" } | { kind: "segment"; d: number; s: number } | { kind: "summary" };
type Phase = "idle" | "loading" | "playing" | "recording" | "uploading";

const WAVE_SECONDS = 45; // how much of a recording the live trace shows at once; longer answers scroll
const SAMPLE_MS = 50; // one mic-level sample every 50 ms for the live trace
const BRAND = "var(--color-brand-600)";
// Example segment on the equipment check: spoken sentence + chime (built by backend/scripts/make_example_segment.py).
const EXAMPLE_AUDIO = "/exam/example-segment.mp3";
const EXAMPLE_WAVEFORM = "/exam/example-waveform.png";
const CHIME_WAVEFORM = "/exam/chime-waveform.svg";  // the two tones of the chime, taller than to scale so it can be seen

/** Shown whenever the camera is off or unavailable (client, 2026-12-16). */
const CAMERA_OPTIONAL = "You can continue without a camera. In the real NAATI CCL test a camera may be required, so check it works before your test day.";

/** Why the camera could not start, in words a student can act on. */
function cameraProblem(e: unknown): string {
  const err = e as DOMException;
  if (err?.name === "NotReadableError" || err?.name === "TrackStartError" || err?.name === "AbortError") {
    return "The camera is being used by another app or tab (for example Zoom, Teams or the Camera app). Close it, then try again.";
  }
  if (err?.name === "NotFoundError" || err?.name === "DevicesNotFoundError") return "No camera was found on this device.";
  if (err?.name === "NotAllowedError" && /system/i.test(err.message || "")) {
    return "Your computer is blocking the camera. In Windows: Settings > Privacy & security > Camera, turn on camera access for apps and desktop apps.";
  }
  if (err?.name === "NotAllowedError") return "The camera is blocked for this site. Allow it from the lock icon in the address bar.";
  return "The camera could not start. Try again.";
}
/** Remembers on this device that the student turned the camera off, so resuming a test does not turn it back on. */
const CAMERA_OFF_KEY = "ccl-camera-off";
const cameraLeftOff = () => { try { return localStorage.getItem(CAMERA_OFF_KEY) === "1"; } catch { return false; } };
const rememberCamera = (off: boolean) => {
  try { if (off) localStorage.setItem(CAMERA_OFF_KEY, "1"); else localStorage.removeItem(CAMERA_OFF_KEY); } catch { /* storage blocked: only this sitting remembers */ }
};
/** How often the time spent is saved, so the timer goes on from there after a break. */
const CLOCK_SAVE_MS = 30_000;
const nowMs = () => Date.now();

function buildPages(st: State): Page[] {
  const segs: Page[] = st.dialogues.flatMap((d, di) => d.segments.map((_, si) => ({ kind: "segment" as const, d: di, s: si })));
  return [{ kind: "info1" }, { kind: "info2" }, ...segs, { kind: "summary" }];
}

export default function Player() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [st, setSt] = useState<State | null>(null);
  const [me, setMe] = useState<User | null>(null);
  const [idx, setIdx] = useState(0);
  const [submitted, setSubmitted] = useState(false);
  const [phase, setPhase] = useState<Phase>("idle");
  const [error, setError] = useState("");
  const [fatal, setFatal] = useState("");
  const [help, setHelp] = useState(false);
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState(0);         // source playback 0..1
  const [elapsed, setElapsed] = useState(0);           // seconds recorded
  const [tick, setTick] = useState(0);                 // redraws the mic trace
  const [stream, setStream] = useState<MediaStream | null>(null);
  const [deviceError, setDeviceError] = useState("");
  const [cameraIssue, setCameraIssue] = useState("");  // why the camera is off, in plain words
  const cameraOffByUser = useRef(false);  // the student switched the camera off: do not turn it back on by itself
  // Camera and microphone permission prompt: shown on the equipment check until the browser has granted access.
  const [devicePrompt, setDevicePrompt] = useState<null | "ask" | "denied" | "nodevice">(null);
  const [asking, setAsking] = useState(false);
  // Information 2 example segment
  const [example, setExample] = useState<{ attempts: number; blob: Blob | null; heard: boolean; playing: boolean }>({ attempts: 0, blob: null, heard: false, playing: false });
  const [exampleSeconds, setExampleSeconds] = useState(0);  // length of the example clip, once known
  const exampleAudio = useRef<HTMLAudioElement | null>(null);
  const [volume, setVolume] = useState(1);
  const [clock, setClock] = useState<number | null>(null);  // seconds spent in the player, from the server at load, then ticking here
  const clockRef = useRef<number | null>(null);
  const [repeatAsk, setRepeatAsk] = useState(false);       // "Repeat this segment?" popup
  const [endAsk, setEndAsk] = useState(false);             // "End of dialogue" popup (Finish)
  const [exitAsk, setExitAsk] = useState(false);           // "Exit the test?" popup
  const [visited, setVisited] = useState<Set<number>>(new Set());  // pages opened in this sitting

  const audioRef = useRef<HTMLAudioElement>(null);
  const hlsRef = useRef<Hls | null>(null);
  // Segment 1 of a dialogue with an introduction: the intro plays first, then this segment URL.
  const afterIntro = useRef<string | null>(null);
  const introGapRef = useRef<ReturnType<typeof setInterval> | null>(null);  // running during the pause between the two
  const streamRef = useRef<MediaStream | null>(null);
  const recRef = useRef<MediaRecorder | null>(null);
  const uploaderRef = useRef<ChunkUploader | null>(null);
  const timingRef = useRef<Record<string, number>>({});
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const meterRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const ctxRef = useRef<AudioContext | null>(null);
  const samplesRef = useRef<number[]>([]);
  const phaseRef = useRef<Phase>("idle");
  const navSeq = useRef(0);                                  // bumped when the student leaves a page mid-attempt
  const pendingNav = useRef<(() => void) | null>(null);      // where to go once the recording being saved is saved
  const exampleClip = useRef<HTMLAudioElement | null>(null);
  useEffect(() => { phaseRef.current = phase; }, [phase]);

  useEffect(() => { if (audioRef.current) audioRef.current.volume = volume; }, [volume]);
  useEffect(() => {
    const t = setInterval(() => setClock((c) => (c === null ? c : c + 1)), 1000);
    return () => clearInterval(t);
  }, []);
  useEffect(() => { clockRef.current = clock; }, [clock]);
  /** Save the time spent so far. keepalive: also when the page is being closed. */
  const saveClock = useCallback(() => {
    if (clockRef.current === null) return;
    api(`/attempts/${id}/clock`, { method: "POST", json: { elapsed_seconds: clockRef.current }, keepalive: true }).catch(() => {});
  }, [id]);
  const running = st?.status === "In Progress" && !submitted;
  useEffect(() => {
    if (!running) return;
    const t = setInterval(saveClock, CLOCK_SAVE_MS);
    window.addEventListener("pagehide", saveClock);
    return () => { clearInterval(t); window.removeEventListener("pagehide", saveClock); };
  }, [running, saveClock]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.code !== "Space" || e.repeat) return;
      const t = e.target as HTMLElement;
      if (t.closest("input, textarea, select, [contenteditable], [role=dialog]")) return;
      const btn = document.querySelector<HTMLButtonElement>("[data-space]:not(:disabled)");
      if (!btn) return;
      e.preventDefault();
      btn.click();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const loadState = useCallback(async () => {
    const s = await api<State>(`/attempts/${id}/state`);
    setSt(s);
    return s;
  }, [id]);

  // ---------------------------------------------------------------- boot / resume
  useEffect(() => {
    api<User>("/me").then(setMe).catch(() => {});
    api<State>(`/attempts/${id}/state`).then((s) => {
      setSt(s);
      setClock(s.elapsed_seconds ?? 0);
      if (s.status === "Abandoned") { router.replace("/mock-tests"); return; }  // an old link to a practice since started over
      if (s.status !== "In Progress") { setSubmitted(true); return; }
      // After a reload the equipment check runs again (the browser asks for the microphone again).
      setIdx(s.step === "info1" ? 0 : 1);
      if (s.step !== "info1") api(`/attempts/${id}/integrity`, { method: "POST", json: { type: "reload", detail: s.step } }).catch(() => {});
    }).catch((e) => {
      // Not this account's test (e.g. an old link kept by the sign-in page after switching accounts): go to the dashboard.
      if (e instanceof ApiError && e.status === 404) router.replace("/dashboard");
      else setFatal(e.message);
    });
    return () => {
      hlsRef.current?.destroy();
      streamRef.current?.getTracks().forEach((t) => t.stop());
      if (introGapRef.current) clearInterval(introGapRef.current);
      if (timerRef.current) clearInterval(timerRef.current);
      if (meterRef.current) clearInterval(meterRef.current);
      ctxRef.current?.close().catch(() => {});
    };
  }, [id, router]);

  useEffect(() => {
    const onVis = () => {
      if (document.hidden && ["playing", "recording"].includes(phaseRef.current)) {
        api(`/attempts/${id}/integrity`, { method: "POST", json: { type: "tab_blur" } }).catch(() => {});
      }
    };
    const onLeave = (e: BeforeUnloadEvent) => { if (["playing", "recording", "uploading"].includes(phaseRef.current)) e.preventDefault(); };
    document.addEventListener("visibilitychange", onVis);
    window.addEventListener("beforeunload", onLeave);
    return () => { document.removeEventListener("visibilitychange", onVis); window.removeEventListener("beforeunload", onLeave); };
  }, [id]);

  const pages = st ? buildPages(st) : [];
  const page = pages[idx];
  const cur = st && page?.kind === "segment" ? st.dialogues[page.d].segments[page.s] : null;
  const curDlg = st && page?.kind === "segment" ? st.dialogues[page.d] : null;
  // How much of the source timeline the introduction takes (0 when the segment has none).
  const introSeconds = cur?.intro?.duration_seconds ?? 0;
  const introGap = introSeconds > 0 ? st?.config.intro_gap_seconds ?? 0 : 0;  // the pause after "The dialogue starts now"
  const segmentSeconds = cur?.duration_seconds ?? 0;
  const sourceSeconds = introSeconds + introGap + segmentSeconds;
  const introShare = segmentSeconds ? introSeconds / sourceSeconds : 0;
  const segmentStart = segmentSeconds ? (introSeconds + introGap) / sourceSeconds : 0;
  // The segment's audio ends with a short silence and the chime, which its waveform image (drawn from the speech) lacks.
  const chimeSeconds = st?.config.chime_seconds ?? 0;
  const chimeGap = st?.config.chime_gap_seconds ?? 0;
  const speechSeconds = segmentSeconds - chimeGap - chimeSeconds;

  const goTo = (i: number) => {
    if (!st || i < 0 || i >= pages.length) return;
    setIdx(i);
    setVisited((v) => new Set(v).add(i));
    setError("");
    setProgress(0);
    samplesRef.current = [];
    setTick((t) => t + 1);
    const p = pages[i];
    api(`/attempts/${id}/step`, { method: "POST", json: { step: p.kind, elapsed_seconds: clock ?? undefined } }).catch(() => {});
  };

  // ---------------------------------------------------------------- devices: microphone (+ camera preview)
  const getDevices = async () => {
    if (streamRef.current) return streamRef.current;
    if (cameraLeftOff() && !st?.config.camera?.required) cameraOffByUser.current = true;
    const wantCamera = st?.config.camera?.preview !== false && !cameraOffByUser.current;
    let s: MediaStream;
    try {
      s = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true }, video: wantCamera });
      setCameraIssue(cameraOffByUser.current ? `You turned the camera off. ${CAMERA_OPTIONAL}` : "");
    } catch (e) {
      if (!wantCamera) throw e;
      setCameraIssue(cameraProblem(e));
      // No camera (or camera refused): carry on with the microphone only, unless the camera is required.
      s = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
      if (st?.config.camera?.required) setDeviceError("A camera is required for this test. Allow the camera and reload.");
      else setCameraIssue((x) => `${x} ${CAMERA_OPTIONAL}`);
      api(`/attempts/${id}/integrity`, { method: "POST", json: { type: "camera_unavailable", detail: (e as DOMException)?.name } }).catch(() => {});
    }
    streamRef.current = s;
    setStream(s);
    return s;
  };

  /** Ask the browser for camera + microphone (the browser shows its own permission request). */
  const requestDevices = async () => {
    setAsking(true);
    try {
      await getDevices();
      setDevicePrompt(null);
    } catch (e) {
      const name = (e as DOMException)?.name;
      setDevicePrompt(name === "NotFoundError" || name === "OverconstrainedError" ? "nodevice" : "denied");
      api(`/attempts/${id}/integrity`, { method: "POST", json: { type: "mic_denied", detail: name } }).catch(() => {});
    } finally {
      setAsking(false);
    }
  };

  const needsDevices = page?.kind === "info2" || page?.kind === "segment";
  useEffect(() => {
    if (!needsDevices || streamRef.current || submitted) return;
    let cancelled = false;
    (async () => {
      let state: "granted" | "denied" | "prompt" = "prompt";
      try {
        // Only the microphone decides: a blocked or missing camera never stops the test (getDevices carries on
        // without it and the camera box says so), unless ccl.yaml camera.required is set.
        const names = (st?.config.camera?.required ? ["microphone", "camera"] : ["microphone"]) as PermissionName[];
        const results = await Promise.all(names.map((n) => navigator.permissions.query({ name: n })));
        state = results.some((r) => r.state === "denied") ? "denied" : results.every((r) => r.state === "granted") ? "granted" : "prompt";
      } catch { /* Permissions API not available for camera/mic in this browser: just ask */ }
      if (cancelled) return;
      if (state === "denied") setDevicePrompt("denied");
      else requestDevices();  // granted: on at once; otherwise the browser shows its own permission prompt
    })();
    return () => { cancelled = true; };
  }, [needsDevices, submitted]); // eslint-disable-line react-hooks/exhaustive-deps

  /** After the student changes the browser's camera / microphone setting (or comes back to the tab), turn the camera
   * and microphone on straight away, without a reload. Never while the segment is playing or being recorded. */
  const refreshDevices = async (manual = false) => {
    if ((!needsDevices && !manual) || submitted || phaseRef.current !== "idle") return;
    if (manual) { cameraOffByUser.current = false; rememberCamera(false); }
    else if (cameraOffByUser.current && streamRef.current) return;
    const current = streamRef.current;
    if (!current) { await requestDevices(); return; }
    const wantCamera = st?.config.camera?.preview !== false;
    if (!wantCamera || current.getVideoTracks().some((t) => t.readyState === "live")) return;
    try {
      // Free the old tracks first: some cameras/drivers refuse a second open while the microphone stream is held.
      current.getTracks().forEach((t) => t.stop());
      let s: MediaStream;
      try {
        s = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true }, video: true });
        setCameraIssue("");
      } catch (e) {
        if (manual) setCameraIssue(st?.config.camera?.required ? cameraProblem(e) : `${cameraProblem(e)} ${CAMERA_OPTIONAL}`);
        s = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
      }
      streamRef.current = s;
      setStream(s);
      setDeviceError("");
      setDevicePrompt(null);
    } catch { /* microphone lost too: the next Start asks again */ }
  };

  /** Camera off, microphone untouched (safe while recording). */
  const turnCameraOff = () => {
    const current = streamRef.current;
    if (!current) return;
    cameraOffByUser.current = true;
    rememberCamera(true);
    current.getVideoTracks().forEach((t) => t.stop());
    const audioOnly = new MediaStream(current.getAudioTracks());
    streamRef.current = audioOnly;
    setStream(audioOnly);
    setCameraIssue(`You turned the camera off. ${CAMERA_OPTIONAL}`);
  };

  useEffect(() => {
    if (!needsDevices || submitted) return;
    const statuses: PermissionStatus[] = [];
    const onChange = () => { refreshDevices(); };
    (async () => {
      try {
        for (const name of ["camera", "microphone"] as PermissionName[]) {
          const status = await navigator.permissions.query({ name });
          status.addEventListener("change", onChange);
          statuses.push(status);
        }
      } catch { /* no Permissions API for camera/mic here: the focus check below still works */ }
    })();
    const onFocus = () => { if (!document.hidden) refreshDevices(); };
    window.addEventListener("focus", onFocus);
    document.addEventListener("visibilitychange", onFocus);
    return () => {
      statuses.forEach((status) => status.removeEventListener("change", onChange));
      window.removeEventListener("focus", onFocus);
      document.removeEventListener("visibilitychange", onFocus);
    };
  }, [needsDevices, submitted]); // eslint-disable-line react-hooks/exhaustive-deps

  const startMeter = (s: MediaStream, onLevel?: (l: number) => void) => {
    ctxRef.current?.close().catch(() => {});
    const ctx = new AudioContext();
    ctxRef.current = ctx;
    const an = ctx.createAnalyser();
    an.fftSize = 1024;
    ctx.createMediaStreamSource(new MediaStream(s.getAudioTracks())).connect(an);
    const buf = new Uint8Array(an.fftSize);
    samplesRef.current = [];
    if (meterRef.current) clearInterval(meterRef.current);
    meterRef.current = setInterval(() => {
      an.getByteTimeDomainData(buf);
      let peak = 0;
      for (const v of buf) peak = Math.max(peak, Math.abs(v - 128));
      const l = Math.min(1, peak / 64);
      samplesRef.current.push(l);
      onLevel?.(l);
      setTick((t) => t + 1);
    }, SAMPLE_MS);
  };
  const stopMeter = () => { if (meterRef.current) clearInterval(meterRef.current); meterRef.current = null; };

  const startTimer = (limit: number, onLimit: () => void) => {
    setElapsed(0);
    if (timerRef.current) clearInterval(timerRef.current);
    timerRef.current = setInterval(() => {
      setElapsed((x) => {
        if (x + 1 >= limit) { onLimit(); return limit; }
        return x + 1;
      });
    }, 1000);
  };
  const stopTimer = () => { if (timerRef.current) clearInterval(timerRef.current); timerRef.current = null; };

  // ---------------------------------------------------------------- Information 2: example segment
  const exampleStart = async () => {
    setError("");
    let s: MediaStream;
    try { s = await getDevices(); } catch {
      await requestDevices();
      return;
    }
    setExample((e) => ({ ...e, attempts: e.attempts + 1, blob: null }));
    setPhase("playing");
    setProgress(0);
    const seq = navSeq.current;
    await playExample();
    if (seq !== navSeq.current) return;  // the student moved on while the example played
    setProgress(1);
    const mime = pickMime();
    const rec = new MediaRecorder(new MediaStream(s.getAudioTracks()), mime ? { mimeType: mime } : undefined);
    recRef.current = rec;
    const chunks: Blob[] = [];
    rec.ondataavailable = (e) => chunks.push(e.data);
    rec.onstop = () => {
      stopMeter();
      stopTimer();
      setExample((e) => ({ ...e, blob: new Blob(chunks, { type: rec.mimeType }) }));
      setPhase("idle");
    };
    rec.start();
    startMeter(s);
    setPhase("recording");
    startTimer(st?.config.camera?.example_record_seconds ?? st?.config.safety_stop_seconds ?? 600, () => rec.state !== "inactive" && rec.stop());
  };

  /** The spoken example clip (ends with the chime), with the playhead moving across its waveform. Falls back to a
   * short test tone if the clip cannot play. */
  useEffect(() => {
    const a = new Audio(EXAMPLE_AUDIO);
    a.preload = "metadata";
    a.onloadedmetadata = () => setExampleSeconds(a.duration);
    return () => { a.onloadedmetadata = null; };
  }, []);

  const playExample = () => new Promise<void>((resolve) => {
    const a = new Audio(EXAMPLE_AUDIO);
    exampleClip.current = a;
    a.volume = volume;
    a.ontimeupdate = () => setProgress(a.duration ? a.currentTime / a.duration : 0);
    a.onended = () => resolve();
    a.play().catch(() => playTestSound().then(resolve));
  });

  const examplePlay = () => {
    if (!example.blob) return;
    const a = new Audio(URL.createObjectURL(example.blob));
    exampleAudio.current = a;
    setExample((e) => ({ ...e, playing: true }));
    a.onended = () => setExample((e) => ({ ...e, playing: false, heard: true }));
    a.play().catch(() => setExample((e) => ({ ...e, playing: false, heard: true })));
  };

  const exampleStop = () => {
    exampleAudio.current?.pause();
    setExample((e) => ({ ...e, playing: false, heard: true }));
  };

  // ---------------------------------------------------------------- segment attempt: Start -> listen -> chime -> record -> Finish attempt
  const start = async (confirmed = false) => {
    if (!cur || !curDlg || !st) return;
    if (cur.attempts > 0 && !confirmed) { setRepeatAsk(true); return; }
    setRepeatAsk(false);
    setError("");
    try { await getDevices(); } catch { await requestDevices(); return; }
    setPhase("loading");
    const seq = navSeq.current;
    let url: string;
    let introUrl: string | null = null;
    try {
      const r = await api<{ url: string; intro_url: string | null }>(`/attempts/${id}/segments/${cur.segment_attempt_id}/play`, { method: "POST" });
      url = r.url;
      introUrl = r.intro_url ?? null;
    } catch (e) {
      setError((e as Error).message);
      setPhase("idle");
      await loadState();
      return;
    }
    await loadState();
    if (seq !== navSeq.current) return;  // the student moved on before the audio started
    samplesRef.current = [];
    setTick((t) => t + 1);
    afterIntro.current = introUrl ? url : null;
    playAudio(introUrl ?? url);
  };

  /** Play one protected HLS file (the dialogue introduction or the segment) through the hidden audio element. */
  const playAudio = (url: string) => {
    setProgress(afterIntro.current ? 0 : segmentStart);
    const audio = audioRef.current!;
    hlsRef.current?.destroy();
    const failed = (msg: string) => {
      const segment = afterIntro.current;
      afterIntro.current = null;
      // The introduction could not play: go on to the segment (this Start already counted as its first play).
      if (segment && segment !== url) { playAudio(segment); return; }
      setError(msg); setPhase("idle");
    };
    if (Hls.isSupported()) {
      const hls = new Hls({ enableWorker: true });
      audio.volume = volume;
      hlsRef.current = hls;
      hls.on(Hls.Events.MANIFEST_PARSED, () => { audio.play().then(() => setPhase("playing")).catch(() => failed("Your browser blocked the audio. Click Start again.")); });
      hls.on(Hls.Events.ERROR, (_e, data) => {
        if (data.fatal) {
          failed("The audio could not be played. Check your connection and click Start again.");
          api(`/attempts/${id}/integrity`, { method: "POST", json: { type: "audio_error", detail: data.details } }).catch(() => {});
        }
      });
      hls.loadSource(url);
      hls.attachMedia(audio);
    } else if (audio.canPlayType("application/vnd.apple.mpegurl")) {
      audio.src = url;
      audio.play().then(() => setPhase("playing")).catch(() => failed("Click Start again to allow audio."));
    } else {
      failed("This browser cannot play the test audio. Please use a recent Chrome, Edge, Firefox or Safari.");
    }
  };

  const stopIntroGap = () => {
    if (introGapRef.current) clearInterval(introGapRef.current);
    introGapRef.current = null;
  };

  const onEnded = () => {
    if (phaseRef.current !== "playing") return;
    hlsRef.current?.destroy();
    hlsRef.current = null;
    if (afterIntro.current) {  // the introduction finished: now the segment itself
      const next = afterIntro.current;
      afterIntro.current = null;
      const began = nowMs();
      introGapRef.current = setInterval(() => {  // the pause between them, with the playhead moving on through it
        const waited = (nowMs() - began) / 1000;
        if (waited < introGap) { setProgress((introSeconds + waited) / sourceSeconds); return; }
        stopIntroGap();
        playAudio(next);
      }, 50);
      return;
    }
    timingRef.current = { chime_end_ms: nowMs() };  // the chime is the last thing in the segment audio
    startRecording();
  };

  const startRecording = async () => {
    if (!st || !cur) return;
    const s = streamRef.current ?? await getDevices();
    const uploader = new ChunkUploader(`/attempts/${id}/segments/${cur.segment_attempt_id}/recording`);
    uploaderRef.current = uploader;
    const mime = pickMime();
    const rec = new MediaRecorder(new MediaStream(s.getAudioTracks()), mime ? { mimeType: mime } : undefined);
    recRef.current = rec;
    rec.onstart = () => { timingRef.current.record_start_ms = nowMs(); };
    rec.ondataavailable = (e) => uploader.add(e.data);
    rec.onstop = async () => {
      stopMeter();
      stopTimer();
      timingRef.current.record_stop_ms = nowMs();
      await finishUpload(uploader, rec.mimeType || "audio/webm");
    };
    rec.start(3000);  // a chunk every 3 s, uploaded while the student is still speaking
    startMeter(s, (l) => { if (l > 0.18 && !timingRef.current.speech_start_ms) timingRef.current.speech_start_ms = nowMs(); });
    setPhase("recording");
    startTimer(st.config.response_window_seconds ?? st.config.safety_stop_seconds, () => finishAttempt());
  };

  const finishAttempt = () => {
    if (recRef.current && recRef.current.state !== "inactive") recRef.current.stop();
  };

  const finishUpload = async (uploader: ChunkUploader, mime: string) => {
    setPhase("uploading");
    setError("");
    const t = timingRef.current;
    const duration = t.record_start_ms && t.record_stop_ms ? (t.record_stop_ms - t.record_start_ms) / 1000 : null;
    try {
      await uploader.finish(mime, duration, t);
      await loadState();
      setPhase("idle");
      const go = pendingNav.current;
      pendingNav.current = null;
      if (go) { navSeq.current += 1; go(); }
    } catch (e) {
      pendingNav.current = null;  // stay: the student sees Retry saving
      setError(`${(e as Error).message}`);
    }
  };

  /** Next is disabled while the segment plays and while the student answers (client, Round 3); Previous and Exit Test
   * are not. Leaving while the answer is recording saves it first, then moves;
   * leaving while the segment plays stops it (the Start already counted as an attempt). */
  const leave = (go: () => void) => {
    const ph = phaseRef.current;
    if (page?.kind === "segment" && ph === "recording") { pendingNav.current = go; finishAttempt(); return; }
    if (page?.kind === "segment" && ph === "uploading" && !error) { pendingNav.current = go; return; }
    navSeq.current += 1;
    pendingNav.current = null;
    audioRef.current?.pause();
    hlsRef.current?.destroy();
    hlsRef.current = null;
    afterIntro.current = null;
    stopIntroGap();
    exampleClip.current?.pause();
    exampleClip.current = null;
    if (recRef.current && recRef.current.state !== "inactive") { recRef.current.onstop = null; recRef.current.stop(); }
    stopMeter();
    stopTimer();
    setPhase("idle");
    go();
  };

  const exitTest = () => {
    setExitAsk(false);
    saveClock();
    leave(() => {
      streamRef.current?.getTracks().forEach((t) => t.stop());
      router.push(st?.kind === "mock" ? "/mock-tests" : "/dialogues");
    });
  };

  const retryUpload = () => { if (uploaderRef.current) finishUpload(uploaderRef.current, recRef.current?.mimeType || "audio/webm"); };

  const submit = async () => {
    setBusy(true);
    try {
      await api(`/attempts/${id}/submit`, { method: "POST" });
      streamRef.current?.getTracks().forEach((t) => t.stop());
      setSubmitted(true);
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) setSubmitted(true); else setError((e as Error).message);
    }
    setBusy(false);
  };

  // ---------------------------------------------------------------- render
  if (fatal) return <div className="mx-auto max-w-lg p-8"><ErrorNote>{fatal}</ErrorNote></div>;
  if (!st) return <ExamLoading />;

  if (submitted) {
    return (
      <div className="exam flex min-h-screen items-center justify-center bg-[#f6f7f7] p-4" style={{ color: "#282c2e" }}>
        <JobTicker />
        <Card className="max-w-lg p-10 text-center">
          <CheckCircle2 className="mx-auto size-10" style={{ color: BRAND }} />
          <h1 className="mt-4 text-xl font-semibold">Submitted</h1>
          <p className="mt-2 text-sm text-slate-600">{st.status !== "In Progress"
            ? "You have already submitted this test. Open your results to see your score, or how far the scoring has got."
            : "We are transcribing and scoring your answers. This usually takes a few minutes; we will email you when your results are ready."}</p>
          <div className="mt-6 flex justify-center gap-3">
            <Link href={`/results/${id}`} className="inline-flex h-10 items-center rounded-[20px] px-6 text-[13px] font-semibold text-white" style={{ background: BRAND }}>View results</Link>
            <Link href="/dashboard" className="inline-flex h-10 items-center rounded-[20px] px-6 text-[13px] font-semibold text-slate-600 hover:bg-slate-100">Dashboard</Link>
          </div>
        </Card>
      </div>
    );
  }

  const allSegs = st.dialogues.flatMap((d) => d.segments);
  const unanswered = allSegs.filter((s) => !s.answered).length;
  const maxRepeats = st.config.max_repeats_per_dialogue;  // null: no limit
  const freeRepeats = st.config.free_repeats_per_dialogue ?? 0;
  const repeatPenalty = st.config.repeat_penalty ?? 0;
  const canRepeat = !!curDlg && (maxRepeats === null || curDlg.repeats_used < maxRepeats);
  const marks = `${repeatPenalty} mark${repeatPenalty === 1 ? "" : "s"}`;
  // Listening, answering or saving the answer. If saving failed the student may move on (or press Retry saving).
  const nextLocked = phase === "loading" || phase === "playing" || phase === "recording" || (phase === "uploading" && !error);
  const canStart = !!cur && !cur.skipped && phase === "idle" && (cur.attempts === 0 || canRepeat);
  const exampleLimit = st.config.camera?.example_record_seconds;  // the same, on the example segment
  const answerLimit = st.config.response_window_seconds;  // null: no time limit on an answer
  const limit = (st.config.time_limit_minutes ?? 0) * 60;
  const timer = clock === null ? "--:--:--" : limit > 0 && clock > limit ? `+${hhmmss(clock - limit)}` : hhmmss(limit > 0 ? limit - clock : clock);  // "+": over the time limit

  const cells: FooterCell[] = pages.map((_, i) => ({ state: i === idx ? "current" : i < idx || visited.has(i) ? "done" : "todo" }));
  // Page headings as the client asked (2026-12-16): Information 1, Information 2, Segment 1..n, End of Dialogue.
  const pageLabel = (p: Page, i: number) => p.kind === "info1" ? "Information 1" : p.kind === "info2" ? "Information 2"
    : p.kind === "summary" ? (st.kind === "mock" ? "End of Test" : "End of Dialogue")
    // The segment's own number, as on the results page (it restarts in each dialogue of a mock test).
    // NAATI shows just "Segment N"; in a two-dialogue mock the breadcrumb and the end-of-test list name the dialogue.
    : `Segment ${st.dialogues[p.d]?.segments[p.s]?.number ?? i - 1}`;
  const title = pageLabel(page, idx);
  const multi = st.dialogues.length > 1;
  const section = multi && page.kind === "segment" ? `Dialogue ${page.d + 1}` : "Dialogue";
  const repeatRule = maxRepeats === 0 ? "Segments cannot be repeated in this test."
    : `You may repeat segments ${maxRepeats === null ? "as often as you like" : `up to ${maxRepeats} times per dialogue`}. `
      + (repeatPenalty === 0 ? "Repeats carry no penalty."
        : `${freeRepeats === 0 ? "Every repeat" : `The first ${freeRepeats === 1 ? "repeat" : `${freeRepeats} repeats`} in each dialogue ${freeRepeats === 1 ? "is" : "are"} free; every further repeat`} costs ${marks}.`);
  const repeatShort = repeatPenalty === 0 ? "No penalty"
    : freeRepeats === 0 ? `${marks} each` : `${freeRepeats === 1 ? "One" : freeRepeats} free per dialogue, then ${marks} each`;
  // From the example segment, go to the first unanswered segment (the start, or where a resumed test left off).
  const next = () => {
    if (page.kind !== "info2") return goTo(idx + 1);
    const at = st.current ? pages.findIndex((p) => p.kind === "segment" && st.dialogues[p.d].segments[p.s].segment_attempt_id === st.current!.segment_attempt_id) : -1;
    goTo(at >= 0 ? at : pages.length - 1);
  };
  const rowStatus = (p: Page, i: number) => {
    if (p.kind !== "segment") return "--";
    const s = st.dialogues[p.d].segments[p.s];
    return s.answered ? "Answered" : visited.has(i) || s.attempts > 0 ? "Opened, but not answered" : "Not answered";
  };

  return (
    <>
      {/* Hidden, control-less audio element: no seek bar, no download menu. */}
      <audio ref={audioRef} onEnded={onEnded} controls={false} controlsList="nodownload noplaybackrate" className="hidden"
        onTimeUpdate={(e) => {
          if (introGapRef.current) return;  // between the introduction and the segment
          const part = e.currentTarget.duration ? e.currentTarget.currentTime / e.currentTarget.duration : 0;
          setProgress(afterIntro.current ? part * introShare : segmentStart + part * (1 - segmentStart));
        }} />
      <ExamFrame user={me ? { name: me.name, email: me.email } : null} upgrade={!!me && me.role === "student" && !me.has_active_plan && phase === "idle"} crumb={st.title} section={section} pageNo={idx + 1} pageCount={pages.length}
        timer={st.config.show_timer ? timer : undefined} title={title} onHelp={() => setHelp(true)} cells={cells}
        onPrev={idx > 0 ? () => leave(() => goTo(idx - 1)) : undefined}
        onNext={page.kind !== "summary" ? () => leave(next) : undefined} nextDisabled={nextLocked}
        onExit={() => setExitAsk(true)}
        finish={page.kind === "summary" ? { onClick: () => setEndAsk(true) } : undefined}
        overlay={<>

      {/* Finish: the list of pages with their status, as in the online test. OK submits. */}
      <ExamModal open={endAsk} onClose={() => setEndAsk(false)}
        title={(
          <div className="flex items-center gap-8 border-b border-[var(--x-border)] px-8 py-6">
            <div className="relative flex size-20 shrink-0 items-center justify-center">
              {unanswered > 0
                ? <AlertTriangle className="size-9 fill-[#f5a623] text-white" strokeWidth={1.5} />
                : <CheckCircle2 className="size-9" style={{ color: XC.accent }} />}
              {["left-1 top-1", "right-2 top-2", "left-0 bottom-3", "right-1 bottom-4"].map((pos) => <span key={pos} className={`absolute ${pos} size-1 rounded-full bg-[#f5a623]`} />)}
            </div>
            <div>
              <h2 className="text-[22px] font-light">{st.kind === "mock" ? "End of test" : "End of dialogue"}</h2>
              <p className="text-[13px]" style={{ color: XC.muted }}>{unanswered > 0 ? <>You have <b style={{ color: XC.text }}>{unanswered}</b> unanswered segment(s).</> : "All segments are answered."}</p>
            </div>
          </div>
        )}
        actions={<><ExamTextBtn onClick={() => setEndAsk(false)}>Cancel</ExamTextBtn><ExamPill onClick={submit} disabled={busy}>{busy ? "Submitting…" : "OK"}</ExamPill></>}>
        <div className="-my-2 max-h-[260px] overflow-y-auto">
          {pages.slice(0, -1).map((p, i) => (
            <Fragment key={i}>
            {multi && p.kind === "segment" && p.s === 0 && (
              <div className="border-b border-[var(--x-border)] px-9 pb-1.5 pt-3 text-[11px] font-semibold uppercase tracking-wide" style={{ color: XC.muted }}>Dialogue {p.d + 1}</div>
            )}
            <button onClick={() => { setEndAsk(false); goTo(i); }}
              className="flex w-full items-center gap-3 border-b border-[var(--x-border)] px-9 py-3 text-left text-[13px] hover:bg-[var(--x-hover)]">
              <RowIcon info={p.kind === "info1"} />
              <span className="flex-1">{pageLabel(p, i)}</span>
              <span className={rowStatus(p, i) === "Answered" ? "font-semibold" : ""} style={{ color: rowStatus(p, i) === "Answered" ? XC.accent : XC.muted }}>{rowStatus(p, i)}</span>
            </button>
            </Fragment>
          ))}
        </div>
        {error && <div className="mt-3"><ErrorNote>{error}</ErrorNote></div>}
      </ExamModal>

      <ExamModal open={exitAsk} onClose={() => setExitAsk(false)} title={st.kind === "mock" ? "Exit the test?" : "Exit the dialogue?"}
        actions={<><ExamTextBtn onClick={() => setExitAsk(false)}>Cancel</ExamTextBtn><ExamPill onClick={exitTest}>Exit Test</ExamPill></>}>
        <p>Your answers so far are saved. You can come back and carry on where you left off at any time.</p>
        <p className="mt-2">Your {st.kind === "mock" ? "test" : "dialogue"} is <b>only scored once you complete it</b>: go to the end and click <b>Finish</b>, then <b>OK</b>.</p>
      </ExamModal>

      {/* Worded as in the online test, with nothing added (client, Round 3); the icon in our brand colour. */}
      <ExamModal open={repeatAsk} onClose={() => setRepeatAsk(false)}
        title={(
          <div className="flex items-center gap-8 border-b border-[var(--x-border)] px-8 py-6">
            <AlertTriangle aria-hidden className="size-14 shrink-0" style={{ fill: XC.accent, color: XC.onAccent }} strokeWidth={1.5} />
            <h2 className="text-[17px] font-light">Are you sure you want to repeat the segment? Your previous version will be permanently deleted.</h2>
          </div>
        )}
        actions={<><ExamTextBtn onClick={() => setRepeatAsk(false)}>Cancel</ExamTextBtn><ExamPill onClick={() => start(true)}>OK</ExamPill></>} />

      <ExamModal open={!!devicePrompt} onClose={() => setDevicePrompt(null)}
        title={devicePrompt === "denied" ? "Microphone blocked" : devicePrompt === "nodevice" ? "No microphone found" : "Microphone and camera"}
        actions={devicePrompt === "denied"
          ? <><ExamTextBtn onClick={() => window.location.reload()}>Reload page</ExamTextBtn><ExamPill onClick={requestDevices} disabled={asking}>Try again</ExamPill></>
          : <ExamPill onClick={requestDevices} disabled={asking}>{asking ? "Waiting…" : devicePrompt === "nodevice" ? "Try again" : "Allow"}</ExamPill>}>
        {devicePrompt === "ask" && <>
          <p>This test records your answers with your <b>microphone</b>{st.config.camera?.preview !== false && <> and shows your <b>camera</b> on screen (the video is not recorded or uploaded)</>}.</p>
          {st.config.camera?.preview !== false && !st.config.camera?.required && <p className="mt-2">The camera is optional here: if you have no camera or do not allow it, you can still take this test.</p>}
          <p className="mt-2">Click <b>Allow</b>, then choose <b>Allow</b> when your browser asks.</p>
        </>}
        {devicePrompt === "denied" && <>
          <p>Your browser is blocking access, so it will not ask again until you change the setting:</p>
          <ol className="mt-2 list-decimal space-y-1 pl-5">
            <li>Click the <Lock className="inline size-3.5" /> icon at the left of the address bar.</li>
            <li>Set <b>Microphone</b>{st.config.camera?.required && <> and <b>Camera</b></>} to <b>Allow</b>{st.config.camera?.preview !== false && !st.config.camera?.required && <> (the camera can stay blocked)</>}.</li>
            <li>Click <b>Try again</b>.</li>
          </ol>
        </>}
        {devicePrompt === "nodevice" && <p>No microphone was found. Plug in a headset or microphone, check it is not used by another app, then try again.</p>}
      </ExamModal>

      <ExamModal open={help} onClose={() => setHelp(false)} title="Help" actions={<ExamPill onClick={() => setHelp(false)}>Close</ExamPill>}>
        <p>For help with any issues please <a href={CONTACT_URL} target="_blank" rel="noreferrer" className="font-semibold underline">contact <BrandName /> support</a> (opens in a new tab).</p>
      </ExamModal>
        </>}>

        {page.kind === "info1" && (
          <div className="max-w-4xl space-y-3 leading-[27px] short:space-y-2 short:leading-[24px]">
            <ExamHeading upper>Information for candidates</ExamHeading>
            <div className="h-3 short:h-0" />
            <p><Rich text={st.kind === "mock" ? st.config.information_1 : st.config.information_1_practice} /></p>
            <div className="h-3" />
            <p>There are a number of segments in the dialogue{st.dialogues.length > 1 ? "s" : ""} which should be rendered from the source language to the target language.</p>
            {maxRepeats !== 0 && <p>If you would like to repeat a segment, click on <b>Finish attempt</b>, and the <b>Start</b> button again.</p>}
            <p><b>{repeatRule}</b></p>
            <p>You can move between segments with <b>Next</b> and <b>Previous</b>; <b>Next</b> is not available while a segment is playing or you are answering. You can leave with <b>Exit Test</b> and come back later. Your {st.kind === "mock" ? "test" : "dialogue"} is scored only once you complete it with <b>Finish</b>.</p>
            <div className="h-3" />
            <p>Please click <b>Next</b> <InlineNext /> to start with the <b>example segment.</b></p>
          </div>
        )}

        {page.kind === "info2" && (
          <TwoColumns
            left={(
              <div className="space-y-4 leading-[24px] short:space-y-3 short:text-[13px] short:leading-[20px]">
                <ExamHeading upper>Example segment</ExamHeading>
                <div className="h-2 short:h-1" />
                <p><Rich text={st.config.information_2} /></p>
                <p>Click on <b>Start</b> below the audio, to hear the segment and test your microphone and camera.</p>
                <p>You should be able to see yourself, and notice soundwaves when you start speaking after the chime.{!st.config.camera?.required && <> The camera is optional in this practice platform.</>}</p>
                <p>Click on <b>Finish attempt</b>, to upload.</p>
                <p>Click the <b>Play</b> button after you have spoken and listen back to the audio to ensure your voice has been recorded.</p>
                <p>(the Play button is only available on the example segment to test your microphone)</p>
                <div className="h-2 short:h-1" />
                {maxRepeats !== 0 && <>
                  <p><b>Repeat</b>:</p>
                  <p>You are able to repeat any segment (<b>{repeatShort}</b>). To do this:</p>
                  <ul className="list-disc pl-5"><li>Click on the <b>Start</b> button again</li></ul>
                  <div className="h-2 short:h-1" />
                </>}
                <p>Click <b>Next</b> <InlineNext /> to move on</p>
                {st.step !== "info1" && st.step !== "info2" && <p className="rounded bg-amber-50 p-3 text-[13px] text-amber-800 short:px-2 short:py-1 short:text-[12px] short:leading-[16px]">Welcome back. Check your equipment again, then click Next to continue where you left off.</p>}
              </div>
            )}
            right={(
              <MediaPanel stream={stream} cameraIssue={cameraIssue} onCameraRetry={stream ? () => refreshDevices(true) : undefined} onCameraOff={turnCameraOff}
                recording={phase === "recording"} progress={progress} waveform={[{ src: EXAMPLE_WAVEFORM, share: 1 }]} volume={volume} onVolume={setVolume}
                samplesRef={samplesRef} capacity={((exampleLimit ?? WAVE_SECONDS) * 1000) / SAMPLE_MS} tick={tick}
                timeLabel={phase === "recording" ? `${mmss(elapsed)}${exampleLimit ? ` / ${mmss(exampleLimit)}` : ""}` : mmss(exampleSeconds)}>
                <span className="mr-2 text-[13px]" style={{ color: XC.muted }}>Attempts: {example.attempts}</span>
                <RoundBtn onClick={examplePlay} disabled={!example.blob || phase !== "idle" || example.playing} label="Play"><PlayIcon /></RoundBtn>
                <RoundBtn onClick={exampleStop} disabled={!example.playing} label="Stop"><StopIcon /></RoundBtn>
                <RoundBtn small label="Go to the previous segment"><PrevSegIcon /></RoundBtn>
                <RoundBtn small label="Go to the next segment"><NextSegIcon /></RoundBtn>
                {phase === "recording" ? <FinishButton onClick={() => recRef.current?.state !== "inactive" && recRef.current?.stop()} />
                  : <StartButton onClick={exampleStart} disabled={phase !== "idle"} />}
              </MediaPanel>
            )}
            notes={deviceError && <div className="flex gap-2 rounded bg-amber-50 p-3 text-[13px] text-amber-800"><MicOff className="size-4 shrink-0" /> {deviceError}</div>}
          />
        )}

        {page.kind === "segment" && cur && curDlg && (
          <TwoColumns
            left={(
              <div className="leading-[27px] short:leading-[24px]">
                <ExamHeading>{curDlg.lote} CCL test</ExamHeading>
                <p className="mt-10 font-bold short:mt-4">To hear the segment</p>
                <ul className="mt-1 list-disc space-y-1 pl-5">
                  <li>Click <InlineBtn>Start</InlineBtn> and speak after the chime</li>
                  <li>Click <InlineBtn outline>Finish attempt</InlineBtn> to upload</li>
                </ul>
                {maxRepeats !== 0 && <>
                  <p className="mt-8 font-bold short:mt-4">To repeat a segment</p>
                  <p className="mt-1" style={{ color: XC.muted }}>({repeatShort})</p>
                  <ul className="mt-1 list-disc pl-5"><li>Click <InlineBtn>Start</InlineBtn> again</li></ul>
                </>}
              </div>
            )}
            right={(
              <MediaPanel stream={stream} cameraIssue={cameraIssue} onCameraRetry={stream ? () => refreshDevices(true) : undefined} onCameraOff={turnCameraOff}
                recording={phase === "recording"} progress={phase === "playing" ? progress : phase === "recording" || phase === "uploading" ? 1 : 0}
                waveform={[
                  ...(introShare > 0 ? [{ src: cur.intro?.has_waveform ? `/api/attempts/${id}/segments/${cur.segment_attempt_id}/waveform?part=intro` : null, share: introShare }, { blank: true as const, share: segmentStart - introShare }] : []),
                  { src: cur.has_waveform ? `/api/attempts/${id}/segments/${cur.segment_attempt_id}/waveform` : null, share: speechSeconds > 0 ? speechSeconds / sourceSeconds : 1 - segmentStart },
                  ...(speechSeconds > 0 ? [{ blank: true as const, share: chimeGap / sourceSeconds }, { src: CHIME_WAVEFORM, share: chimeSeconds / sourceSeconds }] : []),
                ]} volume={volume} onVolume={setVolume}
                samplesRef={samplesRef} capacity={((answerLimit ?? WAVE_SECONDS) * 1000) / SAMPLE_MS} tick={tick}
                timeLabel={phase === "recording" ? `${mmss(elapsed)}${answerLimit ? ` / ${mmss(answerLimit)}` : ""}` : mmss(sourceSeconds)}>
                <span className="mr-2 text-[13px]" style={{ color: XC.muted }}>Attempts: {cur.attempts}</span>
                {phase === "loading" && <Loader2 className="size-5 animate-spin text-slate-400" />}
                {(phase === "playing" || phase === "recording") && <FinishButton onClick={finishAttempt} disabled={phase !== "recording"} />}
                {phase === "idle" && <StartButton onClick={() => start()} disabled={!canStart} />}
              </MediaPanel>
            )}
            notes={<>
              {phase === "uploading" && (error
                ? <div className="text-[13px]"><p className="text-rose-700">{error}</p><div className="mt-2"><ExamPill onClick={retryUpload}>Retry saving</ExamPill></div></div>
                : <p className="flex items-center justify-center gap-2 text-[13px] text-slate-500"><Loader2 className="size-4 animate-spin" /> Uploading…</p>)}
              {deviceError && <p className="text-[13px] text-amber-700">{deviceError}</p>}
              {error && phase !== "uploading" && <ErrorNote>{error}</ErrorNote>}
            </>}
          />
        )}

        {page.kind === "summary" && (
          <div className="max-w-4xl space-y-3 leading-[27px] short:space-y-2">
            <ExamHeading upper>{st.kind === "mock" ? "End of test" : "End of practice dialogue"}</ExamHeading>
            <div className="h-8 short:h-2" />
            <p className="text-[16px]">Please click on <InlineFinish /> at the bottom of the screen to end the {st.kind === "mock" ? "test" : "practice test"}.</p>
            <p className="text-[16px]">You will be shown a list of the dialogue segments.</p>
            <p className="text-[16px]">Please make sure every segment is marked &quot;Answered&quot;</p>
            <p className="text-[16px]">If &quot;Not answered&quot;, you must click on the segment to properly complete it.</p>
            <div className="h-3" />
            <p className="text-[16px]">Once finished, please click &quot;OK&quot;.</p>
            {error && <div className="pt-4"><ErrorNote>{error}</ErrorNote></div>}
          </div>
        )}
      </ExamFrame>
    </>
  );
}

function TwoColumns({ left, right, notes }: { left: ReactNode; right: ReactNode; notes: ReactNode }) {
  return (
    <div className="grid gap-10 lg:grid-cols-2 short:gap-6">
      <div>{left}</div>
      <div className="space-y-3 short:space-y-1">{right}<div className="space-y-2">{notes}</div></div>
    </div>
  );
}

function MediaPanel({ stream, recording, progress, waveform, volume, onVolume, samplesRef, capacity, tick, timeLabel, cameraIssue, onCameraRetry, onCameraOff, children }: {
  stream: MediaStream | null; recording: boolean; cameraIssue?: string; onCameraRetry?: () => void; onCameraOff?: () => void; progress: number; waveform: WavePart[];
  volume: number; onVolume: (v: number) => void; samplesRef: RefObject<number[]>; capacity: number; tick: number; timeLabel: string; children: ReactNode;
}) {
  return (
    <div>
      <WebcamBox stream={stream} recording={recording} issue={cameraIssue} onRetry={onCameraRetry} onTurnOff={onCameraOff} />
      <div className="mt-5 short:mt-1.5"><SourceWave parts={waveform} progress={progress} volume={volume} onVolume={onVolume} /></div>
      <div className="mt-1"><MicWave samplesRef={samplesRef} capacity={capacity} recording={recording} tick={tick} /></div>
      <div className="ml-6 mt-2 flex justify-between text-[13px] tabular-nums short:mt-0.5"><span>0:00</span><span>{timeLabel}</span></div>
      <div className="mt-2 flex items-center gap-3 short:mt-1">
        <div className="flex flex-1 flex-wrap items-center justify-center gap-3">{children}</div>
        <KeyboardHint />
      </div>
    </div>
  );
}
