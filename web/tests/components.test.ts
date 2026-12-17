import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { PresenceFace, parseStaticSvg } from "../src/view/face";
import { getSkinSvg, SKIN_IDS } from "../src/skins";
import { initialSnapshot } from "../src/presence/reducer";
import type { Snapshot } from "../src/presence/types";
import { loadSettings, saveSettings, defaultSettings } from "../src/settings";
import { VoiceController } from "../src/voice";

function snapshot(overrides: Partial<Snapshot> = {}): Snapshot {
  return { ...initialSnapshot(), ...overrides };
}

describe("skins", () => {
  it("ships Orbit and Mira as static, self-contained SVG", () => {
    expect(SKIN_IDS).toEqual(["orbit", "mira"]);
    for (const skin of SKIN_IDS) {
      const svg = getSkinSvg(skin);
      expect(svg).toContain("<svg");
      expect(svg).not.toMatch(/<script/i);
      expect(svg).not.toMatch(/<image/i);
      expect(svg).not.toMatch(/<foreignObject/i);
      expect(svg).not.toMatch(/<use/i);
      expect(svg).not.toMatch(/href=/i);
      expect(svg).not.toMatch(/on\w+\s*=/i);
    }
  });

  it("parses trusted SVG into the DOM", () => {
    const parsed = parseStaticSvg(getSkinSvg("orbit"));
    expect(parsed.nodeName.toLowerCase()).toBe("svg");
    expect(parsed.querySelector(".figure-art")).not.toBeNull();
    expect(parsed.querySelector(".figure-inner")).toBeNull();
  });

  it("falls back safely on malformed SVG", () => {
    const parsed = parseStaticSvg("<not-svg><script>alert(1)</script>");
    expect(parsed.nodeName.toLowerCase()).toBe("svg");
    expect(parsed.querySelector("script")).toBeNull();
  });
});

describe("PresenceFace", () => {
  beforeEach(() => {
    document.body.replaceChildren();
  });

  it("tracks state, calm, stale and mouth without inline styles", () => {
    const face = new PresenceFace("orbit", { calm: false });
    document.body.append(face.root);
    face.update(snapshot({ state: "waiting_for_approval", seq: 2 }), { animateReaction: false });
    expect(face.root.dataset.state).toBe("waiting_for_approval");
    expect(face.root.dataset.skin).toBe("orbit");
    face.setMouth(3);
    expect(face.root.dataset.mouth).toBe("3");
    face.setMouth(99);
    expect(face.root.dataset.mouth).toBe("3");
    face.setStale(true);
    expect(face.root.dataset.stale).toBe("true");
    face.setCalm(true);
    expect(face.root.dataset.calm).toBe("true");
    expect(face.root.innerHTML).not.toContain("style=");
    expect(face.root.querySelectorAll("[style]").length).toBe(0);
  });

  it("plays a reaction once per new sequence and not in calm mode", () => {
    const face = new PresenceFace("mira", { calm: false });
    document.body.append(face.root);
    const figure = face.root.querySelector(".figure-inner") as HTMLElement;
    face.update(snapshot({ state: "working", seq: 1, reaction: { name: "nod", seq: 1 } }), { animateReaction: true });
    expect(figure.classList.contains("reaction-nod")).toBe(true);
    face.update(snapshot({ state: "working", seq: 1, reaction: { name: "nod", seq: 1 } }), { animateReaction: true });
    expect(figure.classList.contains("reaction-nod")).toBe(true);
    face.setCalm(true);
    face.update(snapshot({ state: "working", seq: 2, reaction: { name: "wave", seq: 2 } }), { animateReaction: true });
    expect(figure.classList.contains("reaction-wave")).toBe(false);
  });

  it("switches skin without leaking old markup", () => {
    const face = new PresenceFace("orbit");
    face.setSkin("mira");
    expect(face.root.dataset.skin).toBe("mira");
    expect(face.root.querySelectorAll("svg").length).toBe(1);
    expect(face.root.querySelector(".mira-head")).not.toBeNull();
  });
});

describe("settings", () => {
  it("defaults voice off and calm off with the Orbit skin", () => {
    localStorage.clear();
    expect(loadSettings()).toEqual(defaultSettings());
    expect(defaultSettings()).toEqual({ skin: "orbit", calm: false, voice: false });
  });

  it("round-trips valid settings and ignores garbage", () => {
    saveSettings({ skin: "mira", calm: true, voice: true });
    expect(loadSettings()).toEqual({ skin: "mira", calm: true, voice: true });
    localStorage.setItem("avatar.settings.v1", "{broken");
    expect(loadSettings()).toEqual(defaultSettings());
    localStorage.setItem("avatar.settings.v1", JSON.stringify({ skin: "intruder", calm: "yes", voice: 1 }));
    expect(loadSettings()).toEqual(defaultSettings());
  });
});

describe("VoiceController", () => {
  it("reports unsupported and never speaks when no synthesis API exists", () => {
    const mouths: number[] = [];
    const voice = new VoiceController((level) => mouths.push(level));
    expect(voice.supported).toBe(false);
    voice.setEnabled(true);
    expect(voice.isEnabled).toBe(false);
    voice.maybeSpeak(snapshot({ seq: 3, speech: { text: "Hello", lang: "en", final: true } }), true);
    expect(mouths.every((level) => level === 0)).toBe(true);
  });

  it("tracks baselines so enabling never speaks old final text", () => {
    const speak = vi.fn();
    const fakeSynth = {
      speak,
      cancel: vi.fn(),
      getVoices: () => [],
    } as unknown as SpeechSynthesis;
    Object.defineProperty(window, "speechSynthesis", { value: fakeSynth, configurable: true });
    (window as unknown as { SpeechSynthesisUtterance: unknown }).SpeechSynthesisUtterance = class {
      text: string;
      lang = "";
      voice: unknown = null;
      rate = 1;
      pitch = 1;
      onstart: (() => void) | null = null;
      onboundary: (() => void) | null = null;
      onend: (() => void) | null = null;
      onerror: (() => void) | null = null;
      constructor(text: string) {
        this.text = text;
      }
    };
    const voice = new VoiceController(() => undefined);
    voice.resetForRun();
    voice.setBaselineSeq(2);
    voice.setEnabled(true);
    // Replayed final at seq 2 is historical; nothing is spoken.
    voice.maybeSpeak(snapshot({ seq: 2, speech: { text: "Old", lang: "en", final: true } }), true);
    expect(speak).not.toHaveBeenCalled();
    // A new live final message is spoken.
    voice.maybeSpeak(snapshot({ seq: 3, speech: { text: "New", lang: "en", final: true } }), true);
    expect(speak).toHaveBeenCalledTimes(1);
    voice.cancel();
    delete (window as unknown as { speechSynthesis?: unknown }).speechSynthesis;
    delete (window as unknown as { SpeechSynthesisUtterance?: unknown }).SpeechSynthesisUtterance;
  });
});

describe("built assets and CSP surface", () => {
  it("uses no inline style or script in source for dynamic rendering", () => {
    const forbidden = ["innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", ".style."];
    for (const file of ["src/app.ts", "src/widget/avatar-widget.ts", "src/view/face.ts", "src/presence/reducer.ts"]) {
      const text = readFileSync(resolve(__dirname, "..", file), "utf-8");
      for (const token of forbidden) {
        expect(text, `${file} contains ${token}`).not.toContain(token);
      }
    }
  });
});
