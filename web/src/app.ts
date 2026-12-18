import {
  ApiError,
  clearRuns,
  deleteRun,
  getConfig,
  getRun,
  listRuns,
  subscribeToRun,
  type ConnectionState,
  type Subscription,
} from "./api";
import { initialSnapshot, applyIfCurrent, reduceUpTo } from "./presence/reducer";
import {
  PROVENANCE_LABELS,
  SKINS,
  STATE_LABELS,
  STATES,
  isProvenance,
  type ConfigResponse,
  type PresenceMessage,
  type PresenceState,
  type Provenance,
  type RunDetail,
  type RunSummary,
  type Snapshot,
  type Speech,
} from "./presence/types";
import { loadSettings, saveSettings, type DisplaySettings } from "./settings";
import { getSkinSvg, SKIN_IDS } from "./skins";
import { PresenceFace, parseStaticSvg, type SkinId } from "./view/face";
import { VoiceController } from "./voice";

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

const STATE_SHORT: Record<PresenceState, string> = {
  idle: "Idle",
  thinking: "Thinking",
  working: "Working",
  waiting_for_approval: "Approval",
  waiting_for_input: "Input",
  speaking: "Speaking",
  done: "Done",
  failed: "Failed",
  cancelled: "Cancelled",
};

const NEXT_STEP: Partial<Record<PresenceState, string>> = {
  waiting_for_approval:
    "Next: approve or decline in the agent's own interface. In the demo, that is the terminal running the agent.",
  waiting_for_input: "Next: answer in the agent's own interface. Avatar never approves or answers for you.",
  failed: "Next: check the agent console for the error. Avatar only shows what the runtime reported.",
  cancelled: "Next: start a new run when you are ready.",
};

const STATE_EXPLANATION: Record<PresenceState, string> = {
  idle: "No active work. The character is ready.",
  thinking: "The model is reasoning or planning; no tool is running yet.",
  working: "A tool or step is executing; steps appear on the right.",
  waiting_for_approval: "The runtime is paused on an approval interrupt.",
  waiting_for_input: "The runtime is paused waiting for an answer.",
  speaking: "The answer is being delivered to you.",
  done: "The run completed successfully.",
  failed: "The run ended with an error.",
  cancelled: "The run was stopped or ended without success.",
};

const LOGO_SVG =
  '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48" role="img" aria-hidden="true" focusable="false"><rect width="48" height="48" rx="5" fill="#0a1b33"/><path d="M8 24 H14 M34 24 H40 M24 8 V14 M24 34 V40" stroke="#ffd43b" stroke-width="2.5" stroke-linecap="square"/><rect x="13" y="13" width="22" height="22" rx="2" fill="none" stroke="#f2f6fb" stroke-width="2"/><circle cx="24" cy="24" r="5.5" fill="none" stroke="#5b8cff" stroke-width="2.5"/><rect x="22" y="22" width="4" height="4" fill="#ffd43b"/></svg>';

type ViewName = "stage" | "history" | "embed";

interface StageSelection {
  snapshot: Snapshot;
  provenance: Provenance;
  title: string;
  seq: number;
  isLive: boolean;
}

interface TransitionEntry {
  state: PresenceState;
  seq: number;
  at: number;
}

function h<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  attrs: Record<string, string | boolean | null | undefined> = {},
  ...children: Array<Node | string | null | undefined>
): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === false || value === null || value === undefined) continue;
    if (value === true) {
      node.setAttribute(key, "");
    } else {
      node.setAttribute(key, value);
    }
  }
  for (const child of children) {
    if (child === null || child === undefined) continue;
    node.append(child);
  }
  return node;
}

function clear(node: Element): void {
  while (node.firstChild) node.removeChild(node.firstChild);
}

function provenanceFor(runId: string | null, summary?: RunSummary | null): Provenance {
  if (summary && isProvenance(summary.provenance)) return summary.provenance;
  if (!runId) return "local";
  if (runId.startsWith("fixture-")) return "fixture";
  if (runId.startsWith("openjiuwen-scripted-auto-")) return "openjiuwen-scripted-auto";
  if (runId.startsWith("openjiuwen-scripted-")) return "openjiuwen-scripted";
  if (runId.startsWith("openjiuwen-live-")) return "openjiuwen-live";
  if (runId.startsWith("swarm-")) return "jiuwenswarm";
  return "local";
}

function provenanceLabel(provenance: Provenance): string {
  return PROVENANCE_LABELS[provenance] ?? PROVENANCE_LABELS.local;
}

function bubbleFor(snapshot: Snapshot): { text: string; isDefault: boolean } {
  const speech: Speech | null = snapshot.speech;
  if (speech && speech.text.trim().length > 0) {
    return { text: speech.text, isDefault: false };
  }
  return { text: STATE_BUBBLE[snapshot.state], isDefault: true };
}

