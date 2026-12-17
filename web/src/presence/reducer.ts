import type {
  Chip,
  LatestReaction,
  Mood,
  PresenceMessage,
  ReactionName,
  ReactionRecord,
  Snapshot,
  SourceInfo,
  Speech,
  SpeechInput,
} from "./types";

export const MAX_SPEECH_CHARS = 2000;
export const MAX_CHIPS_RETAINED = 20;

export function initialSnapshot(): Snapshot {
  return {
    state: "idle",
    seq: -1,
    last_message_id: null,
    mood: [],
    speech: null,
    chips: [],
    detail: null,
    run_title: null,
    reaction: null,
    reactions: [],
    source: null,
    closed: false,
    bye_reason: null,
    messages: 0,
    updated_at: null,
  };
}

function cpLength(value: string): number {
  return Array.from(value).length;
}

function cpSlice(value: string, max: number): string {
  const points = Array.from(value);
  return points.length <= max ? value : points.slice(0, max).join("");
}

function cpConcatHead(a: string, b: string, max: number): string {
  return cpSlice(a + b, max);
}

function applySpeech(current: Speech | null, update: SpeechInput | null): Speech | null {
  if (update === null) {
    return null;
  }
  const text = update.text;
  const lang = update.lang ?? null;
  if (update.mode === "replace") {
    return { text: cpSlice(text, MAX_SPEECH_CHARS), lang, final: false };
  }
  if (update.mode === "append") {
    const base: Speech = current ?? { text: "", lang: null, final: false };
    return {
      text: cpConcatHead(base.text, text, MAX_SPEECH_CHARS),
      lang: base.lang ?? lang,
      final: base.final,
    };
  }
  if (update.mode === "final") {
    if (current === null) {
      if (text === "") {
        return null;
      }
      return { text: cpSlice(text, MAX_SPEECH_CHARS), lang, final: true };
    }
    return {
      text: text === "" ? current.text : cpSlice(text, MAX_SPEECH_CHARS),
      lang: lang ?? current.lang,
      final: true,
    };
  }
  throw new Error("Unknown speech mode");
}

function applyChips(chips: Chip[], removeIds: string[], upserts: NonNullable<PresenceMessage["chips"]>): Chip[] {
  const removed = new Set(removeIds);
  let result = chips.filter((chip) => !removed.has(chip.id));
  for (const raw of upserts) {
    const next: Chip = {
      id: raw.id,
      kind: raw.kind,
      label: raw.label,
      status: raw.status,
      detail: raw.detail ?? null,
    };
    result = result.filter((existing) => existing.id !== next.id);
    result.push(next);
  }
  if (result.length > MAX_CHIPS_RETAINED) {
    result = result.slice(result.length - MAX_CHIPS_RETAINED);
  }
  return result;
}

function cloneChips(chips: Chip[]): Chip[] {
  return chips.map((chip) => ({ ...chip }));
}

function cloneReactions(reactions: ReactionRecord[]): ReactionRecord[] {
  return reactions.map((record) => ({ ...record }));
}

export function applyMessage(snapshot: Snapshot, message: PresenceMessage): Snapshot {
  if (message.seq !== snapshot.seq + 1) {
    throw new Error("sequence_gap");
  }
  if (message.type === "bye") {
    return {
      ...snapshot,
      seq: message.seq,
      last_message_id: message.id,
      mood: [...snapshot.mood],
      speech: snapshot.speech ? { ...snapshot.speech } : null,
      chips: cloneChips(snapshot.chips),
      reaction: snapshot.reaction ? { ...snapshot.reaction } : null,
      reactions: cloneReactions(snapshot.reactions),
      source: snapshot.source ? { ...snapshot.source } : null,
      closed: true,
      bye_reason: message.reason ?? null,
      messages: snapshot.messages + 1,
      updated_at: message.ts,
    };
  }
  if (message.type !== "presence" || message.state === undefined) {
    throw new Error("invalid_message");
  }
  const mood: Mood[] = snapshot.mood.slice();
  const nextMood = "mood" in message && message.mood ? [...message.mood] : mood;
  const speech = "speech" in message ? applySpeech(snapshot.speech, message.speech ?? null) : snapshot.speech;
  let chips = cloneChips(snapshot.chips);
  if ("chips_remove" in message || "chips" in message) {
    chips = applyChips(chips, message.chips_remove ?? [], message.chips ?? []);
  }
  const detail = "detail" in message ? (message.detail ?? null) : snapshot.detail;
  const runTitle = typeof message.run_title === "string" ? message.run_title : snapshot.run_title;
  let source: SourceInfo | null = snapshot.source ? { ...snapshot.source } : null;
  if (message.source) {
    source = { adapter: message.source.adapter, event: message.source.event ?? null };
  }
  let reaction: LatestReaction | null = snapshot.reaction ? { ...snapshot.reaction } : null;
  const reactions = cloneReactions(snapshot.reactions);
  if (message.reaction) {
    const name: ReactionName = message.reaction.name;
    reaction = { name, seq: message.seq };
    reactions.push({ seq: message.seq, ts: message.ts, name });
  }
  return {
    state: message.state,
    seq: message.seq,
    last_message_id: message.id,
    mood: nextMood,
    speech,
    chips,
    detail,
    run_title: runTitle,
    reaction,
    reactions,
    source,
    closed: snapshot.closed,
    bye_reason: snapshot.bye_reason,
    messages: snapshot.messages + 1,
    updated_at: message.ts,
  };
}

export function applyIfCurrent(snapshot: Snapshot, message: PresenceMessage): { snapshot: Snapshot; applied: boolean } {
  if (message.type !== "presence" && message.type !== "bye") {
    throw new Error("invalid_message");
  }
  if (message.seq <= snapshot.seq) {
    if (message.seq === snapshot.seq && message.id === snapshot.last_message_id) {
      return { snapshot, applied: false };
    }
    if (message.seq < snapshot.seq) {
      return { snapshot, applied: false };
    }
    throw new Error("seq_conflict");
  }
  return { snapshot: applyMessage(snapshot, message), applied: true };
}

export function reduceMessages(messages: PresenceMessage[]): Snapshot {
  let snapshot = initialSnapshot();
  for (const message of messages) {
    snapshot = applyMessage(snapshot, message);
  }
  return snapshot;
}

export function reduceUpTo(messages: PresenceMessage[], index: number): Snapshot {
  if (index < 0) {
    return initialSnapshot();
  }
  return reduceMessages(messages.slice(0, index + 1));
}

// Exposed for parity/debug tests without relying on UTF-16 code unit counts.
export const _codePoint = { cpLength, cpSlice };
