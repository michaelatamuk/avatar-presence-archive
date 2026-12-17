import { readFileSync, readdirSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

import { applyIfCurrent, initialSnapshot, reduceMessages, reduceUpTo } from "../src/presence/reducer";
import type { PresenceMessage, Snapshot } from "../src/presence/types";

const GOLDEN_DIR = resolve(__dirname, "../../tests/fixtures/golden");

interface Golden {
  name: string;
  messages: PresenceMessage[];
  expected: Snapshot;
}

function loadGolden(name: string): Golden {
  return JSON.parse(readFileSync(resolve(GOLDEN_DIR, `${name}.json`), "utf-8")) as Golden;
}

const names = readdirSync(GOLDEN_DIR)
  .filter((file) => file.endsWith(".json"))
  .map((file) => file.replace(/\.json$/, ""));

describe("shared golden fixtures", () => {
  it("loads every fixture from the shared directory", () => {
    expect(names).toEqual(
      expect.arrayContaining(["approval_flow", "ask_cancel", "failure_bye", "speech_moods_reactions", "chips", "untrusted_text"]),
    );
  });

  for (const name of names) {
    it(`${name} matches the Python snapshot`, () => {
      const fixture = loadGolden(name);
      const snapshot = reduceMessages(fixture.messages);
      expect(snapshot).toEqual(fixture.expected);
    });
  }

  it("keeps the last-step snapshot equal to the full reduction", () => {
    const fixture = loadGolden("approval_flow");
    expect(reduceUpTo(fixture.messages, fixture.messages.length - 1)).toEqual(fixture.expected);
    expect(reduceUpTo(fixture.messages, -1)).toEqual(initialSnapshot());
  });

  it("handles duplicate, stale, conflicting and gapped subscriber frames", () => {
    const messages = loadGolden("approval_flow").messages;
    const first = applyIfCurrent(initialSnapshot(), messages[0]!);
    expect(first.applied).toBe(true);
    const again = applyIfCurrent(first.snapshot, messages[0]!);
    expect(again.applied).toBe(false);
    expect(again.snapshot).toEqual(first.snapshot);
    const second = applyIfCurrent(first.snapshot, messages[1]!);
    const stale = applyIfCurrent(second.snapshot, messages[0]!);
    expect(stale.applied).toBe(false);
    expect(stale.snapshot).toEqual(second.snapshot);
    const conflict = { ...messages[1]!, id: "msg_other" } as PresenceMessage;
    expect(() => applyIfCurrent(second.snapshot, conflict)).toThrow("seq_conflict");
    expect(() => applyIfCurrent(second.snapshot, messages[4]!)).toThrow("sequence_gap");
  });

  it("counts truncation by Unicode code point like Python", () => {
    const message = (seq: number, speech: { text: string; mode: "replace" | "append" | "final" }): PresenceMessage => ({
      protocol: "avatar.presence",
      version: 1,
      type: "presence",
      id: `msg_${seq}`,
      run_id: "fixture-js",
      seq,
      ts: `2026-12-17T10:00:0${seq}.000Z`,
      state: "speaking",
      speech,
    });
    const snapshot = reduceMessages([
      message(0, { text: "🚀".repeat(1999), mode: "replace" }),
      message(1, { text: "ab", mode: "append" }),
    ]);
    expect(Array.from(snapshot.speech?.text ?? "").length).toBe(2000);
    expect(snapshot.speech?.text.endsWith("a")).toBe(true);
    expect(snapshot.speech?.text.includes("b")).toBe(false);
  });
});
