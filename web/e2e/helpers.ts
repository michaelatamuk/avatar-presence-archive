import { expect, type APIRequestContext, type Page } from "@playwright/test";

export interface PresenceFields {
  [key: string]: unknown;
}

let clock = 0;

export function envelope(runId: string, seq: number, type: "presence" | "bye", fields: PresenceFields = {}): Record<string, unknown> {
  // Monotonic timestamps make "newest run" deterministic even when tests post runs in the same millisecond.
  clock += 1;
  return {
    protocol: "avatar.presence",
    version: 1,
    type,
    id: `e2e-${runId}-${seq}`,
    run_id: runId,
    seq,
    ts: new Date(Date.now() + clock * 2).toISOString(),
    ...fields,
  };
}

export async function postPresence(
  client: APIRequestContext,
  runId: string,
  seq: number,
  state: string,
  fields: PresenceFields = {},
): Promise<void> {
  const response = await client.post(`/api/runs/${runId}/messages`, {
    headers: { "X-Avatar-Client": "e2e" },
    data: envelope(runId, seq, "presence", { state, ...fields }),
  });
  expect(response.status(), `ingest seq ${seq} for ${runId}`).toBe(200);
}

export async function postBye(client: APIRequestContext, runId: string, seq: number, reason = "completed"): Promise<void> {
  const response = await client.post(`/api/runs/${runId}/messages`, {
    headers: { "X-Avatar-Client": "e2e" },
    data: envelope(runId, seq, "bye", { reason }),
  });
  expect(response.status(), `close ${runId}`).toBe(200);
}

export async function seedRun(
  client: APIRequestContext,
  runId: string,
  steps: Array<[string, PresenceFields?]>,
  options: { close?: string | null } = {},
): Promise<void> {
  let seq = 0;
  for (const [state, fields] of steps) {
    await postPresence(client, runId, seq, state, fields ?? {});
    seq += 1;
  }
  if (options.close !== null) {
    await postBye(client, runId, seq, options.close ?? "completed");
  }
}

export const STAGE_LABEL = "#stage-state-label";

export async function expectStageState(page: Page, label: string): Promise<void> {
  await expect(page.locator(STAGE_LABEL)).toHaveText(label);
  const state = await page.locator(".stage-figure .presence-face").getAttribute("data-state");
  expect(state).toBeTruthy();
}

export async function waitForRunInList(page: Page, runId: string): Promise<void> {
  await expect
    .poll(async () => (await page.locator(".run-picker .run-select").inputValue().catch(() => "")), { timeout: 10_000 })
    .toBe(runId);
}

export function uniqueId(prefix: string): string {
  return `${prefix}-${Date.now()}-${Math.floor(Math.random() * 1_000_000)}`;
}
