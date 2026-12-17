"""Regenerate the shared golden fixtures read by both Python and TypeScript tests."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from avatar.domain.reducer import reduce_messages
from avatar.domain.states import REACTIONS, STATES

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tests" / "fixtures" / "golden"


def msg(seq: int, msg_type: str = "presence", **fields: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "protocol": "avatar.presence",
        "version": 1,
        "type": msg_type,
        "id": f"msg_{seq:03d}",
        "run_id": fields.pop("run_id", "fixture-golden"),
        "seq": seq,
        "ts": f"2026-12-17T10:00:{seq:02d}.000Z",
    }
    base.update(fields)
    return base


def chip(cid: str, kind: str, label: str, status: str, detail: str | None = None) -> dict[str, Any]:
    data: dict[str, Any] = {"id": cid, "kind": kind, "label": label, "status": status}
    if detail is not None:
        data["detail"] = detail
    return data


def write(name: str, messages: list[dict[str, Any]]) -> None:
    snapshot = reduce_messages(messages).to_dict()
    payload = {"name": name, "messages": messages, "expected": snapshot}
    (OUT / f"{name}.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"{name}: {len(messages)} messages -> state={snapshot['state']} closed={snapshot['closed']}")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)

    approval = [
        msg(
            0, state="idle", run_title="Release status note", source={"adapter": "fixture", "event": "start"}
        ),
        msg(1, state="thinking", detail="Reading the request."),
        msg(
            2,
            state="working",
            chips=[chip("tool_lookup", "tool", "lookup_release_status", "running")],
            detail="Checking the release checklist.",
        ),
        msg(
            3,
            state="working",
            reaction={"name": "nod"},
            chips=[chip("tool_lookup", "tool", "lookup_release_status", "done", "Checklist is green.")],
            detail="Checklist found; preparing the note.",
        ),
        msg(
            4,
            state="waiting_for_approval",
            speech={"text": "The note is ready for your decision.", "mode": "replace", "lang": "en"},
            detail="Your decision is made in the agent console: approve or decline publish_release_note.",
            chips=[chip("approval_publish", "approval", "publish_release_note", "waiting")],
            source={"adapter": "fixture", "event": "approval_waiting"},
        ),
        msg(
            5,
            state="working",
            reaction={"name": "nod"},
            chips=[chip("approval_publish", "approval", "publish_release_note", "running")],
            detail="Approved in the agent console; publishing the local note.",
        ),
        msg(
            6,
            state="speaking",
            speech={
                "text": "Release check passed. A short status note is ready.",
                "mode": "final",
                "lang": "en",
            },
            chips=[chip("approval_publish", "approval", "publish_release_note", "done")],
        ),
        msg(7, state="done", reaction={"name": "wave"}, detail="Run completed."),
        msg(8, "bye", reason="completed"),
    ]
    write("approval_flow", approval)

    ask_cancel = [
        msg(0, state="idle", run_title="Clarify the audience"),
        msg(
            1,
            state="waiting_for_input",
            detail="Needs your answer in the agent console.",
            chips=[chip("input_audience", "input", "audience", "waiting")],
            speech={"text": "Who is this note for?", "mode": "replace"},
        ),
        msg(
            2,
            state="working",
            detail="Answer received; continuing.",
            chips=[chip("input_audience", "input", "audience", "done")],
        ),
        msg(3, state="cancelled", detail="Run was cancelled before completion."),
        msg(4, "bye", reason="cancelled"),
    ]
    write("ask_cancel", ask_cancel)

    failure = [
        msg(0, state="idle", run_title="Publish with a failing tool"),
        msg(1, state="thinking"),
        msg(2, state="working", chips=[chip("tool_publish", "tool", "publish_release_note", "running")]),
        msg(
            3,
            state="failed",
            detail="The demo tool failed. Nothing was published.",
            chips=[chip("tool_publish", "tool", "publish_release_note", "failed", "Simulated failure.")],
        ),
        msg(4, "bye", reason="error"),
    ]
    write("failure_bye", failure)

    speech: list[dict[str, Any]] = [
        msg(0, state="idle", run_title="Speech, moods and reactions", mood=["calm", "focused"]),
        msg(1, state="working", mood=[], speech={"text": "Hello", "mode": "replace", "lang": "en"}),
        msg(2, state="working", speech={"text": ", world", "mode": "append", "lang": "fr"}),
        msg(3, state="working", reaction={"name": "nod"}),
        msg(4, state="working", reaction={"name": "wave"}, speech={"text": "!", "mode": "final"}),
        msg(5, state="working", reaction={"name": "shrug"}, speech={"text": "ignored", "mode": "append"}),
        msg(6, state="working", reaction={"name": "cheer"}, speech={"text": "Fresh", "mode": "replace"}),
        msg(7, state="working", reaction={"name": "concern"}, speech={"text": "", "mode": "final"}),
        msg(8, state="working", speech=None),
        msg(9, state="working", speech={"text": "", "mode": "final"}),
        msg(10, state="speaking", mood=["pleased", "curious"], speech={"text": "x" * 12, "mode": "replace"}),
        msg(11, state="speaking", speech={"text": "y" * 12, "mode": "append"}),
        msg(12, state="done", speech={"text": "z" * 12, "mode": "append"}),
        msg(13, state="done", speech={"text": "final", "mode": "final", "lang": "de"}),
    ]
    # Every reaction should appear in the golden set.
    for index, name in enumerate(REACTIONS):
        speech.insert(3 + index, msg(-1, state="working", reaction={"name": name}))
    for index, item in enumerate(speech):
        item["seq"] = index
        item["id"] = f"msg_{index:03d}"
        item["ts"] = f"2026-12-17T10:00:{index:02d}.000Z"
    write("speech_moods_reactions", speech)

    chip_messages = [msg(0, state="working", run_title="Chips", detail="Initial.")]
    chips = [chip("c00", "tool", "zero", "running")]
    chip_messages.append(msg(1, state="working", chips=chips))
    # Upsert c00 moves it to the end; c01..c20 push the oldest out.
    for i in range(1, 22):
        cid = f"c{i:02d}"
        chip_messages.append(msg(1 + i, state="working", chips=[chip(cid, "step", f"step {i}", "done")]))
    chip_messages.append(
        msg(23, state="working", chips=[chip("c20", "step", "step 20 updated", "running", "again")])
    )
    chip_messages.append(
        msg(
            24,
            state="working",
            chips_remove=["c02", "c03", "missing"],
            chips=[chip("c25", "tool", "new tool", "done")],
        )
    )
    write("chips", chip_messages)

    untrusted = [
        msg(
            0,
            state="idle",
            run_title="<img src=x onerror=alert(1)>",
            detail="<script>alert('detail')</script>",
            speech={
                "text": '<b onclick="alert(1)">not bold</b> & <iframe src=//evil></iframe>',
                "mode": "replace",
                "lang": "en",
            },
            source={"adapter": "fixture", "event": "untrusted"},
        ),
        msg(
            1,
            state="working",
            detail="Line one\nLine two\tTabbed — 安全 🚀 https://example.invalid/path?q=<x>",
            chips=[chip("tool_x", "tool", "<img src=x onerror=alert(2)>", "done", '"><svg onload=alert(3)>')],
            reaction={"name": "nod"},
        ),
        msg(
            2,
            state="speaking",
            speech={"text": "javascript:alert(1) ' \" ` ${x} </script>", "mode": "append"},
        ),
        msg(3, state="done", detail=None, speech={"text": "", "mode": "final"}),
    ]
    write("untrusted_text", untrusted)

    # Sanity: every state is represented across the fixtures.
    seen: set[str] = set()
    for item in [approval, ask_cancel, failure, speech, untrusted]:
        for message in item:
            if message.get("type") == "presence":
                seen.add(str(message["state"]))
    missing = set(STATES) - seen
    assert not missing, f"missing states in golden set: {missing}"


if __name__ == "__main__":
    main()
