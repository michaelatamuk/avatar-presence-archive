import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { expectStageState, postBye, postPresence, seedRun, uniqueId, waitForRunInList } from "./helpers";

function collectErrors(page: Page): { consoleErrors: string[]; pageErrors: string[]; external: string[] } {
  const consoleErrors: string[] = [];
  const pageErrors: string[] = [];
  const external: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error") consoleErrors.push(message.text());
  });
  page.on("pageerror", (error) => pageErrors.push(error.message));
  page.on("request", (request) => {
    const url = request.url();
    if (!url.startsWith("http://127.0.0.1:8790/") && !url.startsWith("data:") && !url.startsWith("blob:")) {
      external.push(url);
    }
  });
  return { consoleErrors, pageErrors, external };
}

test("live stage transitions through thinking, working, waiting for approval, speaking, done", async ({ page, request }) => {
  test.setTimeout(60_000);
  const runId = uniqueId("fixture-e2e-release");
  const errors = collectErrors(page);
  await page.goto("/");
  await postPresence(request, runId, 0, "idle", { run_title: "E2E release note", source: { adapter: "fixture", event: "start" } });
  await waitForRunInList(page, runId);
  await expectStageState(page, "Idle");

  await postPresence(request, runId, 1, "thinking", { detail: "Planning." });
  await expectStageState(page, "Thinking");

  await postPresence(request, runId, 2, "working", {
    detail: "Checking the release checklist.",
    chips: [{ id: "tool_lookup", kind: "tool", label: "lookup_release_status", status: "running" }],
  });
  await expectStageState(page, "Working");
  await expect(page.locator("#stage-chips .chip-label").first()).toHaveText("lookup_release_status");
  await expect(page.locator("#stage-chips .chip-status").first()).toHaveText("running");

  await postPresence(request, runId, 3, "working", {
    detail: "Checklist done.",
    reaction: { name: "nod" },
    chips: [{ id: "tool_lookup", kind: "tool", label: "lookup_release_status", status: "done", detail: "Checklist is green." }],
  });
  await expect(page.locator("#stage-chips .chip-status").first()).toHaveText("done");
  await expect(page.locator(".stage-figure .figure-inner")).toHaveClass(/reaction-nod/);

  await postPresence(request, runId, 4, "waiting_for_approval", {
    speech: { text: "The note is ready for your decision.", mode: "replace", lang: "en" },
    detail: "Your decision is made in the agent console: approve or decline publish_release_note.",
    chips: [{ id: "approval_publish", kind: "approval", label: "publish_release_note", status: "waiting" }],
  });
  await expectStageState(page, "Waiting for your approval");
  await expect(page.locator("#stage-speech")).toHaveText("The note is ready for your decision.");
  await expect(page.locator(".stage-next")).toBeVisible();
  await expect(page.locator(".stage-next")).toContainText("agent's own interface");
  await expect(page.locator(".corner-label")).toHaveText("Waiting for your approval");
  await expect(page.locator(".corner-toggle")).toHaveAttribute("data-state", "waiting_for_approval");
  await expect(page.locator(".run-meta .freshness")).toHaveAttribute("data-mode", "live");
  expect(await page.title()).toBe("Waiting for your approval · Avatar");
  // Presence is read-only: no approve/reject/answer controls anywhere on the stage.
  expect(await page.getByRole("button", { name: /approve|reject|decline|answer/i }).count()).toBe(0);
  // Waiting adds no editorial mood or reaction: the only recorded reaction is the earlier tool nod.
  await page.locator(".run-details summary").click();
  await expect(page.locator(".run-details")).toContainText("MoodNone reported");
  await expect(page.locator(".run-details")).toContainText("Recent reactionsnod (#3)");
  await expect(page.locator(".run-details")).not.toContainText("concern");
  await expect(page.locator(".run-details")).not.toContainText("shrug");

  // Screenshot of the key product moment (real capture; used only when capturing docs).
  if (process.env.AVATAR_CAPTURE === "1") {
    await page.screenshot({ path: "../docs/assets/screens/stage-approval-orbit.png", fullPage: false });
  }

  await postPresence(request, runId, 5, "working", {
    detail: "Approved in the agent console; publishing the local note.",
    chips: [{ id: "approval_publish", kind: "approval", label: "publish_release_note", status: "running" }],
  });
  await expectStageState(page, "Working");

  await postPresence(request, runId, 6, "speaking", {
    speech: { text: "Release check passed. A short status note is ready.", mode: "final", lang: "en" },
    chips: [{ id: "approval_publish", kind: "approval", label: "publish_release_note", status: "done" }],
  });
  await expectStageState(page, "Speaking");
  await expect(page.locator("#stage-speech")).toHaveText("Release check passed. A short status note is ready.");
  await expect(page.locator(".stage-figure .mouth-talk")).toBeVisible();

  await postPresence(request, runId, 7, "done", { detail: "Run completed.", reaction: { name: "wave" } });
  await expectStageState(page, "Done");
  await expect(page.locator(".stage-figure .eyes-happy")).toBeVisible();
  await expect(page.locator(".corner-label")).toHaveText("Done");
  await postBye(request, runId, 8, "completed");
  await expect(page.locator(".run-meta .freshness")).toHaveAttribute("data-mode", "closed");
  await expect(page.locator(".run-meta .freshness")).toContainText("Run complete");
  await expect(page.locator("#empty-callout")).toBeHidden();

  expect(errors.consoleErrors).toEqual([]);
  expect(errors.pageErrors).toEqual([]);
  expect(errors.external).toEqual([]);
});

