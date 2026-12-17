import type { PresenceState, ReactionName, Snapshot, SkinInfo } from "../presence/types";
import { REACTIONS } from "../presence/types";
import { getSkinSvg, SKIN_IDS } from "../skins";

export type SkinId = SkinInfo["id"];

const FALLBACK_SVG =
  '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120" role="img" aria-hidden="true"><circle cx="60" cy="60" r="48" fill="#6D28D9"/><circle cx="45" cy="55" r="7" fill="#fff"/><circle cx="75" cy="55" r="7" fill="#fff"/></svg>';

/** Parse trusted static SVG text into an importable element. No dynamic data enters this path. */
export function parseStaticSvg(markup: string): SVGSVGElement {
  try {
    const doc = new DOMParser().parseFromString(markup, "image/svg+xml");
    const root = doc.documentElement;
    if (!root || root.nodeName.toLowerCase() !== "svg" || doc.getElementsByTagName("parsererror").length > 0) {
      throw new Error("bad svg");
    }
    return document.importNode(root, true) as unknown as SVGSVGElement;
  } catch {
    const fallbackDoc = new DOMParser().parseFromString(FALLBACK_SVG, "image/svg+xml");
    return document.importNode(fallbackDoc.documentElement, true) as unknown as SVGSVGElement;
  }
}

export function skinOrDefault(value: string | null | undefined): SkinId {
  return value === "mira" || value === "orbit" ? value : "orbit";
}

export function isSkin(value: string): value is SkinId {
  return (SKIN_IDS as string[]).includes(value);
}

export class PresenceFace {
  readonly root: HTMLDivElement;
  private readonly figure: HTMLDivElement;
  private skin: SkinId;
  private calm: boolean;
  private reactionTimer: number | null = null;
  private lastReactionSeq = -Infinity;
  private activeReaction: ReactionName | null = null;

  constructor(skin: SkinId = "orbit", options: { calm?: boolean } = {}) {
    this.skin = skin;
    this.calm = Boolean(options.calm);
    this.root = document.createElement("div");
    this.root.className = "presence-face";
    this.root.dataset.skin = skin;
    this.root.dataset.state = "idle";
    this.root.dataset.mouth = "0";
    this.root.dataset.calm = String(this.calm);
    this.root.dataset.stale = "false";
    this.figure = document.createElement("div");
    this.figure.className = "figure-inner";
    this.root.append(this.figure);
    this.mountSvg();
  }

  private mountSvg(): void {
    this.figure.replaceChildren(parseStaticSvg(getSkinSvg(this.skin)));
  }

  setSkin(skin: SkinId): void {
    this.skin = skin;
    this.root.dataset.skin = skin;
    this.mountSvg();
  }

  setCalm(calm: boolean): void {
    this.calm = calm;
    this.root.dataset.calm = String(calm);
    if (calm) {
      this.clearReaction();
    }
  }

  setStale(stale: boolean): void {
    this.root.dataset.stale = String(stale);
  }

  setMouth(level: number): void {
    this.root.dataset.mouth = String(Math.max(0, Math.min(3, Math.round(level))));
  }

  setState(state: PresenceState): void {
    this.root.dataset.state = state;
  }

  update(
    snapshot: Snapshot,
    options: { animateReaction?: boolean; calm?: boolean } = {},
  ): void {
    this.root.dataset.state = snapshot.state;
    const calm = Boolean(options.calm) || this.calm;
    if (snapshot.reaction) {
      if (options.animateReaction && !calm && snapshot.reaction.seq !== this.lastReactionSeq) {
        this.playReaction(snapshot.reaction.name);
      }
      this.lastReactionSeq = snapshot.reaction.seq;
    }
  }

  playReaction(name: ReactionName): void {
    if (this.calm) {
      return;
    }
    this.clearReaction();
    this.activeReaction = name;
    // Reading layout restarts the CSS animation when the same reaction repeats.
    void this.figure.offsetWidth;
    this.figure.classList.add(`reaction-${name}`);
    this.reactionTimer = window.setTimeout(() => {
      this.clearReaction();
    }, 1050);
  }

  private clearReaction(): void {
    if (this.reactionTimer !== null) {
      window.clearTimeout(this.reactionTimer);
      this.reactionTimer = null;
    }
    if (this.activeReaction) {
      this.figure.classList.remove(`reaction-${this.activeReaction}`);
      this.activeReaction = null;
    }
    for (const name of REACTIONS) {
      this.figure.classList.remove(`reaction-${name}`);
    }
  }

  destroy(): void {
    this.clearReaction();
    this.root.remove();
  }
}
