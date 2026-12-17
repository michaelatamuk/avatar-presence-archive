export const STATES = [
  "idle",
  "thinking",
  "working",
  "waiting_for_approval",
  "waiting_for_input",
  "speaking",
  "done",
  "failed",
  "cancelled",
] as const;
export type PresenceState = (typeof STATES)[number];

export const MOODS = ["calm", "focused", "curious", "concerned", "pleased", "playful"] as const;
export type Mood = (typeof MOODS)[number];

export const REACTIONS = ["nod", "wave", "shrug", "cheer", "concern"] as const;
export type ReactionName = (typeof REACTIONS)[number];

export const STATE_LABELS: Record<PresenceState, string> = {
  idle: "Idle",
  thinking: "Thinking",
  working: "Working",
  waiting_for_approval: "Waiting for your approval",
  waiting_for_input: "Needs your answer",
  speaking: "Speaking",
  done: "Done",
  failed: "Failed",
  cancelled: "Cancelled",
};

export type Provenance =
  | "fixture"
  | "openjiuwen-scripted"
  | "openjiuwen-scripted-auto"
  | "openjiuwen-live"
  | "jiuwenswarm"
  | "local";

export const PROVENANCE_LABELS: Record<Provenance, string> = {
  fixture: "Fixture · deterministic",
  "openjiuwen-scripted": "openJiuwen · scripted model",
  "openjiuwen-scripted-auto": "openJiuwen · scripted · simulated decision",
  "openjiuwen-live": "openJiuwen · live model",
  jiuwenswarm: "JiuwenSwarm · session log",
  local: "Local producer",
};

export interface Speech {
  text: string;
  lang: string | null;
  final: boolean;
}

export interface Chip {
  id: string;
  kind: string;
  label: string;
  status: string;
  detail: string | null;
}

export interface LatestReaction {
  name: ReactionName;
  seq: number;
}

export interface ReactionRecord {
  seq: number;
  ts: string;
  name: ReactionName;
}

export interface SourceInfo {
  adapter: string;
  event: string | null;
}

export interface Snapshot {
  state: PresenceState;
  seq: number;
  last_message_id: string | null;
  mood: Mood[];
  speech: Speech | null;
  chips: Chip[];
  detail: string | null;
  run_title: string | null;
  reaction: LatestReaction | null;
  reactions: ReactionRecord[];
  source: SourceInfo | null;
  closed: boolean;
  bye_reason: string | null;
  messages: number;
  updated_at: string | null;
}

export interface SpeechInput {
  text: string;
  mode: "replace" | "append" | "final";
  lang?: string;
}

export interface PresenceMessage {
  protocol: "avatar.presence";
  version: 1;
  type: "presence" | "bye";
  id: string;
  run_id: string;
  seq: number;
  ts: string;
  state?: PresenceState;
  mood?: Mood[];
  reaction?: { name: ReactionName };
  speech?: SpeechInput | null;
  chips?: Array<{ id: string; kind: string; label: string; status: string; detail?: string }>;
  chips_remove?: string[];
  detail?: string | null;
  run_title?: string;
  source?: { adapter: string; event?: string };
  reason?: string;
}

export interface HelloMessage {
  protocol: "avatar.presence";
  version: 1;
  type: "hello";
  id: string;
  run_id: string;
  ts: string;
  server: string;
  last_seq: number;
  closed: boolean;
}

export interface ErrorMessage {
  protocol: "avatar.presence";
  version: 1;
  type: "error";
  id: string;
  run_id: string;
  ts: string;
  error: { code: string; message: string; ref?: string };
}

export interface RunSummary {
  run_id: string;
  title: string;
  state: PresenceState;
  seq: number;
  closed: boolean;
  messages: number;
  updated_at: string | null;
  provenance: Provenance;
  has_speech: boolean;
}

export interface RunDetail {
  run_id: string;
  provenance: Provenance;
  closed: boolean;
  snapshot: Snapshot;
  messages: PresenceMessage[];
  summary: RunSummary;
}

export interface RunsResponse {
  runs: RunSummary[];
}

export interface ConfigResponse {
  version: string;
  protocol: string;
  protocol_version: number;
  canonical_origin: string;
  skins: string[];
  default_skin: string;
  states: string[];
  freshness_seconds: number;
  voice_default: boolean;
  embed_enabled: boolean;
  home: string;
}

export interface SkinInfo {
  id: "orbit" | "mira";
  name: string;
  tagline: string;
}

export const SKINS: SkinInfo[] = [
  { id: "orbit", name: "Orbit", tagline: "A calm neutral companion." },
  { id: "mira", name: "Mira", tagline: "The openJiuwen Works magpie courier, as a skin." },
];

export function isSkinId(value: string | null | undefined): value is SkinInfo["id"] {
  return value === "orbit" || value === "mira";
}

export function isProvenance(value: string): value is Provenance {
  return value in PROVENANCE_LABELS;
}