test("failed and cancelled runs are shown honestly and auto-follow switches to the newest run", async ({ page, request }) => {
  test.setTimeout(60_000);
  const errors = collectErrors(page);
  await page.goto("/");
  const failedId = uniqueId("fixture-e2e-fail");
  await seedRun(request, failedId, [
    ["idle", { run_title: "E2E failing tool" }],
    ["working", { chips: [{ id: "tool_publish", kind: "tool", label: "publish_release_note", status: "running" }] }],
    [
      "failed",
      {
        detail: "Simulated failure: nothing was published.",
        chips: [{ id: "tool_publish", kind: "tool", label: "publish_release_note", status: "failed" }],
      },
    ],
  ], { close: "error" });
  await waitForRunInList(page, failedId);
  await expectStageState(page, "Failed");
  await expect(page.locator(".stage-figure .presence-face")).toHaveAttribute("data-state", "failed");
  await expect(page.locator(".stage-figure .eyes-worried")).toBeVisible();
  await expect(page.locator(".stage-next")).toContainText("agent console");
  await expect(page.locator("#stage-chips .chip-status").first()).toHaveText("failed");
  await page.locator(".run-details summary").click();
  await expect(page.locator(".run-details")).toContainText("Last reactionNone");
  if (process.env.AVATAR_CAPTURE === "1") {
    await page.screenshot({ path: "../docs/assets/screens/stage-failed-orbit.png", fullPage: false });
  }

  const cancelledId = uniqueId("fixture-e2e-cancel");
  await seedRun(request, cancelledId, [
    ["idle", { run_title: "E2E cancelled run" }],
    ["cancelled", { detail: "Run was cancelled before completion." }],
  ], { close: "cancelled" });
  await waitForRunInList(page, cancelledId);
  await expectStageState(page, "Cancelled");
  await expect(page.locator(".stage-figure .presence-face")).toHaveAttribute("data-state", "cancelled");
  await expect(page.locator(".run-meta .badge-provenance")).toHaveText("Fixture · deterministic");
  expect(errors.consoleErrors).toEqual([]);
  expect(errors.pageErrors).toEqual([]);
});

