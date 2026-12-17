import { applyIfCurrent, initialSnapshot } from "../presence/reducer";
import {
  PROVENANCE_LABELS,
  STATE_LABELS,
  type HelloMessage,
  type PresenceMessage,
  type PresenceState,
  type Provenance,
  type Snapshot,
} from "../presence/types";
import skinsCss from "../styles/skins.css?inline";
import widgetCss from "../styles/widget.css?inline";
import { PresenceFace, isSkin, skinOrDefault, type SkinId } from "../view/face";

const RUN_ID_RE = /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/;
const MODES = new Set(["corner", "stage", "inline"]);

const STATE_BUBBLE: Record<PresenceState, string> = {
  idle: "Ready when the run starts.",
  thinking: "The agent is thinking.",
  working: "A tool or step is running.",
  waiting_for_approval: "The agent is waiting for a decision.",
  waiting_for_input: "The agent needs an answer.",
  speaking: "The agent is answering.",
  done: "The run finished.",
  failed: "The run ended with an error.",
  cancelled: "The run stopped before finishing.",
};

function provenanceFor(runId: string): Provenance {
  if (runId.startsWith("fixture-")) return "fixture";
  if (runId.startsWith("openjiuwen-scripted-auto-")) return "openjiuwen-scripted-auto";
  if (runId.startsWith("openjiuwen-scripted-")) return "openjiuwen-scripted";
  if (runId.startsWith("openjiuwen-live-")) return "openjiuwen-live";
  if (runId.startsWith("swarm-")) return "jiuwenswarm";
  return "local";
}