function ageLabel(seconds: number): string {
  if (seconds < 1) return "just now";
  if (seconds < 60) return `${seconds}s ago`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ago`;
  return `${Math.floor(seconds / 3600)}h ago`;
}

function timeAgo(iso: string | null, now = Date.now()): string {
  if (!iso) return "unknown time";
  const parsed = Date.parse(iso);
  if (Number.isNaN(parsed)) return "unknown time";
  return ageLabel(Math.max(0, Math.floor((now - parsed) / 1000)));
}

function isWaiting(state: PresenceState): boolean {
  return state === "waiting_for_approval" || state === "waiting_for_input";
}

interface Freshness {
  text: string;
  stale: boolean;
  mode: "live" | "warn" | "closed" | "archived" | "muted";
}

function freshnessFor(
  snapshot: Snapshot,
  options: {
    isLive: boolean;
    closed: boolean;
    connection: ConnectionState;
    lastMessageAt: number;
    freshnessSeconds: number;
    now?: number;
  },
): Freshness {
  const now = options.now ?? Date.now();
  if (!options.isLive) {
    return { text: `Archived run · last update ${timeAgo(snapshot.updated_at, now)}`, stale: false, mode: "archived" };
  }
  if (options.connection === "reconnecting") {
    return { text: "Connection lost — reconnecting", stale: true, mode: "warn" };
  }
  if (options.connection === "connecting") {
    return { text: "Connecting…", stale: false, mode: "muted" };
  }
  if (options.closed) {
    const age = Math.max(0, Math.floor((now - options.lastMessageAt) / 1000));
    return { text: `Run complete · updated ${ageLabel(age)}`, stale: false, mode: "closed" };
  }
  const age = Math.max(0, Math.floor((now - options.lastMessageAt) / 1000));
  if (age >= options.freshnessSeconds) {
    return {
      text: `No update for ${age}s — last state: ${STATE_LABELS[snapshot.state].toLowerCase()}`,
      stale: true,
      mode: "warn",
    };
  }
  return { text: `Live · updated ${ageLabel(age)}`, stale: false, mode: "live" };
}

export class AvatarApp {
  private readonly root: HTMLElement;
  private config: ConfigResponse;
  private settings: DisplaySettings;
  private runs: RunSummary[] = [];
  private view: ViewName = "stage";
  private autoFollow = true;
  private selectedRunId: string | null = null;
  private selectedArchived: RunDetail | null = null;
  private liveRunId: string | null = null;
  private previousLiveId: string | null = null;
  private liveSnapshot: Snapshot = initialSnapshot();
  private liveClosed = false;
  private liveConnection: ConnectionState = "connecting";
  private liveLastMessageAt = Date.now();
  private liveTransitions: TransitionEntry[] = [];
  private liveBaselineSeq = -1;
  private subscription: Subscription | null = null;
  private historyRunId: string | null = null;
  private historyDetail: RunDetail | null = null;
  private historyLoading = false;
  private historyError: string | null = null;
  private replayIndex = -1;
  private replaySnapshot: Snapshot = initialSnapshot();
  private replayPlaying = false;
  private replaySpeed: 1 | 2 | 4 = 1;
  private replayTimer: number | null = null;
  private reducedMotion = false;
  private settingsOpen = false;
  private cornerOpen = false;
  private toastTimer: number | null = null;
  private refreshInFlight = false;

  private readonly stageFace: PresenceFace;
  private readonly cornerFace: PresenceFace;
  private readonly historyFace: PresenceFace;
  private readonly voice: VoiceController;

  // Shell elements
  private navLinks = new Map<ViewName, HTMLAnchorElement>();
  private runSelect!: HTMLSelectElement;
  private viewSections = new Map<ViewName, HTMLElement>();
  private settingsDialog!: HTMLDialogElement;
  private toast!: HTMLElement;

  // Stage elements
  private stageProvenance!: HTMLElement;
  private stageTitle!: HTMLElement;
  private stageFreshness!: HTMLElement;
  private stageStateLabel!: HTMLElement;
  private stageSpeech!: HTMLElement;
  private stageDetail!: HTMLElement;
  private stageNext!: HTMLElement;
  private stageRail!: HTMLElement;
  private stageChips!: HTMLElement;
  private stageStepsEmpty!: HTMLElement;
  private stageMeta!: HTMLElement;
  private stageDetails!: HTMLElement;
  private stageTransitions!: HTMLElement;
  private stageEmpty!: HTMLElement;
  private stageFigureMount!: HTMLElement;

  // Corner
  private cornerToggle!: HTMLButtonElement;
  private cornerDot!: HTMLElement;
  private cornerLabel!: HTMLElement;
  private cornerPanel!: HTMLElement;
  private cornerPanelTitle!: HTMLElement;
  private cornerPanelSpeech!: HTMLElement;
  private cornerPanelDetail!: HTMLElement;
  private cornerPanelChips!: HTMLElement;
  private cornerPanelFreshness!: HTMLElement;
  private cornerPanelProvenance!: HTMLElement;

  // History
  private historyList!: HTMLElement;
  private historyClearButton!: HTMLButtonElement;
  private replayEmpty!: HTMLElement;
  private replayBody!: HTMLElement;
  private replayBannerTitle!: HTMLElement;
  private replayBannerProvenance!: HTMLElement;
  private replayStateLabel!: HTMLElement;
  private replaySpeech!: HTMLElement;
  private replayDetail!: HTMLElement;
  private replayChips!: HTMLElement;
  private replaySegments!: HTMLElement;
  private replayScrubber!: HTMLInputElement;
  private replayPosition!: HTMLElement;
  private replayPlayButton!: HTMLButtonElement;
  private replaySpeedSelect!: HTMLSelectElement;
  private replayMeta!: HTMLElement;
  private replayFigureMount!: HTMLElement;

  // Embed
  private embedPreview!: HTMLElement;
  private embedSnippet!: HTMLElement;
  private embedNote!: HTMLElement;
  private embedEmpty!: HTMLElement;
  private embedKey = "";

  // Settings controls
  private skinInputs: HTMLInputElement[] = [];
  private calmInput!: HTMLInputElement;
  private voiceInput!: HTMLInputElement;
  private voiceEnv!: HTMLElement;
  private reducedStatus!: HTMLElement;

  constructor(root: HTMLElement, config: ConfigResponse) {
    this.root = root;
    this.config = config;
    this.settings = loadSettings();
    this.settings.skin = SKIN_IDS.includes(this.settings.skin) ? this.settings.skin : "orbit";
    this.voice = new VoiceController((level) => {
      this.stageFace.setMouth(level);
      this.cornerFace.setMouth(level);
    });
    const media = this.reducedMotionQuery();
    this.reducedMotion = media?.matches ?? false;
    this.stageFace = new PresenceFace(this.settings.skin, { calm: this.isCalm() });
    this.cornerFace = new PresenceFace(this.settings.skin, { calm: this.isCalm() });
    this.historyFace = new PresenceFace(this.settings.skin, { calm: this.isCalm() });
    this.buildShell();
    this.bindGlobal();
    this.applySettingsToUi();
    this.renderAll();
  }

  private reducedMotionQuery(): MediaQueryList | null {
    if (typeof window.matchMedia !== "function") return null;
    try {
      return window.matchMedia("(prefers-reduced-motion: reduce)");
    } catch {
      return null;
    }
  }

  private isCalm(): boolean {
    return this.settings.calm || this.reducedMotion;
  }

  // ------------------------------------------------------------------ shell

  private buildShell(): void {
    clear(this.root);
    const header = h("header", { class: "topbar" });
    const brand = h("a", { class: "brand", href: "/", "data-nav": "stage" });
    const logo = h("span", { class: "brand-mark" });
    logo.append(parseStaticSvg(LOGO_SVG));
    brand.append(logo, h("span", { class: "brand-name" }, "Avatar"), h("span", { class: "brand-tag" }, "runtime presence"));
    brand.addEventListener("click", (event) => this.onNavClick(event, "stage"));

    const nav = h("nav", { class: "main-nav", "aria-label": "Primary" });
    const navDefs: Array<[ViewName, string, string]> = [
      ["stage", "Stage", "/"],
      ["history", "History", "/history"],
      ["embed", "Embed", "/embed"],
    ];
    for (const [view, label, href] of navDefs) {
      const link = h("a", { href, class: "nav-link", "data-nav": view }, label);
      link.addEventListener("click", (event) => this.onNavClick(event, view));
      this.navLinks.set(view, link);
      nav.append(link);
    }

    const controls = h("div", { class: "topbar-controls" });
    this.runSelect = h("select", { class: "run-select", "aria-label": "Choose a run" });
    this.runSelect.addEventListener("change", () => {
      const value = this.runSelect.value;
      if (!value) return;
      if (this.view === "history") {
        window.history.pushState({}, "", `/history?run=${encodeURIComponent(value)}`);
        void this.loadHistoryRun(value);
      } else {
        void this.selectRun(value, true);
      }
    });
    const settingsButton = h("button", { class: "btn btn-ghost", type: "button", id: "settings-button" }, "Settings");
    settingsButton.addEventListener("click", () => this.openSettings());
    controls.append(h("label", { class: "run-picker" }, h("span", { class: "sr-only" }, "Run"), this.runSelect), settingsButton);
    header.append(brand, nav, controls);

    const main = h("main", { class: "app-main", id: "main" });
    const stage = this.buildStage();
    const history = this.buildHistory();
    const embed = this.buildEmbed();
    this.viewSections.set("stage", stage);
    this.viewSections.set("history", history);
    this.viewSections.set("embed", embed);
    main.append(stage, history, embed);

    this.buildCorner();
    this.buildSettingsDialog();
    this.toast = h("div", { class: "toast", role: "status", "aria-live": "polite", hidden: true });
    this.root.append(header, main, this.cornerToggle, this.cornerPanel, this.toast);
    document.body.append(this.settingsDialog);
  }

  private onNavClick(event: MouseEvent, view: ViewName): void {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0) return;
    event.preventDefault();
    this.navigate(view === "stage" ? "/" : `/${view}`);
  }

  private navigate(path: string): void {
    if (window.location.pathname + window.location.search !== path) {
      window.history.pushState({}, "", path);
    }
    this.applyRoute();
  }

  private buildStage(): HTMLElement {
    const section = h("section", { class: "view view-stage", id: "view-stage", "aria-labelledby": "stage-heading" });
    const head = h("div", { class: "page-head" });
    head.append(
      h("div", {}, h("p", { class: "eyebrow" }, "openJiuwen / runtime presence"), h("h1", { id: "stage-heading" }, "Stage"),
        h("p", { class: "lede" }, "What the agent last reported, when it needs a person, and where that decision is made. Avatar observes; it never approves or executes.")),
    );
    const meta = h("div", { class: "run-meta" });
    this.stageProvenance = h("span", { class: "badge badge-provenance" });
    this.stageTitle = h("span", { class: "run-title" });
    this.stageFreshness = h("span", { class: "freshness" });
    meta.append(this.stageProvenance, this.stageTitle, this.stageFreshness);
    head.append(meta);
    section.append(head);

    const grid = h("div", { class: "stage-grid" });
    const left = h("div", { class: "stage-primary" });
    const figureCard = h("div", { class: "stage-card" });
    const figureWrap = h("div", { class: "stage-figure" });
    this.stageFigureMount = figureWrap;
    figureWrap.append(this.stageFace.root);
    figureCard.append(figureWrap);

    const stateBlock = h("div", { class: "stage-state-block" });
    stateBlock.append(
      h("p", { class: "eyebrow" }, "What the agent is doing"),
      this.stageStateLabel = h("h2", { class: "stage-state-label", id: "stage-state-label" }, "Idle"),
      this.stageSpeech = h("p", { class: "speech-bubble", id: "stage-speech" }, STATE_BUBBLE.idle),
      this.stageDetail = h("p", { class: "stage-detail" }),
      this.stageNext = h("p", { class: "stage-next", hidden: true }),
    );
    figureCard.append(stateBlock);
    left.append(figureCard);

    this.stageRail = h("ol", { class: "state-rail", "aria-label": "Presence states" });
    for (const state of STATES) {
      const item = h("li", { class: "state-pill", "data-state": state }, STATE_SHORT[state]);
      item.title = STATE_LABELS[state];
      this.stageRail.append(item);
    }
    left.append(h("div", { class: "panel rail-panel" }, h("div", { class: "panel-heading" }, h("h2", {}, "State path"), h("span", { class: "hint" }, "highlighted = current")), this.stageRail));
    grid.append(left);

    const right = h("div", { class: "stage-side" });
    this.stageEmpty = h("div", { class: "panel empty-callout", id: "empty-callout" });
    this.stageEmpty.append(
      h("p", { class: "eyebrow" }, "Quick start"),
      h("h2", {}, "Start a run"),
      h("p", {}, "Stream a deterministic fixture run — no model, key, or network needed."),
      h("pre", { class: "snippet" }, "uv run avatar demo --serve"),
      h("p", { class: "hint" }, "Open http://127.0.0.1:8790. Or run `uv run avatar serve` and `uv run avatar demo` in two terminals."),
      h("p", { class: "hint" }, "Real agent: uv run avatar-adapter openjiuwen --help"),
    );

    const stepsPanel = h("div", { class: "panel" });
    stepsPanel.append(h("div", { class: "panel-heading" }, h("h2", {}, "Runtime steps"), h("span", { class: "hint" }, "tool & step events")));
    this.stageChips = h("ul", { class: "chip-list", id: "stage-chips" });
    this.stageStepsEmpty = h("p", { class: "muted" }, "No tool or step yet.");
    stepsPanel.append(this.stageChips, this.stageStepsEmpty);

    const runPanel = h("div", { class: "panel" });
    runPanel.append(h("div", { class: "panel-heading" }, h("h2", {}, "Run context"), h("span", { class: "hint" }, "source · freshness")));
    this.stageMeta = h("dl", { class: "run-facts" });
    runPanel.append(this.stageMeta);

    const details = h("details", { class: "run-details" });
    details.append(h("summary", {}, "Details (mood, reactions, source)"), this.stageDetails = h("div", { class: "details-body" }));
    runPanel.append(details);

    const transitionsPanel = h("div", { class: "panel" });
    transitionsPanel.append(h("div", { class: "panel-heading" }, h("h2", {}, "State trail"), h("span", { class: "hint" }, "this run")));
    this.stageTransitions = h("ol", { class: "mini-timeline" });
    transitionsPanel.append(this.stageTransitions);

    right.append(this.stageEmpty, stepsPanel, runPanel, transitionsPanel);
    grid.append(right);
    section.append(grid);
    return section;
  }

  private buildCorner(): void {
    this.cornerToggle = h("button", {
      class: "corner-toggle",
      type: "button",
      "aria-expanded": "false",
      "aria-controls": "corner-panel",
      "aria-label": "Open presence details. State: idle.",
    });
    const mini = h("span", { class: "corner-face" });
    mini.append(this.cornerFace.root);
    const text = h("span", { class: "corner-text" });
    this.cornerDot = h("span", { class: "corner-dot", "aria-hidden": "true" });
    this.cornerLabel = h("span", { class: "corner-label" }, "Idle");
    text.append(h("span", { class: "corner-title" }, "Avatar"), this.cornerLabel);
    this.cornerToggle.append(mini, text, this.cornerDot);
    this.cornerToggle.addEventListener("click", () => this.setCornerOpen(!this.cornerOpen));

    this.cornerPanel = h("aside", { class: "corner-panel", id: "corner-panel", "aria-label": "Presence details", hidden: true });
    const header = h("div", { class: "corner-panel-head" });
    this.cornerPanelTitle = h("strong", {}, "Idle");
    const close = h("button", { class: "icon-btn", type: "button", "aria-label": "Close presence details" }, "×");
    close.addEventListener("click", () => this.setCornerOpen(false));
    header.append(this.cornerPanelTitle, close);
    this.cornerPanelSpeech = h("p", { class: "corner-panel-speech" });
    this.cornerPanelDetail = h("p", { class: "corner-panel-detail" });
    this.cornerPanelChips = h("ul", { class: "chip-list chip-list-compact" });
    this.cornerPanelFreshness = h("p", { class: "corner-panel-freshness" });
    this.cornerPanelProvenance = h("span", { class: "badge badge-provenance" });
    this.cornerPanel.append(header, this.cornerPanelSpeech, this.cornerPanelDetail, this.cornerPanelChips, this.cornerPanelFreshness, this.cornerPanelProvenance);
  }

  private setCornerOpen(open: boolean): void {
    this.cornerOpen = open;
    this.cornerPanel.hidden = !open;
    this.cornerToggle.setAttribute("aria-expanded", String(open));
  }

  private buildSettingsDialog(): void {
    this.settingsDialog = h("dialog", { class: "settings-dialog", id: "settings-dialog", "aria-labelledby": "settings-title" });
    const form = h("form", { method: "dialog", class: "settings-form" });
    form.append(
      h("div", { class: "dialog-head" }, h("h2", { id: "settings-title" }, "Display settings"), h("p", { class: "hint" }, "Stored only in this browser. No account, no telemetry.")),
    );

    const skinFieldset = h("fieldset", { class: "field-group" });
    skinFieldset.append(h("legend", {}, "Skin"));
    for (const skin of SKINS) {
      const input = h("input", { type: "radio", name: "skin", value: skin.id, id: `skin-${skin.id}` });
      input.addEventListener("change", () => {
        if (input.checked) {
          this.settings.skin = skin.id;
          this.commitSettings();
        }
      });
      this.skinInputs.push(input);
      const label = h("label", { class: "choice", for: `skin-${skin.id}` });
      const preview = h("span", { class: "choice-preview", "data-skin": skin.id, "aria-hidden": "true" });
      const previewFace = new PresenceFace(skin.id, { calm: true });
      previewFace.setState("idle");
      preview.append(previewFace.root);
      label.append(input, preview, h("span", {}, h("strong", {}, skin.name), h("small", {}, skin.tagline)));
      skinFieldset.append(label);
    }
    form.append(skinFieldset);

    const calmLabel = h("label", { class: "toggle-row" });
    this.calmInput = h("input", { type: "checkbox", id: "calm-toggle" });
    this.calmInput.addEventListener("change", () => {
      this.settings.calm = this.calmInput.checked;
      this.commitSettings();
    });
    calmLabel.append(this.calmInput, h("span", {}, h("strong", {}, "Calm mode"), h("small", {}, "Static poses, no reactions, no looping motion.")));
    form.append(calmLabel);
    this.reducedStatus = h("p", { class: "notice notice-muted", id: "reducedStatus" });
    form.append(this.reducedStatus);

    const voiceLabel = h("label", { class: "toggle-row" });
    this.voiceInput = h("input", { type: "checkbox", id: "voice-toggle" });
    this.voiceInput.addEventListener("change", () => {
      this.settings.voice = this.voiceInput.checked;
      this.commitSettings();
    });
    voiceLabel.append(this.voiceInput, h("span", {}, h("strong", {}, "Voice (optional)"), h("small", {}, "Speaks final answers for the live stage run. Off by default.")));
    form.append(voiceLabel);
    this.voiceEnv = h("p", { class: "notice notice-muted" });
    form.append(this.voiceEnv);
    form.append(
      h("p", { class: "fine-print" },
        "Voice uses your browser/OS speech engine; some voices may send the final text to that provider. Local voices are preferred. ",
        "Mouth movement is timed to speech events, not analysed audio — browsers do not expose synthesized audio.",
      ),
    );
    const actions = h("div", { class: "dialog-actions" });
    const close = h("button", { class: "btn btn-primary", type: "submit" }, "Done");
    actions.append(close);
    form.append(actions);
    this.settingsDialog.append(form);
    this.settingsDialog.addEventListener("close", () => {
      this.settingsOpen = false;
    });
    this.settingsDialog.addEventListener("click", (event) => {
      if (event.target === this.settingsDialog) this.settingsDialog.close();
    });
  }

  private buildHistory(): HTMLElement {
    const section = h("section", { class: "view view-history", id: "view-history", "aria-labelledby": "history-heading", hidden: true });
    const head = h("div", { class: "page-head" });
    head.append(
      h("div", {}, h("p", { class: "eyebrow" }, "Timeline / exact replay"), h("h1", { id: "history-heading" }, "History"),
        h("p", { class: "lede" }, "Replay archived runtime presence, message by message. Replay is historical: no live stream and no voice.")),
    );
    section.append(head);
    const layout = h("div", { class: "history-layout" });
    const listPanel = h("div", { class: "panel history-list-panel" });
    const listHead = h("div", { class: "panel-heading" });
    listHead.append(h("h2", {}, "Recent runs"), this.historyClearButton = h("button", { class: "btn btn-small btn-ghost", type: "button" }, "Delete all"));
    this.historyClearButton.addEventListener("click", () => void this.clearAllRuns());
    listPanel.append(listHead, h("p", { class: "hint" }, "Replay is historical: voice is off and reactions only play as you step."), this.historyList = h("ul", { class: "history-list" }));

    const replayPanel = h("div", { class: "replay-panel" });
    this.replayEmpty = h("div", { class: "panel empty-state" }, h("h2", {}, "Choose a run to replay"), h("p", { class: "muted" }, "Each run replays its state, speech, chips, and reactions from the local archive."));
    this.replayBody = h("div", { class: "replay-body", hidden: true });
    const banner = h("div", { class: "replay-banner", role: "note" });
    banner.append(h("span", { class: "replay-stamp" }, "Replay — historical run"), h("strong", {}, ""), this.replayBannerTitle = h("span", { class: "replay-title" }), this.replayBannerProvenance = h("span", { class: "badge badge-provenance" }));
    const replayGrid = h("div", { class: "replay-grid" });
    const replayStage = h("div", { class: "replay-stage panel" });
    const figure = h("div", { class: "replay-figure" });
    this.replayFigureMount = figure;
    figure.append(this.historyFace.root);
    this.replayStateLabel = h("h2", { class: "replay-state-label" }, "Idle");
    this.replaySpeech = h("p", { class: "speech-bubble" }, STATE_BUBBLE.idle);
    this.replayDetail = h("p", { class: "stage-detail" });
    replayStage.append(figure, this.replayStateLabel, this.replaySpeech, this.replayDetail);

    const replaySide = h("div", { class: "replay-side" });
    const controls = h("div", { class: "panel replay-controls" });
    controls.append(h("div", { class: "panel-heading" }, h("h2", {}, "Replay"), h("span", { class: "hint" }, "stored messages")));
    const buttons = h("div", { class: "replay-buttons" });
    const prev = h("button", { class: "btn btn-ghost", type: "button", "aria-label": "Previous step" }, "‹ Prev");
    prev.addEventListener("click", () => this.replayStep(-1, false));
    this.replayPlayButton = h("button", { class: "btn btn-primary", type: "button" }, "Play");
    this.replayPlayButton.addEventListener("click", () => this.toggleReplay());
    const next = h("button", { class: "btn btn-ghost", type: "button", "aria-label": "Next step" }, "Next ›");
    next.addEventListener("click", () => this.replayStep(1, true));
    buttons.append(prev, this.replayPlayButton, next);
    this.replayScrubber = h("input", { type: "range", class: "scrubber", min: "-1", max: "-1", step: "1", value: "-1", "aria-label": "Replay position" });
    this.replayScrubber.addEventListener("input", () => {
      this.pauseReplay();
      this.replaySetIndex(Number(this.replayScrubber.value), false);
    });
    this.replayPosition = h("p", { class: "replay-position" }, "Event 0 of 0");
    this.replaySpeedSelect = h("select", { class: "run-select", "aria-label": "Replay speed" });
    for (const speed of [1, 2, 4]) {
      this.replaySpeedSelect.append(h("option", { value: String(speed) }, `${speed}×`));
    }
    this.replaySpeedSelect.addEventListener("change", () => {
      const value = Number(this.replaySpeedSelect.value);
      this.replaySpeed = value === 2 || value === 4 ? value : 1;
      if (this.replayPlaying) {
        this.pauseReplay();
        this.startReplayTimer();
      }
    });
    const controlRow = h("div", { class: "replay-row" }, this.replayPosition, h("label", { class: "speed-label" }, "Speed ", this.replaySpeedSelect));
    controls.append(buttons, this.replayScrubber, controlRow, this.replayMeta = h("p", { class: "muted replay-meta" }));

    const segmentsPanel = h("div", { class: "panel" });
    segmentsPanel.append(h("div", { class: "panel-heading" }, h("h2", {}, "State changes"), h("span", { class: "hint" }, "jump to a step")));
    this.replaySegments = h("ol", { class: "segment-list" });
    segmentsPanel.append(this.replaySegments);

    const chipsPanel = h("div", { class: "panel" });
    chipsPanel.append(h("div", { class: "panel-heading" }, h("h2", {}, "Steps at this step"), h("span", { class: "hint" }, "chips")));
    this.replayChips = h("ul", { class: "chip-list replay-chips" });
    chipsPanel.append(this.replayChips);
    replaySide.append(controls, segmentsPanel, chipsPanel);
    replayGrid.append(replayStage, replaySide);
    this.replayBody.append(banner, replayGrid);
    replayPanel.append(this.replayEmpty, this.replayBody);
    layout.append(listPanel, replayPanel);
    section.append(layout);
    return section;
  }

  private buildEmbed(): HTMLElement {
    const section = h("section", { class: "view view-embed", id: "view-embed", "aria-labelledby": "embed-heading", hidden: true });
    const head = h("div", { class: "page-head" });
    head.append(
      h("div", {}, h("p", { class: "eyebrow" }, "Embed / read-only status"), h("h1", { id: "embed-heading" }, "Embed"),
        h("p", { class: "lede" }, "<avatar-presence> is a read-only runtime-status component for any page you control. It reads one run over SSE in an isolated Shadow DOM.")),
    );
    section.append(head);
    const layout = h("div", { class: "embed-layout" });
    const previewPanel = h("div", { class: "panel embed-preview-panel" });
    previewPanel.append(h("div", { class: "panel-heading" }, h("h2", {}, "Live preview"), h("span", { class: "hint" }, "real component · live run")));
    this.embedPreview = h("div", { class: "embed-preview" });
    this.embedPreview.append(
      h("div", { class: "embed-mock-toolbar" }, h("span", {}, "Your app"), h("span", { class: "mock-dots" }, "● ● ●")),
      this.embedEmpty = h("p", { class: "muted embed-empty" }, "Start a run to see the widget live."),
    );
    previewPanel.append(this.embedPreview);
    layout.append(previewPanel);

    const codePanel = h("div", { class: "panel embed-code-panel" });
    codePanel.append(h("div", { class: "panel-heading" }, h("h2", {}, "Snippet"), h("span", { class: "hint" }, "copy into your page")));
    this.embedSnippet = h("pre", { class: "snippet", id: "embed-snippet" });
    this.embedNote = h("p", { class: "notice notice-muted" });
    codePanel.append(this.embedSnippet, this.embedNote);
    const attrs = h("table", { class: "attr-table" });
    attrs.append(h("thead", {}, h("tr", {}, h("th", {}, "Attribute"), h("th", {}, "Values"), h("th", {}, "Meaning"))));
    const rows: Array<[string, string, string]> = [
      ["run-id", "run identifier", "The run to display (required)."],
      ["mode", "corner · stage · inline", "Layout inside the host page; default corner."],
      ["skin", "orbit · mira", "Character art; default orbit. Unknown values fall back to orbit."],
      ["calm", "boolean attribute", "Static poses and no reactions."],
    ];
    const tbody = h("tbody");
    for (const [name, values, meaning] of rows) {
      tbody.append(h("tr", {}, h("td", {}, h("code", {}, name)), h("td", {}, h("code", {}, values)), h("td", {}, meaning)));
    }
    attrs.append(tbody);
    codePanel.append(h("h3", {}, "Attributes"), attrs);
    codePanel.append(h("h3", {}, "How loading works"), h("p", { class: "hint" }, "The component takes its server origin from the script URL that loaded it, never from an arbitrary src attribute. Pages served by Avatar work out of the box. A different origin is allowed only when the operator lists its exact origin in AVATAR_EMBED_ORIGINS; access is read-only and never includes approve/answer controls."));
    layout.append(codePanel);
    section.append(layout);
    return section;
  }

  // ------------------------------------------------------------------ routing & boot

  async boot(): Promise<void> {
    this.applyRoute();
    await this.refreshRuns();
    window.setInterval(() => this.onTick(), 1000);
    window.setInterval(() => void this.refreshRuns(), 2500);
  }

  private applyRoute(): void {
    const path = window.location.pathname.replace(/\/+$/, "") || "/";
    const params = new URLSearchParams(window.location.search);
    this.pauseReplay();
    if (path === "/history" || path.startsWith("/history/")) {
      this.view = "history";
      this.autoFollow = false;
      const runFromPath = path.startsWith("/history/") ? path.slice("/history/".length) : null;
      const runParam = params.get("run") ?? runFromPath;
      this.voice.cancel();
      if (runParam) {
        if (runParam !== this.historyRunId) void this.loadHistoryRun(runParam);
      } else {
        this.historyRunId = null;
        this.historyDetail = null;
        this.historyError = null;
        this.historyLoading = false;
      }
    } else if (path === "/embed") {
      this.view = "embed";
      const runParam = params.get("run");
      if (runParam) {
        this.autoFollow = false;
        void this.selectRun(runParam, false);
      } else {
        this.autoFollow = true;
      }
    } else {
      this.view = "stage";
      const runParam = params.get("run");
      if (runParam) {
        this.autoFollow = false;
        void this.selectRun(runParam, false);
      } else {
        this.autoFollow = true;
      }
    }
    this.renderAll();
  }

  private bindGlobal(): void {
    window.addEventListener("popstate", () => this.applyRoute());
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && this.cornerOpen) {
        this.setCornerOpen(false);
        this.cornerToggle.focus();
      }
    });
    const media = this.reducedMotionQuery();
    const onChange = (event: MediaQueryListEvent): void => {
      this.reducedMotion = event.matches;
      this.commitSettings();
    };
    if (media?.addEventListener) {
      media.addEventListener("change", onChange);
    }
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "hidden") {
        this.voice.cancel();
        this.pauseReplay();
      }
    });
    window.addEventListener("beforeunload", () => {
      this.subscription?.close();
      this.voice.cancel();
    });
  }

  // ------------------------------------------------------------------ live data

  private desiredLiveId(): string | null {
    return this.runs.length > 0 ? (this.runs[0]?.run_id ?? null) : null;
  }

  private async refreshRuns(): Promise<void> {
    if (this.refreshInFlight) return;
    this.refreshInFlight = true;
    try {
      const response = await listRuns();
      this.runs = response.runs;
      const desired = this.desiredLiveId();
      if (desired !== this.liveRunId) {
        this.switchLive(desired);
        if (this.autoFollow) {
          this.selectedRunId = desired;
          this.selectedArchived = null;
        }
      } else if (this.autoFollow && this.selectedRunId === null) {
        this.selectedRunId = desired;
      }
      this.updateRunSelect();
      if (this.view === "history") this.renderHistoryList();
      if (this.view === "embed") this.renderEmbed();
      if (this.view === "stage") this.renderStage();
      this.renderCorner();
      if (this.selectedRunId && this.selectedRunId !== this.liveRunId && this.selectedArchived?.run_id !== this.selectedRunId) {
        void this.loadSelectedArchived(this.selectedRunId);
      }
    } catch (error) {
      if (!this.liveRunId) {
        this.liveConnection = "reconnecting";
        this.renderAll();
      }
      if (error instanceof ApiError && error.code === "unreachable") {
        // Keep the last rendered state; freshness/connection indicator explains the gap.
      }
    } finally {
      this.refreshInFlight = false;
    }
  }

  private switchLive(runId: string | null): void {
    this.subscription?.close();
    this.subscription = null;
    this.previousLiveId = this.liveRunId;
    this.liveRunId = runId;
    this.liveSnapshot = initialSnapshot();
    this.liveClosed = false;
    this.liveConnection = runId ? "connecting" : "closed";
    this.liveTransitions = [];
    this.liveBaselineSeq = -1;
    this.liveLastMessageAt = Date.now();
    this.voice.resetForRun();
    if (runId) {
      this.subscription = subscribeToRun(runId, {
        onHello: (hello) => {
          if (this.liveRunId !== runId) return;
          this.liveBaselineSeq = Math.max(this.liveBaselineSeq, hello.last_seq);
          this.voice.setBaselineSeq(hello.last_seq);
          this.liveLastMessageAt = Date.now();
          this.liveClosed = hello.closed;
          this.liveConnection = hello.closed ? "closed" : "live";
          this.renderLive();
        },
        onMessage: (message) => this.onLiveMessage(runId, message),
        onBye: () => {
          if (this.liveRunId !== runId) return;
          this.liveClosed = true;
          this.liveConnection = "closed";
          this.liveLastMessageAt = Date.now();
          this.renderLive();
          void this.refreshRuns();
        },
        onConnection: (state) => {
          if (this.liveRunId !== runId) return;
          if (this.liveConnection !== state) {
            this.liveConnection = state;
            this.renderLive();
          }
        },
      });
    }
    this.updateRunSelect();
    this.renderAll();
  }

  private onLiveMessage(runId: string, message: PresenceMessage): void {
    if (this.liveRunId !== runId) return;
    let next: Snapshot;
    let applied: boolean;
    try {
      const result = applyIfCurrent(this.liveSnapshot, message);
      next = result.snapshot;
      applied = result.applied;
    } catch {
      return;
    }
    if (!applied) return;
    const previousState = this.liveSnapshot.state;
    this.liveSnapshot = next;
    this.liveLastMessageAt = Date.now();
    const isLiveDelta = message.seq > this.liveBaselineSeq;
    if (message.type === "presence" && (this.liveTransitions.length === 0 || previousState !== next.state)) {
      this.liveTransitions.push({ state: next.state, seq: message.seq, at: Date.now() });
      if (this.liveTransitions.length > 8) this.liveTransitions.shift();
    }
    if (isLiveDelta) {
      this.voice.maybeSpeak(next, this.voiceAllowed());
    }
    this.renderLive(message, isLiveDelta && Boolean(message.reaction));
  }

  private renderLive(message?: PresenceMessage, animateReaction = true): void {
    if (this.view === "stage") this.renderStage(message, animateReaction);
    this.renderCorner();
    if (this.view === "embed") this.renderEmbed();
    this.updateTitle();
  }

  private updateRunSelect(): void {
    clear(this.runSelect);
    if (this.runs.length === 0) {
      this.runSelect.append(h("option", { value: "" }, "No runs yet"));
      this.runSelect.disabled = true;
      return;
    }
    this.runSelect.disabled = false;
    if (this.view === "history") {
      this.runSelect.append(h("option", { value: "" }, "Choose a run"));
    }
    for (const run of this.runs) {
      const label = `${run.title} · ${STATE_LABELS[run.state] ?? run.state}`;
      this.runSelect.append(h("option", { value: run.run_id }, label));
    }
    this.runSelect.value = this.view === "history"
      ? (this.historyRunId ?? "")
      : (this.selectedRunId ?? this.liveRunId ?? "");
  }

  private async selectRun(runId: string, fromUser: boolean): Promise<void> {
    this.selectedRunId = runId;
    this.autoFollow = runId === this.desiredLiveId();
    if (runId === this.liveRunId) {
      this.selectedArchived = null;
    } else {
      await this.loadSelectedArchived(runId);
    }
    if (fromUser) {
      const base = this.view === "history" ? "/history" : this.view === "embed" ? "/embed" : "/";
      const url = this.autoFollow ? base : `${base}?run=${encodeURIComponent(runId)}`;
      if (window.location.pathname + window.location.search !== url) {
        window.history.pushState({}, "", url);
      }
    }
    this.updateRunSelect();
    this.renderAll();
  }

  private async loadSelectedArchived(runId: string): Promise<void> {
    try {
      const detail = await getRun(runId);
      if (this.selectedRunId === runId) {
        this.selectedArchived = detail;
        if (this.view === "stage") this.renderStage();
      }
    } catch {
      if (this.selectedRunId === runId && this.view === "stage") {
        this.selectedArchived = null;
        this.renderStage();
      }
    }
  }

  // ------------------------------------------------------------------ render

  private renderAll(): void {
    for (const [name, section] of this.viewSections) {
      section.hidden = name !== this.view;
    }
    for (const [name, link] of this.navLinks) {
      if (name === this.view) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    }
    this.updateRunSelect();
    this.renderStage();
    this.renderHistoryList();
    this.renderHistory();
    this.renderEmbed();
    this.renderCorner();
    this.updateTitle();
  }

  private stageSelection(): StageSelection | null {
    if (this.selectedRunId && this.selectedRunId !== this.liveRunId) {
      const detail = this.selectedArchived;
      if (!detail || detail.run_id !== this.selectedRunId) return null;
      return {
        snapshot: detail.snapshot,
        provenance: detail.provenance,
        title: detail.summary.title,
        seq: detail.snapshot.seq,
        isLive: false,
      };
    }
    if (!this.liveRunId) return null;
    const summary = this.runs.find((run) => run.run_id === this.liveRunId);
    return {
      snapshot: this.liveSnapshot,
      provenance: provenanceFor(this.liveRunId, summary),
      title: this.liveSnapshot.run_title ?? summary?.title ?? this.liveRunId,
      seq: this.liveSnapshot.seq,
      isLive: true,
    };
  }

  private liveFreshness(now = Date.now()): Freshness {
    return freshnessFor(this.liveSnapshot, {
      isLive: true,
      closed: this.liveClosed,
      connection: this.liveConnection,
      lastMessageAt: this.liveLastMessageAt,
      freshnessSeconds: this.config.freshness_seconds,
      now,
    });
  }

  private renderStage(message?: PresenceMessage, animateReaction = false): void {
    const selection = this.stageSelection();
    const snapshot = selection?.snapshot ?? initialSnapshot();
    const isLive = selection ? selection.isLive : true;
    const fresh: Freshness = selection && !selection.isLive
      ? freshnessFor(snapshot, { isLive: false, closed: true, connection: "closed", lastMessageAt: 0, freshnessSeconds: this.config.freshness_seconds })
      : this.liveFreshness();
    const showEmpty = this.runs.length === 0 && !selection;

    this.stageEmpty.hidden = !showEmpty;
    this.stageProvenance.textContent = provenanceLabel(selection?.provenance ?? "local");
    this.stageProvenance.dataset.provenance = selection?.provenance ?? "local";
    this.stageTitle.textContent = selection?.title ?? "No run yet";
    this.stageFreshness.textContent = fresh.text;
    this.stageFreshness.dataset.mode = fresh.mode;

    this.stageFace.root.hidden = false;
    this.stageFace.setCalm(this.isCalm());
    this.stageFace.setStale(isLive && fresh.stale);
    this.stageFace.update(snapshot, {
      animateReaction: isLive && animateReaction && Boolean(message?.reaction),
      calm: this.isCalm(),
    });

    this.stageStateLabel.textContent = STATE_LABELS[snapshot.state];
    this.stageStateLabel.dataset.state = snapshot.state;
    const bubble = bubbleFor(snapshot);
    this.stageSpeech.textContent = bubble.text;
    this.stageSpeech.classList.toggle("is-default", bubble.isDefault);
    this.stageSpeech.dataset.state = snapshot.state;
    this.stageDetail.textContent = snapshot.detail ?? (showEmpty ? "Start a demo run to feed the stage." : "No further detail reported.");
    this.stageDetail.classList.toggle("is-muted", !snapshot.detail);
    const next = NEXT_STEP[snapshot.state];
    this.stageNext.hidden = !next || !selection;
    this.stageNext.textContent = next ?? "";
    this.stageNext.dataset.state = snapshot.state;

    for (const pill of Array.from(this.stageRail.querySelectorAll<HTMLElement>(".state-pill"))) {
      const active = pill.dataset.state === snapshot.state;
      pill.classList.toggle("is-active", active);
      if (active) pill.setAttribute("aria-current", "step");
      else pill.removeAttribute("aria-current");
    }

    this.renderChips(this.stageChips, snapshot);
    this.stageStepsEmpty.hidden = snapshot.chips.length > 0;

    this.renderRunFacts(snapshot, selection, fresh, showEmpty);
    this.renderDetails(snapshot);
    this.renderTransitions(selection);
  }

  private renderChips(list: HTMLElement, snapshot: Snapshot): void {
    clear(list);
    for (const chip of snapshot.chips) {
      const item = h("li", { class: "chip", "data-kind": chip.kind, "data-status": chip.status });
      item.append(
        h("span", { class: "chip-kind" }, chip.kind),
        h("span", { class: "chip-label" }, chip.label),
        h("span", { class: "chip-status" }, chip.status),
      );
      if (chip.detail) item.append(h("span", { class: "chip-detail" }, chip.detail));
      list.append(item);
    }
  }

  private renderRunFacts(snapshot: Snapshot, selection: StageSelection | null, fresh: Freshness, showEmpty: boolean): void {
    clear(this.stageMeta);
    if (!selection) {
      this.stageMeta.append(h("p", { class: "muted" }, "Nothing has been streamed yet."));
      return;
    }
    const rows: Array<[string, string]> = [
      ["Run", selection.title],
      ["Run id", selection.isLive ? (this.liveRunId ?? "—") : (this.selectedArchived?.run_id ?? "—")],
      ["Source", provenanceLabel(selection.provenance)],
      ["Updated", selection.isLive ? fresh.text : timeAgo(snapshot.updated_at)],
      ["Events", String(snapshot.messages)],
      ["Closed", snapshot.closed ? (snapshot.bye_reason ? `yes (${snapshot.bye_reason})` : "yes") : "no"],
    ];
    if (showEmpty) return;
    for (const [label, value] of rows) {
      this.stageMeta.append(h("div", { class: "fact" }, h("dt", {}, label), h("dd", {}, value)));
    }
  }

  private renderDetails(snapshot: Snapshot): void {
    clear(this.stageDetails);
    const block = (title: string, value: string): HTMLElement =>
      h("div", { class: "detail-block" }, h("h3", {}, title), h("p", {}, value));
    const moods = snapshot.mood.length > 0 ? snapshot.mood.join(", ") : "None reported";
    const recent = snapshot.reactions.slice(-5).map((record) => `${record.name} (#${record.seq})`).join(", ");
    const source = snapshot.source
      ? `${snapshot.source.adapter}${snapshot.source.event ? ` · ${snapshot.source.event}` : ""}`
      : "Not reported";
    const reactionList = snapshot.reactions.filter((r) => r.seq > 0 || snapshot.reactions.length <= 5).slice(-5);
    this.stageDetails.append(
      block("Mood", moods),
      block("Recent reactions", recent || "None yet"),
      block("Last reaction", snapshot.reaction ? `${snapshot.reaction.name} (seq ${snapshot.reaction.seq})` : "None"),
      block("Reported source", source),
      block("What this state means", STATE_EXPLANATION[snapshot.state]),
      block("State history count", `${reactionList.length} recent reaction record(s); ${snapshot.messages} stored message(s)`),
    );
  }

  private renderTransitions(selection: StageSelection | null): void {
    clear(this.stageTransitions);
    if (!selection) {
      this.stageTransitions.append(h("li", { class: "mini-empty" }, "No states yet."));
      return;
    }
    const entries: TransitionEntry[] = selection.isLive
      ? this.liveTransitions
      : [{ state: selection.snapshot.state, seq: selection.snapshot.seq, at: 0 }];
    if (entries.length === 0) {
      this.stageTransitions.append(h("li", { class: "mini-empty" }, "No states yet."));
      return;
    }
    for (const entry of [...entries].reverse()) {
      this.stageTransitions.append(
        h("li", { "data-state": entry.state },
          h("span", { class: "mini-dot" }),
          h("span", { class: "mini-label" }, STATE_LABELS[entry.state]),
          h("span", { class: "mini-seq" }, `#${entry.seq}`),
        ),
      );
    }
  }

  private renderCorner(): void {
    const snapshot = this.liveRunId ? this.liveSnapshot : initialSnapshot();
    const fresh = this.liveFreshness();
    const hasRun = Boolean(this.liveRunId);
    this.cornerFace.setCalm(this.isCalm());
    this.cornerFace.setStale(hasRun && fresh.stale);
    this.cornerFace.update(snapshot, { animateReaction: false, calm: this.isCalm() });
    this.cornerLabel.textContent = hasRun ? STATE_LABELS[snapshot.state] : "Idle · no run";
    this.cornerToggle.dataset.state = hasRun ? snapshot.state : "idle";
    this.cornerDot.dataset.mode = hasRun ? fresh.mode : "muted";
    this.cornerToggle.setAttribute(
      "aria-label",
      `${this.cornerOpen ? "Close" : "Open"} presence details. State: ${hasRun ? STATE_LABELS[snapshot.state] : "idle, no run"}.`,
    );
    const bubble = hasRun ? bubbleFor(snapshot) : { text: "No active run. Start the fixture demo to wake the corner.", isDefault: true };
    this.cornerPanelTitle.textContent = hasRun ? STATE_LABELS[snapshot.state] : "Idle";
    this.cornerPanel.title = hasRun ? (snapshot.run_title ?? this.liveRunId ?? "") : "";
    this.cornerPanelSpeech.textContent = bubble.text;
    this.cornerPanelSpeech.classList.toggle("is-default", bubble.isDefault);
    this.cornerPanelDetail.textContent = hasRun
      ? (snapshot.detail ?? NEXT_STEP[snapshot.state] ?? "No further detail reported.")
      : "Run `uv run avatar demo --serve` and open the printed URL.";
    this.renderChips(this.cornerPanelChips, snapshot);
    this.cornerPanelChips.hidden = !hasRun || snapshot.chips.length === 0;
    this.cornerPanelFreshness.textContent = hasRun ? fresh.text : "No live run";
    this.cornerPanelFreshness.dataset.mode = hasRun ? fresh.mode : "muted";
    const provenance = provenanceFor(this.liveRunId, this.runs.find((run) => run.run_id === this.liveRunId));
    this.cornerPanelProvenance.textContent = provenanceLabel(provenance);
    this.cornerPanelProvenance.hidden = !hasRun;
  }

  // ------------------------------------------------------------------ history / replay

  private renderHistoryList(): void {
    clear(this.historyList);
    this.historyClearButton.hidden = this.runs.length === 0;
    if (this.runs.length === 0) {
      this.historyList.append(h("li", { class: "history-empty" }, "No runs archived yet."));
      return;
    }
    for (const run of this.runs) {
      const isSelected = run.run_id === this.historyRunId;
      const item = h("li", { class: "history-item", "data-selected": String(isSelected) });
      const open = h("button", { class: "history-open", type: "button", "aria-pressed": String(isSelected) });
      open.append(
        h("span", { class: "history-title" }, run.title),
        h("span", { class: "history-sub" }, `${run.run_id} · ${timeAgo(run.updated_at)}`),
        h("span", { class: "history-meta" },
          h("span", { class: "badge badge-state", "data-state": run.state }, STATE_LABELS[run.state] ?? run.state),
          h("span", { class: "badge badge-provenance" }, provenanceLabel(run.provenance)),
          h("span", { class: "hint" }, `${run.messages} msgs${run.closed ? " · closed" : " · open"}`),
        ),
      );
      open.addEventListener("click", () => {
        window.history.pushState({}, "", `/history?run=${encodeURIComponent(run.run_id)}`);
        void this.loadHistoryRun(run.run_id);
      });
      const del = h("button", { class: "btn btn-small btn-danger-ghost", type: "button", "aria-label": `Delete run ${run.run_id}` }, "Delete");
      del.addEventListener("click", (event) => {
        event.stopPropagation();
        void this.deleteOneRun(run.run_id);
      });
      item.append(open, del);
      this.historyList.append(item);
    }
  }

  private async deleteOneRun(runId: string): Promise<void> {
    if (!window.confirm(`Delete run "${runId}"? This removes its local archive.`)) return;
    try {
      await deleteRun(runId);
      this.toastMessage(`Deleted ${runId}.`);
      if (this.historyRunId === runId) {
        this.historyRunId = null;
        this.historyDetail = null;
        window.history.replaceState({}, "", "/history");
      }
      if (this.selectedRunId === runId) {
        this.selectedRunId = this.liveRunId;
        this.selectedArchived = null;
      }
      await this.refreshRuns();
      this.renderAll();
    } catch (error) {
      this.toastMessage(error instanceof ApiError ? error.message : "Could not delete the run.");
    }
  }

  private async clearAllRuns(): Promise<void> {
    if (this.runs.length === 0) return;
    if (!window.confirm("Delete all local runs? This cannot be undone.")) return;
    try {
      const result = await clearRuns();
      this.toastMessage(`Deleted ${result.removed} run(s).`);
      this.historyRunId = null;
      this.historyDetail = null;
      this.selectedRunId = null;
      this.selectedArchived = null;
      window.history.replaceState({}, "", "/history");
      await this.refreshRuns();
      this.renderAll();
    } catch (error) {
      this.toastMessage(error instanceof ApiError ? error.message : "Could not clear runs.");
    }
  }

  private async loadHistoryRun(runId: string): Promise<void> {
    this.pauseReplay();
    this.historyRunId = runId;
    this.historyError = null;
    this.historyLoading = true;
    this.historyDetail = null;
    this.renderHistory();
    try {
      const detail = await getRun(runId);
      if (this.historyRunId !== runId) return;
      this.historyDetail = detail;
      const lastIndex = detail.messages.length - 1;
      this.replayIndex = lastIndex;
      this.replaySnapshot = detail.snapshot;
      this.replaySpeed = 1;
      if (this.replaySpeedSelect) this.replaySpeedSelect.value = "1";
      this.updateRunSelect();
      this.renderHistoryList();
    } catch (error) {
      if (this.historyRunId !== runId) return;
      this.historyError = error instanceof ApiError ? error.message : "Could not load the run.";
    } finally {
      if (this.historyRunId === runId) {
        this.historyLoading = false;
        this.renderHistory();
      }
    }
  }

  private renderHistory(): void {
    const hasDetail = this.historyDetail !== null && this.historyRunId === this.historyDetail.run_id;
    this.replayEmpty.hidden = hasDetail || this.historyLoading || this.historyError !== null;
    this.replayBody.hidden = !hasDetail;
    if (!hasDetail) {
      if (this.historyError) {
        this.replayEmpty.hidden = false;
        clear(this.replayEmpty);
        this.replayEmpty.append(h("h2", {}, "Could not load this run"), h("p", { class: "muted" }, this.historyError));
      } else if (this.historyLoading) {
        clear(this.replayEmpty);
        this.replayEmpty.append(h("h2", {}, "Loading replay…"), h("p", { class: "muted" }, "Reading the local archive."));
      } else {
        clear(this.replayEmpty);
        this.replayEmpty.append(h("h2", {}, "Choose a run to replay"), h("p", { class: "muted" }, "Each run replays its state, speech, chips, and reactions from the local archive."));
      }
      return;
    }
    const detail = this.historyDetail as RunDetail;
    const snapshot = this.replaySnapshot;
    this.replayBannerTitle.textContent = detail.summary.title;
    this.replayBannerProvenance.textContent = provenanceLabel(detail.provenance);
    this.historyFace.setCalm(this.isCalm());
    this.historyFace.setStale(false);
    this.historyFace.update(snapshot, { animateReaction: this.replayAnimateNext, calm: this.isCalm() });
    this.replayAnimateNext = false;
    this.replayStateLabel.textContent = STATE_LABELS[snapshot.state];
    this.replayStateLabel.dataset.state = snapshot.state;
    const bubble = bubbleFor(snapshot);
    this.replaySpeech.textContent = bubble.text;
    this.replaySpeech.classList.toggle("is-default", bubble.isDefault);
    this.replaySpeech.dataset.state = snapshot.state;
    this.replayDetail.textContent = snapshot.detail ?? "No further detail reported at this step.";
    this.replayDetail.classList.toggle("is-muted", !snapshot.detail);
    this.renderChips(this.replayChips, snapshot);
    if (snapshot.chips.length === 0) this.replayChips.append(h("li", { class: "chip-empty" }, "No chips at this step."));

    const total = detail.messages.length;
    this.replayScrubber.min = "-1";
    this.replayScrubber.max = String(total - 1);
    this.replayScrubber.value = String(this.replayIndex);
    this.replayPosition.textContent = this.replayIndex < 0
      ? `Start · 0 of ${total} messages`
      : `Message ${this.replayIndex + 1} of ${total}${snapshot.seq >= 0 ? ` · seq ${snapshot.seq}` : ""}`;
    this.replayPlayButton.textContent = this.replayPlaying ? "Pause" : "Play";
    const updated = timeAgo(detail.snapshot.updated_at);
    this.replayMeta.textContent = detail.snapshot.closed
      ? `Closed${detail.snapshot.bye_reason ? ` (${detail.snapshot.bye_reason})` : ""} · last update ${updated} · voice is disabled during replay`
      : `Open run · last update ${updated} · replay shows only stored messages`;

    clear(this.replaySegments);
    const segments: Array<{ index: number; state: PresenceState; seq: number; reaction: string | null }> = [];
    let previous: PresenceState | null = null;
    detail.messages.forEach((message, index) => {
      if (message.type !== "presence" || !message.state) return;
      if (message.state !== previous || message.reaction) {
        segments.push({ index, state: message.state, seq: message.seq, reaction: message.reaction?.name ?? null });
        previous = message.state;
      }
    });
    for (const segment of segments) {
      const active = segment.index === this.replayIndex;
      const button = h("button", { type: "button", class: "segment-btn", "aria-current": active ? "step" : null });
      button.append(
        h("span", { class: "segment-seq" }, `#${segment.seq}`),
        h("span", { class: "segment-state", "data-state": segment.state }, STATE_LABELS[segment.state]),
      );
      if (segment.reaction) {
        button.append(h("span", { class: "segment-reaction" }, `reaction: ${segment.reaction}`));
      }
      button.addEventListener("click", () => {
        this.pauseReplay();
        this.replaySetIndex(segment.index, false);
      });
      this.replaySegments.append(h("li", {}, button));
    }
    if (segments.length === 0) this.replaySegments.append(h("li", { class: "mini-empty" }, "No state changes."));
  }

  private replayAnimateNext = false;

  private replaySetIndex(index: number, animateReaction: boolean): void {
    const detail = this.historyDetail;
    if (!detail) return;
    const clamped = Math.max(-1, Math.min(detail.messages.length - 1, index));
    const advanced = clamped === this.replayIndex + 1;
    this.replayIndex = clamped;
    this.replaySnapshot = reduceUpTo(detail.messages, clamped);
    this.replayAnimateNext = animateReaction && advanced;
    this.renderHistory();
  }

  private replayStep(direction: 1 | -1, animateReaction: boolean): void {
    const detail = this.historyDetail;
    if (!detail) return;
    if (direction === 1 && this.replayIndex >= detail.messages.length - 1) return;
    this.replaySetIndex(this.replayIndex + direction, animateReaction);
  }

  private toggleReplay(): void {
    if (this.replayPlaying) {
      this.pauseReplay();
      this.renderHistory();
      return;
    }
    const detail = this.historyDetail;
    if (!detail || detail.messages.length === 0) return;
    if (this.replayIndex >= detail.messages.length - 1) {
      this.replaySetIndex(-1, false);
    }
    this.replayPlaying = true;
    this.startReplayTimer();
    this.renderHistory();
  }

  private startReplayTimer(): void {
    this.clearReplayTimer();
    const delay = this.replaySpeed === 1 ? 750 : this.replaySpeed === 2 ? 375 : 180;
    this.replayTimer = window.setInterval(() => {
      const detail = this.historyDetail;
      if (!detail) {
        this.pauseReplay();
        this.renderHistory();
        return;
      }
      if (this.replayIndex >= detail.messages.length - 1) {
        this.pauseReplay();
        this.renderHistory();
        return;
      }
      this.replaySetIndex(this.replayIndex + 1, true);
      if (this.replayIndex >= detail.messages.length - 1) {
        this.pauseReplay();
        this.renderHistory();
      }
    }, delay);
  }

  private pauseReplay(): void {
    this.replayPlaying = false;
    this.clearReplayTimer();
  }

  private clearReplayTimer(): void {
    if (this.replayTimer !== null) {
      window.clearInterval(this.replayTimer);
      this.replayTimer = null;
    }
  }

  // ------------------------------------------------------------------ embed

  private renderEmbed(): void {
    const active = Boolean(this.liveRunId);
    const key = `${this.liveRunId ?? ""}|${this.settings.skin}|${this.isCalm() ? "calm" : "motion"}`;
    this.embedEmpty.hidden = active;
    if (key !== this.embedKey) {
      this.embedKey = key;
      const existing = this.embedPreview.querySelector("avatar-presence");
      if (existing) existing.remove();
      if (active && this.liveRunId) {
        const element = document.createElement("avatar-presence");
        element.setAttribute("run-id", this.liveRunId);
        element.setAttribute("mode", "stage");
        element.setAttribute("skin", this.settings.skin);
        if (this.isCalm()) element.setAttribute("calm", "");
        element.setAttribute("data-preview", "true");
        this.embedPreview.append(element);
      }
    }
    const origin = window.location.origin;
    const runId = this.liveRunId ?? "fixture-release-check";
    this.embedSnippet.textContent =
      `<script type="module" src="${origin}/avatar-widget.js"><\/script>\n` +
      `<avatar-presence run-id="${runId}" mode="corner" skin="${this.settings.skin}"${this.isCalm() ? " calm" : ""}></avatar-presence>`;
    this.embedNote.textContent = this.config.embed_enabled
      ? "This server has an embed allowlist enabled for exact read-only origins. Mutations and approval controls are never exposed."
      : "Same-origin embedding works now. To embed on a different origin, set AVATAR_EMBED_ORIGINS to its exact origin(s) and restart Avatar. Embed access is read-only.";
  }

  // ------------------------------------------------------------------ settings

  private openSettings(): void {
    this.settingsOpen = true;
    this.applySettingsToUi();
    if (typeof this.settingsDialog.showModal === "function") {
      this.settingsDialog.showModal();
    } else {
      this.settingsDialog.setAttribute("open", "");
    }
  }

  private applySettingsToUi(): void {
    for (const input of this.skinInputs) input.checked = input.value === this.settings.skin;
    this.calmInput.checked = this.settings.calm;
    this.voiceInput.checked = this.settings.voice;
    this.voiceInput.disabled = !this.voice.supported;
    this.reducedStatus.textContent = this.reducedMotion
      ? "Your system requests reduced motion, so calm behaviour is on automatically."
      : "Your system does not request reduced motion. Calm mode is controlled by you.";
    const env = this.voice.environment();
    if (!env.supported) {
      this.voiceEnv.textContent = env.warning ?? "Voice is not available in this browser.";
      this.voiceEnv.dataset.tone = "warn";
    } else if (env.warning) {
      this.voiceEnv.textContent = env.warning;
      this.voiceEnv.dataset.tone = "warn";
    } else {
      this.voiceEnv.textContent = `Voice available: ${env.voiceCount} voice(s); a local voice is available and preferred.`;
      this.voiceEnv.dataset.tone = "ok";
    }
    this.stageFace.setSkin(this.settings.skin);
    this.cornerFace.setSkin(this.settings.skin);
    this.historyFace.setSkin(this.settings.skin);
  }

  private commitSettings(): void {
    saveSettings(this.settings);
    const calm = this.isCalm();
    this.stageFace.setCalm(calm);
    this.cornerFace.setCalm(calm);
    this.historyFace.setCalm(calm);
    this.voice.setEnabled(this.settings.voice);
    this.applySettingsToUi();
    this.renderStage();
    this.renderCorner();
    this.renderHistory();
    this.renderEmbed();
    this.updateTitle();
  }

  // ------------------------------------------------------------------ ticking, title, toast

  private voiceAllowed(): boolean {
    return this.settings.voice && this.view === "stage" && this.selectedRunId === this.liveRunId && Boolean(this.liveRunId);
  }

  private onTick(): void {
    if (this.view === "stage") this.renderStage();
    this.renderCorner();
    this.updateTitle();
  }

  private updateTitle(): void {
    let title = "Avatar";
    if (this.view === "history") {
      title = `Replay · ${STATE_LABELS[this.replaySnapshot.state]} · Avatar`;
    } else if (this.view === "embed") {
      title = "Embed · Avatar";
    } else if (this.liveRunId) {
      const state = this.stageSelection()?.snapshot.state ?? this.liveSnapshot.state;
      title = `${STATE_LABELS[state]} · Avatar`;
    }
    document.title = title;
  }

  private toastMessage(message: string): void {
    this.toast.textContent = message;
    this.toast.hidden = false;
    if (this.toastTimer !== null) window.clearTimeout(this.toastTimer);
    this.toastTimer = window.setTimeout(() => {
      this.toast.hidden = true;
    }, 3600);
  }
}

export async function mountApp(root: HTMLElement | null): Promise<AvatarApp | null> {
  if (!root) return null;
  let config: ConfigResponse;
  try {
    config = await getConfig();
  } catch {
    config = {
      version: "0.1.0",
      protocol: "avatar.presence",
      protocol_version: 1,
      canonical_origin: window.location.origin,
      skins: ["orbit", "mira"],
      default_skin: "orbit",
      states: [...STATES],
      freshness_seconds: 20,
      voice_default: false,
      embed_enabled: false,
      home: "local",
    };
  }
  const app = new AvatarApp(root, config);
  await app.boot();
  return app;
}