test("history lists runs and replays state, reactions and chips without voice", async ({ page, request }) => {
  const runId = uniqueId("fixture-e2e-replay");
  await seedRun(request, runId, [
    ["idle", { run_title: "E2E replay run" }],
    ["thinking", { detail: "Thinking." }],
    ["working", { detail: "Running lookup.", chips: [{ id: "tool_lookup", kind: "tool", label: "lookup_release_status", status: "running" }] }],
    ["working", { detail: "Lookup done.", reaction: { name: "nod" }, chips: [{ id: "tool_lookup", kind: "tool", label: "lookup_release_status", status: "done" }] }],
    [
      "waiting_for_approval",
      {
        speech: { text: "The note is ready for your decision.", mode: "replace", lang: "en" },
        detail: "Your decision is made in the agent console: approve or decline publish_release_note.",
        chips: [{ id: "approval_publish", kind: "approval", label: "publish_release_note", status: "waiting" }],
      },
    ],
    ["done", { detail: "Complete.", reaction: { name: "wave" } }],
  ]);
  const errors = collectErrors(page);
  await page.goto(`/history?run=${runId}`);
  await expect(page.locator(".replay-stamp")).toHaveText("Replay — historical run");
  await expect(page.locator(".replay-state-label")).toHaveText("Done");
  await expect(page.locator(".replay-title")).toHaveText("E2E replay run");
  await expect(page.locator(".replay-meta")).toContainText("voice is disabled during replay");
  await expect(page.locator(".history-item[data-selected='true'] .history-title")).toHaveText("E2E replay run");

  // Jump to the waiting segment; the face and text must agree.
  await page.locator(".segment-btn", { hasText: "Waiting for your approval" }).click();
  await expect(page.locator(".replay-state-label")).toHaveText("Waiting for your approval");
  await expect(page.locator(".replay-figure .presence-face")).toHaveAttribute("data-state", "waiting_for_approval");
  await expect(page.locator(".replay-stage .speech-bubble")).toHaveText("The note is ready for your decision.");
  await expect(page.locator(".replay-chips .chip-label").first()).toHaveText("lookup_release_status");

  // Step through with Next: shows the done reaction and complete state.
  await page.getByRole("button", { name: "Next step" }).click();
  await expect(page.locator(".replay-state-label")).toHaveText("Done");
  await expect(page.locator(".replay-figure .figure-inner")).toHaveClass(/reaction-wave/);

  // Play rewinds to the start and switches the control to Pause; pausing returns to Play.
  await page.getByRole("button", { name: "Play", exact: true }).click();
  await expect(page.getByRole("button", { name: "Pause", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Pause", exact: true }).click();
  await expect(page.getByRole("button", { name: "Play", exact: true })).toBeVisible();
  await expect(page.locator(".replay-stamp")).toHaveText("Replay — historical run");

  // The replay never opened a live subscription; no ElementSource/EventSource leak is observable, and no console errors occur.
  expect(errors.consoleErrors).toEqual([]);
  expect(errors.pageErrors).toEqual([]);
});

test("untrusted agent text stays text, CSP holds, and only local requests are made", async ({ page, request }) => {
  const runId = uniqueId("fixture-e2e-xss");
  await page.addInitScript(() => {
    (window as unknown as { __cspViolations: string[] }).__cspViolations = [];
    document.addEventListener("securitypolicyviolation", (event) => {
      (window as unknown as { __cspViolations: string[] }).__cspViolations.push(event.violatedDirective);
    });
  });
  const errors = collectErrors(page);
  await seedRun(request, runId, [
    [
      "idle",
      {
        run_title: "<img src=x onerror=\"window.__xss=1\">",
        detail: "<script>window.__xss=2</script>",
        speech: { text: "<img src=x onerror=\"window.__xss=3\"> is data, not markup.", mode: "replace", lang: "en" },
        chips: [{ id: "tool_x", kind: "tool", label: "<svg onload=\"window.__xss=4\">", status: "running" }],
      },
    ],
    ["done", { detail: "<b>not bold</b> & javascript:alert(1)" }],
  ]);
  await page.goto("/");
  await waitForRunInList(page, runId);
  await expectStageState(page, "Done");

  const xss = await page.evaluate(() => (window as unknown as { __xss?: unknown }).__xss);
  expect(xss).toBeUndefined();
  // Titles select option text, the speech bubble, detail and chips are literal text.
  await expect(page.locator("#stage-speech")).toContainText("<img src=x onerror=");
  await expect(page.locator("#view-stage .stage-detail")).toContainText("<b>not bold</b> & javascript:alert(1)");
  await expect(page.locator("#stage-chips .chip-label").first()).toHaveText("<svg onload=\"window.__xss=4\">");
  await expect(page.locator("#stage-speech img, #stage-speech script, .stage-detail script, .stage-detail b, #stage-chips svg")).toHaveCount(0);
  // The run title is in the dropdown option and facts as text, never as an element.
  await expect(page.locator("#stage-heading").locator("..").locator("img")).toHaveCount(0);

  const csp = await page.evaluate(() => (window as unknown as { __cspViolations: string[] }).__cspViolations);
  expect(csp).toEqual([]);
  expect(errors.consoleErrors).toEqual([]);
  expect(errors.pageErrors).toEqual([]);
  expect(errors.external).toEqual([]);

  // Replay view and embed view keep the same guarantees.
  await page.goto(`/history?run=${runId}`);
  await expect(page.locator(".replay-stage .speech-bubble")).toContainText("<img src=x onerror=");
  await page.goto("/");
  await waitForRunInList(page, runId);
  await page.locator(".corner-toggle").click();
  await expect(page.locator("#corner-panel .corner-panel-speech")).toContainText("<img src=x onerror=");
  expect(await page.evaluate(() => (window as unknown as { __xss?: unknown }).__xss)).toBeUndefined();
});

test("corner widget expands, shows live details, and closes with Escape", async ({ page, request }) => {
  const runId = uniqueId("fixture-e2e-corner");
  await seedRun(request, runId, [
    ["idle", { run_title: "E2E corner run" }],
    ["working", { detail: "Running lookup.", chips: [{ id: "tool_lookup", kind: "tool", label: "lookup_release_status", status: "running" }] }],
  ], { close: null });
  await page.goto("/");
  await waitForRunInList(page, runId);
  const toggle = page.locator(".corner-toggle");
  await expect(toggle).toHaveAttribute("aria-expanded", "false");
  await expect(toggle.locator(".presence-face")).toHaveCount(1);
  await toggle.click();
  await expect(toggle).toHaveAttribute("aria-expanded", "true");
  const panel = page.locator("#corner-panel");
  await expect(panel).toBeVisible();
  await expect(panel.locator(".corner-panel-head strong")).toHaveText("Working");
  await expect(panel.locator(".corner-panel-detail")).toHaveText("Running lookup.");
  await expect(panel.locator(".chip-label")).toHaveText("lookup_release_status");
  await expect(panel.locator(".corner-panel-freshness")).toContainText("Live · updated");
  await page.keyboard.press("Escape");
  await expect(panel).toBeHidden();
  await expect(toggle).toHaveAttribute("aria-expanded", "false");
  await expect(toggle).toBeFocused();
  await postBye(request, runId, 2);
});

test("embed page renders the real component in Shadow DOM and stays read-only", async ({ page, request }) => {
  const runId = uniqueId("fixture-e2e-embed");
  await seedRun(request, runId, [
    ["idle", { run_title: "E2E embed run" }],
    ["working", { detail: "Embedded tool running.", chips: [{ id: "tool_lookup", kind: "tool", label: "lookup_release_status", status: "running" }] }],
  ], { close: null });
  const errors = collectErrors(page);
  await page.goto("/embed");
  await waitForRunInList(page, runId);
  const widget = page.locator("avatar-presence");
  await expect(widget).toHaveAttribute("run-id", runId);
  await expect(widget).toHaveAttribute("mode", "stage");
  await expect(widget).toHaveAttribute("skin", "orbit");
  const shadow = widget.locator(".ap-widget");
  await expect(shadow.locator(".ap-stage .ap-state")).toHaveText("Working");
  await expect(shadow.locator(".ap-stage .ap-speech")).toHaveText("A tool or step is running.");
  await expect(shadow.locator(".ap-stage .ap-detail")).toHaveText("Embedded tool running.");
  await expect(shadow.locator(".ap-stage .ap-chip-label")).toHaveText("lookup_release_status");
  await expect(shadow.locator(".ap-stage .ap-note")).toContainText("Read-only presence");
  expect(await shadow.getByRole("button", { name: /approve|reject|decline|answer/i }).count()).toBe(0);

  // Switch the real component to corner mode and expand it inside its shadow root.
  await widget.evaluate((element) => element.setAttribute("mode", "corner"));
  await expect(shadow.locator(".ap-corner")).toBeVisible();
  await shadow.locator(".ap-corner").click();
  await expect(shadow.locator(".ap-panel")).toBeVisible();
  await expect(shadow.locator(".ap-panel .ap-state")).toHaveText("Working");
  await shadow.locator(".ap-corner").press("Escape");
  await expect(shadow.locator(".ap-panel")).toBeHidden();

  // The snippet shows the component tag and the docs make no claim of cross-origin default access.
  await expect(page.locator("#embed-snippet")).toContainText("<avatar-presence");
  await expect(page.locator(".embed-code-panel")).toContainText("AVATAR_EMBED_ORIGINS");
  expect(errors.consoleErrors).toEqual([]);
  expect(errors.pageErrors).toEqual([]);
  expect(errors.external).toEqual([]);
  await postBye(request, runId, 2);
});

test("settings: voice off by default, calm mode and skin persist, reduced motion is honoured", async ({ page, request }) => {
  const runId = uniqueId("fixture-e2e-settings");
  await seedRun(request, runId, [["idle", { run_title: "E2E settings run" }]], { close: null });
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await page.addInitScript(() => {
    const synth = window.speechSynthesis;
    if (synth) {
      const original = synth.speak.bind(synth);
      (window as unknown as { __spoken: string[] }).__spoken = [];
      synth.speak = (utterance: SpeechSynthesisUtterance) => {
        (window as unknown as { __spoken: string[] }).__spoken.push(utterance.text);
        return original(utterance);
      };
    }
  });
  await page.goto("/");
  await waitForRunInList(page, runId);
  await expect(page.locator(".stage-figure .presence-face")).toHaveAttribute("data-skin", "orbit");
  await expect(page.locator(".stage-figure .presence-face")).toHaveAttribute("data-calm", "false");

  await page.locator("#settings-button").click();
  const dialog = page.locator("#settings-dialog");
  await expect(dialog).toBeVisible();
  await expect(page.locator("#voice-toggle")).not.toBeChecked();
  await expect(dialog.locator(".fine-print")).toContainText("browsers do not expose synthesized audio");
  await expect(dialog.locator(".fine-print")).toContainText("some voices may send the final text to that provider");
  // No speech call happens while voice is off and a final answer arrives.
  await postPresence(request, runId, 1, "speaking", { speech: { text: "This should not be spoken.", mode: "final", lang: "en" } });
  await expectStageState(page, "Speaking");
  expect(await page.evaluate(() => (window as unknown as { __spoken?: string[] }).__spoken ?? [])).toEqual([]);

  // Switch skin to Mira and enable calm mode.
  await page.locator("label[for='skin-mira']").click();
  await expect(page.locator(".stage-figure .presence-face")).toHaveAttribute("data-skin", "mira");
  await page.locator("#calm-toggle").check();
  await expect(page.locator(".stage-figure .presence-face")).toHaveAttribute("data-calm", "true");
  await page.locator("#settings-dialog button[type='submit']").click();
  await expect(dialog).toBeHidden();
  const stored = await page.evaluate(() => localStorage.getItem("avatar.settings.v1"));
  expect(stored).toContain('"skin":"mira"');
  expect(stored).toContain('"calm":true');
  expect(stored).toContain('"voice":false');

  // Persisted settings survive a reload; reduced-motion turns calm behaviour on automatically.
  await page.reload();
  await expect(page.locator(".stage-figure .presence-face")).toHaveAttribute("data-skin", "mira");
  await expect(page.locator(".stage-figure .presence-face")).toHaveAttribute("data-calm", "true");
  await page.locator("#settings-button").click();
  await expect(page.locator("#calm-toggle")).toBeChecked();
  await page.keyboard.press("Escape");
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.locator("#settings-button").click();
  await expect(page.locator("#reducedStatus")).toContainText("system requests reduced motion");
});

test("mobile layout has no horizontal overflow and keeps the corner widget usable", async ({ page, request }) => {
  const runId = uniqueId("fixture-e2e-mobile");
  await seedRun(request, runId, [
    ["idle", { run_title: "E2E mobile run with a deliberately long title to test wrapping" }],
    ["waiting_for_approval", { detail: "Your decision is made in the agent console.", speech: { text: "A short note is ready for your decision.", mode: "replace", lang: "en" }, chips: [{ id: "approval_publish", kind: "approval", label: "publish_release_note", status: "waiting" }] }],
  ], { close: null });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await waitForRunInList(page, runId);
  await expectStageState(page, "Waiting for your approval");
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow).toBeLessThanOrEqual(1);
  const cornerBox = await page.locator(".corner-toggle").boundingBox();
  expect(cornerBox).not.toBeNull();
  expect((cornerBox?.x ?? 999) + (cornerBox?.width ?? 0)).toBeLessThanOrEqual(390);
  await page.locator(".corner-toggle").click();
  await expect(page.locator("#corner-panel")).toBeVisible();
  const panelBox = await page.locator("#corner-panel").boundingBox();
  expect(panelBox).not.toBeNull();
  expect((panelBox?.x ?? 999) >= 0 && (panelBox?.x ?? 0) + (panelBox?.width ?? 0) <= 390).toBe(true);
  if (process.env.AVATAR_CAPTURE === "1") {
    await page.keyboard.press("Escape");
    await page.screenshot({ path: "../docs/assets/screens/stage-mobile-orbit.png", fullPage: false });
  }
  await postBye(request, runId, 2);
});

test("stage page passes an automated accessibility scan", async ({ page, request }) => {
  const runId = uniqueId("fixture-e2e-a11y");
  await seedRun(request, runId, [
    ["idle", { run_title: "E2E accessibility run" }],
    ["working", { detail: "Checking the release checklist.", chips: [{ id: "tool_lookup", kind: "tool", label: "lookup_release_status", status: "done" }] }],
  ]);
  await page.goto("/");
  await waitForRunInList(page, runId);
  await expectStageState(page, "Working");
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
  const violations = results.violations.map((item) => `${item.id}: ${item.nodes.length} node(s)`);
  expect(violations).toEqual([]);
});
