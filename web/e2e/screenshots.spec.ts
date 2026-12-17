import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

import { expectStageState, postBye, seedRun, uniqueId, waitForRunInList } from "./helpers";

const CAPTURE = process.env.AVATAR_CAPTURE === "1";

async function seedReleaseRun(client: APIRequestContext, runId: string, close: boolean): Promise<void> {
  const steps: Array<[string, Record<string, unknown>?]> = [
    ["idle", { run_title: "Release status note", detail: "Deterministic fixture: no model, key, or network." }],
    ["thinking", { detail: "Reading the request and planning the steps." }],
    [
      "working",
      {
        detail: "Checking the release checklist.",
        chips: [{ id: "tool_lookup", kind: "tool", label: "lookup_release_status", status: "running" }],
      },
    ],
    [
      "working",
      {
        detail: "Checklist is green; preparing the note.",
        reaction: { name: "nod" },
        chips: [{ id: "tool_lookup", kind: "tool", label: "lookup_release_status", status: "done", detail: "Checklist is green." }],
      },
    ],
    [
      "waiting_for_approval",
      {
        speech: { text: "The note is ready for your decision.", mode: "replace", lang: "en" },
        detail: "Your decision is made in the agent console: approve or decline publish_release_note.",
        chips: [{ id: "approval_publish", kind: "approval", label: "publish_release_note", status: "waiting" }],
      },
    ],
  ];
  if (!close) {
    await seedRun(client, runId, steps, { close: null });
    return;
  }
  steps.push(
    [
      "working",
      {
        detail: "Approved in the agent console; publishing the local note.",
        chips: [{ id: "approval_publish", kind: "approval", label: "publish_release_note", status: "running" }],
      },
    ],
    [
      "speaking",
      {
        speech: { text: "Release check passed. A short status note is ready.", mode: "final", lang: "en" },
        chips: [{ id: "approval_publish", kind: "approval", label: "publish_release_note", status: "done" }],
      },
    ],
    ["done", { detail: "Run completed. The preview was approved and written locally.", reaction: { name: "wave" } }],
  );
  await seedRun(client, runId, steps, { close: "completed" });
}

async function setStoredSettings(page: Page, skin: "orbit" | "mira", calm = false): Promise<void> {
  await page.evaluate(({ skin: s, calm: c }) => {
    localStorage.setItem("avatar.settings.v1", JSON.stringify({ skin: s, calm: c, voice: false }));
  }, { skin, calm });
}

test.describe("documentation captures", () => {
  test.skip(!CAPTURE, "Set AVATAR_CAPTURE=1 to regenerate screenshots");

  test("capture stage, replay, embed and mobile", async ({ page, browser, request }) => {
    test.setTimeout(120_000);
    await page.setViewportSize({ width: 1440, height: 1020 });

    const releaseClosed = uniqueId("fixture-release");
    await seedReleaseRun(request, releaseClosed, true);

    // 1. History replay in Mira at the approval step.
    await page.goto("/");
    await setStoredSettings(page, "mira", false);
    await page.goto(`/history?run=${releaseClosed}`);
    await expect(page.locator(".replay-state-label")).toHaveText("Done");
    await page.locator(".segment-btn", { hasText: "Waiting for your approval" }).click();
    await expect(page.locator(".replay-state-label")).toHaveText("Waiting for your approval");
    await page.waitForTimeout(300);
    await page.screenshot({ path: "../docs/assets/screens/history-replay-mira.png", fullPage: false });

    // 2. Embed view in Orbit with a live open run.
    const releaseOpen = uniqueId("fixture-release");
    await seedReleaseRun(request, releaseOpen, false);
    await setStoredSettings(page, "orbit", false);
    await page.goto("/embed");
    await waitForRunInList(page, releaseOpen);
    await expect(page.locator("avatar-presence .ap-stage .ap-state")).toHaveText("Waiting for your approval");
    await page.waitForTimeout(300);
    await page.screenshot({ path: "../docs/assets/screens/embed-orbit.png", fullPage: false });

    // 3. Stage waiting for approval in Orbit.
    await page.goto("/");
    await waitForRunInList(page, releaseOpen);
    await expectStageState(page, "Waiting for your approval");
    await page.waitForTimeout(300);
    await page.screenshot({ path: "../docs/assets/screens/stage-waiting-orbit.png", fullPage: false });

    // 4. Stage failed in Orbit (closed run selected through the archive list).
    const failedRun = uniqueId("fixture-failing-tool");
    await seedRun(
      request,
      failedRun,
      [
        ["idle", { run_title: "Failing demo tool", detail: "A deterministic fixture with no model." }],
        ["thinking", { detail: "Planning a call to the demo publisher." }],
        ["working", { detail: "Calling publish_release_note in the fixture harness.", chips: [{ id: "tool_publish", kind: "tool", label: "publish_release_note", status: "running" }] }],
        [
          "failed",
          {
            detail: "Simulated failure: nothing was published.",
            chips: [{ id: "tool_publish", kind: "tool", label: "publish_release_note", status: "failed", detail: "Simulated failure." }],
          },
        ],
      ],
      { close: "error" },
    );
    await page.goto("/");
    await waitForRunInList(page, failedRun);
    await expectStageState(page, "Failed");
    await page.waitForTimeout(300);
    await page.screenshot({ path: "../docs/assets/screens/stage-failed-orbit.png", fullPage: false });

    // 5. Mobile waiting view.
    const mobileContext = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1 });
    const mobile = await mobileContext.newPage();
    await mobile.goto("/");
    await waitForRunInList(mobile, failedRun);
    await expect(mobile.locator(".corner-label")).toHaveText("Failed");
    await seedReleaseRun(request, uniqueId("fixture-release"), false);
    await mobile.waitForTimeout(3200);
    await expect(mobile.locator("#stage-state-label")).toHaveText("Waiting for your approval");
    await mobile.waitForTimeout(250);
    await mobile.screenshot({ path: "../docs/assets/screens/mobile-stage-orbit.png", fullPage: false });
    await mobileContext.close();

    // Close the open release run so repeated capture runs do not leave dangling runs.
    const runs = await request.get("/api/runs");
    const body = (await runs.json()) as { runs: Array<{ run_id: string; closed: boolean }> };
    for (const run of body.runs.filter((item) => item.run_id.startsWith("fixture-release-") && !item.closed)) {
      const detail = (await (await request.get(`/api/runs/${run.run_id}`)).json()) as { messages: Array<{ seq: number }> };
      await postBye(request, run.run_id, detail.messages.length, "completed");
    }
  });
});
