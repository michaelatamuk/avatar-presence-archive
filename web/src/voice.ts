import type { Snapshot } from "./presence/types";

export interface VoiceEnvironment {
  supported: boolean;
  voiceCount: number;
  localVoiceAvailable: boolean;
  warning: string | null;
}

type MouthListener = (level: number) => void;

const LANG_RE = /^[A-Za-z]{2,8}(-[A-Za-z0-9]{1,8})*$/;
const SPEECH_LIMIT = 2000;

/**
 * Optional browser voice. Voice is off by default. The mouth level is timed to speech start/boundary/end
 * events with a fallback timer; browsers do not expose synthesized audio, so this is an approximation.
 */
export class VoiceController {
  private readonly onMouth: MouthListener;
  private synth: SpeechSynthesis | null = null;
  private enabled = false;
  private lastSeq = -Infinity;
  private timer: number | null = null;
  private pulseTimer: number | null = null;
  private safetyTimer: number | null = null;
  private tick = 0;
  private speaking = false;

  constructor(onMouth: MouthListener) {
    this.onMouth = onMouth;
    this.synth = this.detectSynth();
  }

  private detectSynth(): SpeechSynthesis | null {
    if (typeof window === "undefined") return null;
    if (typeof window.SpeechSynthesisUtterance === "undefined") return null;
    const candidate = window.speechSynthesis;
    if (!candidate || typeof candidate.speak !== "function" || typeof candidate.cancel !== "function") {
      return null;
    }
    return candidate;
  }

  get supported(): boolean {
    return this.synth !== null;
  }

  get isEnabled(): boolean {
    return this.enabled;
  }

  get isSpeaking(): boolean {
    return this.speaking;
  }

  environment(): VoiceEnvironment {
    if (!this.synth) {
      return {
        supported: false,
        voiceCount: 0,
        localVoiceAvailable: false,
        warning: "Browser speech synthesis is not available in this browser.",
      };
    }
    const voices = this.synth.getVoices?.() ?? [];
    const local = voices.some((voice) => voice.localService === true);
    return {
      supported: true,
      voiceCount: voices.length,
      localVoiceAvailable: local,
      warning: local
        ? null
        : "No local voice is available. Your browser or OS voice provider may receive the final text over the network.",
    };
  }

  setEnabled(enabled: boolean): void {
    if (!enabled) {
      this.cancel();
      this.enabled = false;
      return;
    }
    if (!this.synth) {
      this.enabled = false;
      return;
    }
    this.enabled = true;
    this.synth.getVoices?.();
  }

  /** Set the baseline at the loaded snapshot so enabling voice never speaks old text. */
  baseline(snapshot: Snapshot): void {
    this.lastSeq = Math.max(this.lastSeq, snapshot.seq);
  }

  /** Replay/live boundary: messages at or below this sequence are historical and never spoken. */
  setBaselineSeq(seq: number): void {
    this.lastSeq = Math.max(this.lastSeq, seq);
  }

  /** Start a different run: forget prior baselines and stop any speech. */
  resetForRun(): void {
    this.cancel();
    this.lastSeq = -1;
  }

  /** Speak only final speech from a live, newly applied message; never during replay. */
  maybeSpeak(snapshot: Snapshot, allowed: boolean): void {
    if (!this.synth || !allowed || this.isHiddenPage()) {
      return;
    }
    if (snapshot.seq <= this.lastSeq) {
      return;
    }
    if (!this.enabled) {
      this.lastSeq = snapshot.seq;
      return;
    }
    const speech = snapshot.speech;
    if (speech?.final && speech.text.trim().length > 0) {
      this.lastSeq = snapshot.seq;
      this.speak(speech.text, speech.lang);
    }
  }

  private isHiddenPage(): boolean {
    return typeof document !== "undefined" && document.visibilityState === "hidden";
  }

  private pickVoice(lang: string | null): SpeechSynthesisVoice | null {
    const voices = this.synth?.getVoices?.() ?? [];
    if (voices.length === 0) return null;
    const local = voices.filter((voice) => voice.localService === true);
    const prefix = (lang ?? "").slice(0, 2).toLowerCase();
    if (prefix) {
      const localMatch = local.find((voice) => voice.lang.toLowerCase().startsWith(prefix));
      if (localMatch) return localMatch;
    }
    if (local.length > 0) return local[0] ?? null;
    if (prefix) {
      const match = voices.find((voice) => voice.lang.toLowerCase().startsWith(prefix));
      if (match) return match;
    }
    return voices[0] ?? null;
  }

  speak(text: string, lang: string | null): void {
    if (!this.synth || !this.enabled) return;
    const clipped = Array.from(text).slice(0, SPEECH_LIMIT).join("");
    const voice = this.pickVoice(lang);
    try {
      this.synth.cancel();
      const utterance = new SpeechSynthesisUtterance(clipped);
      if (voice) {
        utterance.voice = voice;
        utterance.lang = LANG_RE.test(lang ?? "") ? (lang as string) : voice.lang;
      } else if (LANG_RE.test(lang ?? "")) {
        utterance.lang = lang as string;
      }
      utterance.rate = 1;
      utterance.pitch = 1;
      utterance.onstart = () => {
        this.speaking = true;
        this.startMouth(clipped);
      };
      utterance.onboundary = () => {
        if (this.speaking) this.pulse(3);
      };
      utterance.onend = () => this.finishMouth();
      utterance.onerror = () => this.finishMouth();
      this.synth.speak(utterance);
    } catch {
      this.finishMouth();
    }
  }

  cancel(): void {
    try {
      this.synth?.cancel();
    } catch {
      // Cancellation is best-effort.
    }
    this.finishMouth();
  }

  private startMouth(text: string): void {
    this.stopTimers();
    const syllables = Math.max(2, Array.from(text).filter((ch) => /[A-Za-z0-9\u00c0-\u024f\u4e00-\u9fff]/.test(ch)).length);
    const duration = Math.min(10000, Math.max(900, syllables * 115));
    const pattern = [3, 1, 2, 0, 2, 1, 3, 1];
    this.tick = 0;
    this.timer = window.setInterval(() => {
      this.onMouth(pattern[this.tick % pattern.length] ?? 1);
      this.tick += 1;
    }, 105);
    this.safetyTimer = window.setTimeout(() => this.finishMouth(), duration + 15000);
  }

  private pulse(level: number): void {
    if (this.pulseTimer !== null) window.clearTimeout(this.pulseTimer);
    this.onMouth(level);
    this.pulseTimer = window.setTimeout(() => {
      this.pulseTimer = null;
    }, 80);
  }

  private finishMouth(): void {
    this.speaking = false;
    this.stopTimers();
    this.onMouth(0);
  }

  private stopTimers(): void {
    if (this.timer !== null) {
      window.clearInterval(this.timer);
      this.timer = null;
    }
    if (this.pulseTimer !== null) {
      window.clearTimeout(this.pulseTimer);
      this.pulseTimer = null;
    }
    if (this.safetyTimer !== null) {
      window.clearTimeout(this.safetyTimer);
      this.safetyTimer = null;
    }
  }
}