function make<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  className = "",
  text?: string,
): HTMLElementTagNameMap[K] {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

function originFromModule(): string | null {
  try {
    const url = new URL(import.meta.url);
    if (url.protocol !== "http:" && url.protocol !== "https:") return null;
    return url.origin;
  } catch {
    return null;
  }
}

function secondsAgo(iso: string | null): string {
  if (!iso) return "unknown time";
  const parsed = Date.parse(iso);
  if (Number.isNaN(parsed)) return "unknown time";
  const seconds = Math.max(0, Math.floor((Date.now() - parsed) / 1000));
  if (seconds < 60) return `${seconds}s ago`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ago`;
  return `${Math.floor(seconds / 3600)}h ago`;
}

export class AvatarPresenceElement extends HTMLElement {
  static get observedAttributes(): string[] {
    return ["run-id", "mode", "skin", "calm"];
  }

  private readonly shadow: ShadowRoot;
  private built = false;
  private root!: HTMLDivElement;
  private face!: PresenceFace;
  private cornerButton!: HTMLButtonElement;
  private cornerFaceMount!: HTMLSpanElement;
  private cornerState!: HTMLSpanElement;
  private cornerDot!: HTMLSpanElement;
  private cornerPanel!: HTMLDivElement;
  private cornerPanelState!: HTMLElement;
  private cornerPanelSpeech!: HTMLParagraphElement;
  private cornerPanelDetail!: HTMLParagraphElement;
  private cornerPanelFreshness!: HTMLParagraphElement;
  private cornerPanelProvenance!: HTMLSpanElement;
  private cornerPanelChips!: HTMLUListElement;
  private fullPanel!: HTMLDivElement;
  private fullFigureMount!: HTMLDivElement;
  private fullState!: HTMLElement;
  private fullSpeech!: HTMLParagraphElement;
  private fullDetail!: HTMLParagraphElement;
  private fullFreshness!: HTMLParagraphElement;
  private fullProvenance!: HTMLSpanElement;
  private fullChips!: HTMLUListElement;
  private closeButton!: HTMLButtonElement;

  private runId = "";
  private mode: "corner" | "stage" | "inline" = "corner";
  private skin: SkinId = "orbit";
  private calm = false;
  private open = false;
  private snapshot: Snapshot = initialSnapshot();
  private baselineSeq = -1;
  private connection: "connecting" | "live" | "reconnecting" | "closed" = "connecting";
  private closed = false;
  private lastMessageAt = Date.now();
  private emptyMessage = "No run selected. Add a run-id attribute to connect.";
  private source: EventSource | null = null;
  private tickTimer: number | null = null;
  private keydownHandler = (event: KeyboardEvent): void => {
    if (event.key === "Escape" && this.open) {
      this.setOpen(false);
      this.cornerButton.focus();
    }
  };

  constructor() {
    super();
    this.shadow = this.attachShadow({ mode: "open" });
    try {
      if (typeof CSSStyleSheet !== "undefined" && "adoptedStyleSheets" in this.shadow) {
        const sheet = new CSSStyleSheet();
        sheet.replaceSync(`${widgetCss}\n${skinsCss}`);
        this.shadow.adoptedStyleSheets = [sheet];
      }
    } catch {
      // Styles remain functional in test DOMs without constructable stylesheets.
    }
  }

  connectedCallback(): void {
    if (!this.built) {
      this.build();
      this.built = true;
    }
    this.readAttributes();
    this.addEventListener("keydown", this.keydownHandler);
    this.applySkinAndCalm();
    this.applyMode();
    this.reconnect();
    if (this.tickTimer === null) {
      this.tickTimer = window.setInterval(() => {
        if (this.isConnected) this.render();
      }, 1000);
    }
  }

  disconnectedCallback(): void {
    this.disconnect();
    this.removeEventListener("keydown", this.keydownHandler);
    if (this.tickTimer !== null) {
      window.clearInterval(this.tickTimer);
      this.tickTimer = null;
    }
  }

  attributeChangedCallback(name: string, oldValue: string | null, newValue: string | null): void {
    if (oldValue === newValue || !this.built) return;
    const previousRun = this.runId;
    const previousMode = this.mode;
    const previousSkin = this.skin;
    const previousCalm = this.calm;
    this.readAttributes();
    if (name === "skin" && this.skin !== previousSkin) {
      this.applySkinAndCalm();
      this.render();
    } else if (name === "calm" && this.calm !== previousCalm) {
      this.applySkinAndCalm();
      this.render();
    } else if (name === "mode" && this.mode !== previousMode) {
      this.applyMode();
      this.render();
    } else if (name === "run-id" && this.runId !== previousRun) {
      this.reconnect();
    }
  }

  private readAttributes(): void {
    const rawRun = this.getAttribute("run-id") ?? "";
    this.runId = rawRun.trim();
    this.mode = MODES.has(this.getAttribute("mode") ?? "") ? (this.getAttribute("mode") as "corner" | "stage" | "inline") : "corner";
    this.skin = this.attributeSkin();
    const calmAttr = this.getAttribute("calm");
    this.calm = calmAttr !== null && calmAttr.toLowerCase() !== "false";
  }

  private attributeSkin(): SkinId {
    const value = this.getAttribute("skin");
    return isSkin(value ?? "") ? (value as SkinId) : skinOrDefault(value);
  }

  private build(): void {
    this.root = make("div", "ap-widget");
    this.face = new PresenceFace(this.skin, { calm: this.calm });

    // Corner layout
    this.cornerButton = make("button", "ap-corner");
    this.cornerButton.type = "button";
    this.cornerButton.setAttribute("aria-expanded", "false");
    this.cornerButton.setAttribute("aria-controls", "ap-panel");
    this.cornerFaceMount = make("span", "ap-face");
    const cornerText = make("span", "ap-corner-text");
    const kicker = make("span", "ap-corner-kicker", "Avatar");
    this.cornerState = make("span", "ap-corner-state", "Idle");
    cornerText.append(kicker, this.cornerState);
    this.cornerDot = make("span", "ap-dot");
    this.cornerDot.setAttribute("aria-hidden", "true");
    this.cornerButton.append(this.cornerFaceMount, cornerText, this.cornerDot);
    this.cornerButton.addEventListener("click", () => this.setOpen(!this.open));

    this.cornerPanel = make("div", "ap-panel");
    this.cornerPanel.id = "ap-panel";
    this.cornerPanel.hidden = true;
    const cornerHead = make("div", "ap-panel-head");
    this.cornerPanelState = make("h2", "ap-state", "Idle");
    this.closeButton = make("button", "ap-close", "×");
    this.closeButton.type = "button";
    this.closeButton.setAttribute("aria-label", "Close presence details");
    this.closeButton.addEventListener("click", () => {
      this.setOpen(false);
      this.cornerButton.focus();
    });
    cornerHead.append(this.cornerPanelState, this.closeButton);
    this.cornerPanelSpeech = make("p", "ap-speech");
    this.cornerPanelDetail = make("p", "ap-detail");
    this.cornerPanelFreshness = make("p", "ap-freshness");
    this.cornerPanelProvenance = make("span", "ap-badge");
    const cornerMeta = make("div", "ap-meta");
    cornerMeta.append(this.cornerPanelFreshness, this.cornerPanelProvenance);
    this.cornerPanelChips = make("ul", "ap-chips");
    const cornerNote = make("p", "ap-note", "Read-only presence. Decisions stay in the agent's own interface.");
    this.cornerPanel.append(cornerHead, this.cornerPanelSpeech, this.cornerPanelDetail, cornerMeta, this.cornerPanelChips, cornerNote);

    // Stage / inline layout
    this.fullPanel = make("div", "ap-stage");
    this.fullFigureMount = make("div", "ap-stage-figure");
    const body = make("div", "ap-stage-body");
    this.fullState = make("h2", "ap-state", "Idle");
    this.fullSpeech = make("p", "ap-speech");
    this.fullDetail = make("p", "ap-detail");
    this.fullFreshness = make("p", "ap-freshness");
    this.fullProvenance = make("span", "ap-badge");
    const fullMeta = make("div", "ap-meta");
    fullMeta.append(this.fullFreshness, this.fullProvenance);
    this.fullChips = make("ul", "ap-chips");
    const fullNote = make("p", "ap-note", "Read-only presence. Decisions stay in the agent's own interface.");
    body.append(this.fullState, this.fullSpeech, this.fullDetail, fullMeta, this.fullChips, fullNote);
    this.fullPanel.append(this.fullFigureMount, body);

    this.root.append(this.cornerButton, this.cornerPanel, this.fullPanel);
    this.shadow.append(this.root);
  }

  private applySkinAndCalm(): void {
    this.face.setSkin(this.skin);
    this.face.setCalm(this.calm);
  }

  private applyMode(): void {
    const corner = this.mode === "corner";
    this.cornerButton.hidden = !corner;
    this.cornerPanel.hidden = !corner || !this.open;
    this.fullPanel.hidden = corner;
    this.fullPanel.className = this.mode === "inline" ? "ap-inline" : "ap-stage";
    if (corner) {
      this.cornerFaceMount.append(this.face.root);
    } else {
      this.fullFigureMount.append(this.face.root);
    }
    this.cornerPanel.id = "ap-panel";
    this.cornerButton.setAttribute("aria-expanded", String(corner && this.open));
  }

  private setOpen(open: boolean): void {
    this.open = open;
    if (this.mode === "corner") {
      this.cornerPanel.hidden = !open;
      this.cornerButton.setAttribute("aria-expanded", String(open));
    }
  }

  private disconnect(): void {
    if (this.source) {
      this.source.close();
      this.source = null;
    }
  }

  private reconnect(): void {
    this.disconnect();
    this.snapshot = initialSnapshot();
    this.baselineSeq = -1;
    this.connection = "connecting";
    this.closed = false;
    this.lastMessageAt = Date.now();
    this.open = false;
    this.setOpen(false);
    if (!this.runId) {
      this.emptyMessage = "No run selected. Add a run-id attribute to connect.";
      this.connection = "closed";
      this.render();
      return;
    }
    if (!RUN_ID_RE.test(this.runId) || this.runId.includes("..")) {
      this.emptyMessage = "Invalid run id. Use letters, digits, dots, dashes, or underscores.";
      this.connection = "closed";
      this.render();
      return;
    }
    const origin = originFromModule();
    if (!origin) {
      this.emptyMessage = "The widget could not determine its Avatar server origin.";
      this.connection = "closed";
      this.render();
      return;
    }
    this.emptyMessage = "";
    const source = new EventSource(`${origin}/api/runs/${encodeURIComponent(this.runId)}/events/stream`);
    this.source = source;

    const onHello = (event: Event): void => {
      if (this.source !== source) return;
      try {
        const hello = JSON.parse((event as MessageEvent<string>).data) as HelloMessage;
        this.baselineSeq = Math.max(this.baselineSeq, hello.last_seq);
        this.closed = hello.closed;
        this.connection = hello.closed ? "closed" : "live";
        this.lastMessageAt = Date.now();
      } catch {
        // Ignore malformed frames.
      }
      this.render();
    };
    const onStored = (event: Event): void => {
      if (this.source !== source) return;
      let message: PresenceMessage;
      try {
        message = JSON.parse((event as MessageEvent<string>).data) as PresenceMessage;
      } catch {
        return;
      }
      let applied = false;
      let animateReaction = false;
      try {
        const previousSeq = this.snapshot.seq;
        const result = applyIfCurrent(this.snapshot, message);
        this.snapshot = result.snapshot;
        applied = result.applied;
        animateReaction = applied && message.seq > this.baselineSeq && previousSeq < message.seq && message.seq > this.baselineSeq;
      } catch {
        return;
      }
      if (!applied) return;
      this.lastMessageAt = Date.now();
      this.connection = "live";
      this.face.update(this.snapshot, { animateReaction: animateReaction && Boolean(message.reaction), calm: this.calm });
      this.render();
      if (message.type === "bye") {
        this.closed = true;
        this.connection = "closed";
        source.close();
        if (this.source === source) this.source = null;
        this.render();
      }
    };
    source.addEventListener("hello", onHello);
    source.addEventListener("presence", onStored);
    source.addEventListener("bye", onStored);
    source.addEventListener("error", (event) => {
      if (this.source !== source) return;
      const data = (event as MessageEvent<string>).data;
      if (typeof data === "string" && data.length > 0) {
        try {
          const parsed = JSON.parse(data) as { type?: string };
          if (parsed.type === "error") {
            this.emptyMessage = "The server rejected this subscription.";
            this.render();
            return;
          }
        } catch {
          // Fall through to a connection indicator.
        }
      }
      this.connection = source.readyState === EventSource.CLOSED ? "closed" : "reconnecting";
      this.render();
    });
    this.render();
  }

  private freshness(now = Date.now()): { text: string; mode: "live" | "warn" | "closed" | "muted"; stale: boolean } {
    if (this.emptyMessage) return { text: "No live run", mode: "muted", stale: false };
    if (this.connection === "reconnecting") return { text: "Connection lost — reconnecting", mode: "warn", stale: true };
    if (this.connection === "connecting") return { text: "Connecting…", mode: "muted", stale: false };
    const age = Math.max(0, Math.floor((now - this.lastMessageAt) / 1000));
    if (this.closed) return { text: `Run complete · updated ${age}s ago`, mode: "closed", stale: false };
    if (age >= 20) {
      return {
        text: `No update for ${age}s — last state: ${STATE_LABELS[this.snapshot.state].toLowerCase()}`,
        mode: "warn",
        stale: true,
      };
    }
    return { text: `Live · updated ${age}s ago`, mode: "live", stale: false };
  }

  private render(): void {
    if (!this.built) return;
    const snapshot = this.snapshot;
    const hasRun = !this.emptyMessage && Boolean(this.runId);
    const state: PresenceState = hasRun ? snapshot.state : "idle";
    const stateLabel = hasRun ? STATE_LABELS[state] : "Idle";
    const speech = hasRun && snapshot.speech && snapshot.speech.text.trim().length > 0
      ? { text: snapshot.speech.text, isDefault: false }
      : { text: hasRun ? STATE_BUBBLE[state] : (this.emptyMessage || STATE_BUBBLE.idle), isDefault: true };
    const detail = hasRun ? (snapshot.detail ?? "") : "";
    const fresh = this.freshness();
    const provenance = hasRun ? provenanceFor(this.runId) : "local";
    const provenanceText = hasRun ? PROVENANCE_LABELS[provenance] : "Not connected";

    this.face.setCalm(this.calm);
    this.face.setStale(hasRun && fresh.stale);
    this.face.update(snapshot, { animateReaction: false, calm: this.calm });

    this.cornerState.textContent = stateLabel;
    this.cornerDot.dataset.mode = hasRun ? fresh.mode : "muted";
    this.cornerButton.setAttribute("aria-label", `${this.open ? "Close" : "Open"} presence details. State: ${stateLabel}.`);
    this.cornerButton.dataset.state = state;

    this.cornerPanelState.textContent = stateLabel;
    this.cornerPanelState.dataset.state = state;
    this.cornerPanelSpeech.textContent = speech.text;
    this.cornerPanelSpeech.classList.toggle("is-default", speech.isDefault);
    this.cornerPanelDetail.textContent = detail;
    this.cornerPanelDetail.hidden = detail === "";
    this.cornerPanelFreshness.textContent = fresh.text;
    this.cornerPanelFreshness.dataset.mode = fresh.mode;
    this.cornerPanelProvenance.textContent = provenanceText;
    this.updateChips(this.cornerPanelChips, snapshot, hasRun);

    this.fullState.textContent = stateLabel;
    this.fullState.dataset.state = state;
    this.fullSpeech.textContent = speech.text;
    this.fullSpeech.classList.toggle("is-default", speech.isDefault);
    this.fullDetail.textContent = detail;
    this.fullDetail.hidden = detail === "";
    this.fullFreshness.textContent = fresh.text;
    this.fullFreshness.dataset.mode = fresh.mode;
    this.fullProvenance.textContent = provenanceText;
    this.updateChips(this.fullChips, snapshot, hasRun);
  }

  private updateChips(list: HTMLUListElement, snapshot: Snapshot, hasRun: boolean): void {
    while (list.firstChild) list.removeChild(list.firstChild);
    const chips = hasRun ? snapshot.chips.slice(0, 5) : [];
    list.hidden = chips.length === 0;
    for (const chip of chips) {
      const item = make("li", "ap-chip");
      item.dataset.status = chip.status;
      item.append(
        make("span", "ap-chip-kind", chip.kind),
        make("span", "ap-chip-label", chip.label),
        make("span", "ap-chip-status", chip.status),
      );
      list.append(item);
    }
  }
}

export function registerAvatarPresence(tag = "avatar-presence"): void {
  if (typeof customElements === "undefined") return;
  if (!customElements.get(tag)) {
    customElements.define(tag, AvatarPresenceElement);
  }
}

registerAvatarPresence();
