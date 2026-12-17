"""`avatar` CLI: serve, demo, doctor, version, and local run archive controls."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

import httpx
import uvicorn
from filelock import Timeout

from avatar import __version__
from avatar.application.runtime import Runtime
from avatar.config import Settings, parse_embed_origins
from avatar.domain.errors import AvatarError
from avatar.domain.reducer import reduce_messages
from avatar.domain.states import MessageType, provenance_for
from avatar.interfaces.cli.demo import ServerThread, stream_fixtures
from avatar.interfaces.cli.doctor import build_doctor_report, print_doctor
from avatar.interfaces.server.app import create_app
from avatar.sdk.emitter import PresenceClientError
from avatar.store.archive import Archive, dump_export, export_file_mode, validate_run_id


def _settings_from_args(args: argparse.Namespace) -> Settings:
    home = Path(args.home).expanduser() if getattr(args, "home", None) else Settings().home
    port = int(args.port) if getattr(args, "port", None) else Settings().port
    embed = parse_embed_origins(os.environ.get("AVATAR_EMBED_ORIGINS"))
    return Settings(home=home, port=port, embed_origins=embed)


def _cmd_version(_: argparse.Namespace) -> int:
    print(f"avatar {__version__}")
    return 0


def _cmd_doctor(args: argparse.Namespace) -> int:
    settings = _settings_from_args(args)
    report = build_doctor_report(settings, check_openjiuwen=not args.no_openjiuwen)
    print_doctor(report, as_json=args.json)
    if args.strict:
        oj = report["openjiuwen"]
        if not report["ready"] or not oj.get("installed") or not oj.get("rails_ok"):
            return 1
    return 0 if report["ready"] else 1


def _cmd_serve(args: argparse.Namespace) -> int:
    settings = _settings_from_args(args)
    runtime = Runtime(settings)
    try:
        runtime.start()
    except AvatarError as exc:
        print(f"avatar: {exc.message}", file=sys.stderr)
        return 1
    app = create_app(runtime)
    print(f"Avatar {__version__} at {settings.canonical_origin}/")
    print("Local only (127.0.0.1). Press Ctrl+C to stop.")
    try:
        uvicorn.run(
            app,
            host="127.0.0.1",
            port=settings.port,
            proxy_headers=False,
            ws="websockets-sansio",
            ws_max_size=16 * 1024,
            log_level=args.log_level,
            access_log=not args.no_access_log,
        )
    finally:
        if runtime.started:
            asyncio.run(runtime.close())
    return 0


def _cmd_demo(args: argparse.Namespace) -> int:
    settings = _settings_from_args(args)
    server_thread: ServerThread | None = None
    runtime: Runtime | None = None
    if args.serve:
        runtime = Runtime(settings)
        try:
            runtime.start()
        except AvatarError as exc:
            print(f"avatar: {exc.message}", file=sys.stderr)
            return 1
        server_thread = ServerThread(runtime)
        if not server_thread.start():
            print("avatar: the local server did not start.", file=sys.stderr)
            server_thread.stop()
            asyncio.run(runtime.close())
            return 1
        base_url = settings.canonical_origin
        print(f"Avatar {__version__} is live at {base_url}/")
        print(
            "Streaming deterministic fixture runs (no model, key, or network). The release check is streamed last."
        )
    else:
        base_url = args.url.rstrip("/")
    try:
        run_ids = asyncio.run(stream_fixtures(base_url, suffix=args.suffix, speed=args.speed))
        print(f"Done: {len(run_ids)} fixture run(s) archived.")
        print(f"Open {base_url}/ to watch the stage, corner widget, and replay.")
        if server_thread is not None and not args.exit_after:
            print("Keep this process running; press Ctrl+C to stop the local server.")
            while server_thread.thread.is_alive():
                time.sleep(0.4)
    except PresenceClientError as exc:
        print(
            f"avatar: {exc.message} ({exc.code}). Is `avatar serve` running at {base_url}?", file=sys.stderr
        )
        return 1
    except KeyboardInterrupt:
        print("Stopping.")
    finally:
        if server_thread is not None:
            server_thread.stop()
        if runtime is not None and runtime.started:
            asyncio.run(runtime.close())
    return 0


def _run_payload(settings: Settings, run_id: str) -> dict[str, Any]:
    validate_run_id(run_id)
    archive = Archive(settings)
    runs = archive.load_all(repair=False)
    messages = runs.get(run_id)
    if messages is None:
        raise AvatarError("Run not found.", code="run_not_found", status_code=404)
    snapshot = reduce_messages(messages).to_dict()
    closed = any(message.get("type") == MessageType.BYE.value for message in messages)
    summary = {
        "run_id": run_id,
        "title": snapshot.get("run_title") or run_id,
        "state": snapshot.get("state"),
        "seq": snapshot.get("seq"),
        "closed": closed,
        "messages": len(messages),
        "updated_at": snapshot.get("updated_at"),
        "provenance": provenance_for(run_id),
        "has_speech": snapshot.get("speech") is not None,
    }
    return {
        "run_id": run_id,
        "provenance": provenance_for(run_id),
        "closed": closed,
        "snapshot": snapshot,
        "messages": messages,
        "summary": summary,
    }


def _server_or_offline(settings: Settings, http_call: Any, offline_call: Any) -> None:
    archive = Archive(settings)
    lock = archive.home_lock()
    try:
        lock.acquire(timeout=0)
    except Timeout:
        try:
            with httpx.Client(base_url=settings.canonical_origin, timeout=10.0) as client:
                http_call(client)
            return
        except httpx.HTTPError as exc:
            raise AvatarError(
                "The Avatar server holds the home lock but is not reachable.",
                code="home_locked",
                details={"url": settings.canonical_origin},
            ) from exc
    try:
        offline_call()
    finally:
        lock.release()


def _cmd_runs_list(args: argparse.Namespace) -> int:
    settings = _settings_from_args(args)
    archive = Archive(settings)
    runs = archive.load_all(repair=False)
    summaries: list[dict[str, Any]] = []
    for run_id, messages in runs.items():
        snapshot = reduce_messages(messages).to_dict()
        summaries.append(
            {
                "run_id": run_id,
                "title": snapshot.get("run_title") or run_id,
                "state": snapshot.get("state"),
                "closed": any(m.get("type") == "bye" for m in messages),
                "messages": len(messages),
                "updated_at": snapshot.get("updated_at"),
                "provenance": provenance_for(run_id),
            }
        )
    summaries.sort(key=lambda item: (item.get("updated_at") or "", item["run_id"]), reverse=True)
    if args.json:
        print(json.dumps({"runs": summaries}, ensure_ascii=False, indent=2))
        return 0
    if not summaries:
        print("No runs archived yet. Run `avatar demo --serve` first.")
        return 0
    for run in summaries:
        closed = "closed" if run["closed"] else "open"
        print(f"{run['run_id']}  [{run['state']}]  {run['messages']} msgs  {closed}  {run['title']}")
    return 0


def _cmd_runs_show(args: argparse.Namespace) -> int:
    settings = _settings_from_args(args)
    payload = _run_payload(settings, args.run_id)
    print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


def _cmd_runs_export(args: argparse.Namespace) -> int:
    settings = _settings_from_args(args)
    payload = {
        "protocol": "avatar.presence",
        "protocol_version": 1,
        "exported_by": f"avatar {__version__}",
        **_run_payload(settings, args.run_id),
    }
    text = dump_export(payload)
    if args.out:
        target = Path(args.out).expanduser()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text + "\n", encoding="utf-8")
        export_file_mode(target)
        print(f"Exported {args.run_id} to {target}")
    else:
        print(text)
    return 0


def _cmd_runs_delete(args: argparse.Namespace) -> int:
    settings = _settings_from_args(args)
    validate_run_id(args.run_id)

    def http_call(client: httpx.Client) -> None:
        response = client.delete(f"/api/runs/{args.run_id}", headers={"X-Avatar-Client": "cli"})
        if response.status_code >= 400:
            body = response.json()
            err = body.get("error", {})
            raise AvatarError(
                str(err.get("message", "Delete failed.")),
                code=str(err.get("code", "delete_failed")),
                status_code=response.status_code,
            )

    def offline_call() -> None:
        archive = Archive(settings)
        if args.run_id not in archive.run_ids():
            raise AvatarError("Run not found.", code="run_not_found", status_code=404)
        archive.delete(args.run_id)

    _server_or_offline(settings, http_call, offline_call)
    print(f"Deleted {args.run_id}.")
    return 0


def _cmd_runs_clear(args: argparse.Namespace) -> int:
    if not args.yes:
        print("Refusing to delete every run without --yes.", file=sys.stderr)
        return 2
    settings = _settings_from_args(args)

    def http_call(client: httpx.Client) -> None:
        response = client.delete("/api/runs", headers={"X-Avatar-Client": "cli"})
        if response.status_code >= 400:
            raise AvatarError("Clear failed.", code="clear_failed", status_code=response.status_code)
        removed = int(response.json().get("removed", 0))
        print(f"Deleted {removed} run(s).")

    def offline_call() -> None:
        removed = Archive(settings).clear()
        print(f"Deleted {removed} run(s).")

    _server_or_offline(settings, http_call, offline_call)
    return 0


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--home", help="Avatar home directory (default: AVATAR_HOME or ~/.avatar)")
    common.add_argument("--port", type=int, help="Local port (default: AVATAR_PORT or 8790)")

    parser = argparse.ArgumentParser(
        prog="avatar", description="Avatar — the presence layer for openJiuwen agents."
    )
    parser.add_argument("--version", action="version", version=f"avatar {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_version = sub.add_parser("version", help="Print the version.")
    p_version.set_defaults(func=_cmd_version)

    p_doctor = sub.add_parser(
        "doctor", parents=[common], help="Check environment, build, archive, and runtime imports."
    )
    p_doctor.add_argument("--json", action="store_true", help="Print JSON.")
    p_doctor.add_argument(
        "--strict", action="store_true", help="Fail unless the openJiuwen extra also imports."
    )
    p_doctor.add_argument("--no-openjiuwen", action="store_true", help="Skip the openJiuwen import probe.")
    p_doctor.set_defaults(func=_cmd_doctor)

    p_serve = sub.add_parser("serve", parents=[common], help="Run the local Avatar server on 127.0.0.1.")
    p_serve.add_argument("--log-level", default="info", choices=["critical", "error", "warning", "info"])
    p_serve.add_argument("--no-access-log", action="store_true")
    p_serve.set_defaults(func=_cmd_serve)

    p_demo = sub.add_parser("demo", parents=[common], help="Stream deterministic fixture runs to Avatar.")
    p_demo.add_argument("--url", default="http://127.0.0.1:8790", help="Running Avatar server URL.")
    p_demo.add_argument(
        "--serve", action="store_true", help="Host Avatar in this process while streaming fixtures."
    )
    p_demo.add_argument(
        "--speed", type=float, default=1.0, help="Pacing multiplier (0 is as fast as possible)."
    )
    p_demo.add_argument("--suffix", help="Suffix for run ids (default: unique time + random).")
    p_demo.add_argument(
        "--exit-after", action="store_true", help="With --serve: stop after streaming instead of waiting."
    )
    p_demo.set_defaults(func=_cmd_demo)

    p_runs = sub.add_parser("runs", help="List, show, export, delete, or clear local run archives.")
    runs_sub = p_runs.add_subparsers(dest="runs_command", required=True)

    p_list = runs_sub.add_parser("list", parents=[common], help="List archived runs.")
    p_list.add_argument("--json", action="store_true")
    p_list.set_defaults(func=_cmd_runs_list)

    p_show = runs_sub.add_parser("show", parents=[common], help="Show a run as JSON.")
    p_show.add_argument("run_id")
    p_show.set_defaults(func=_cmd_runs_show)

    p_export = runs_sub.add_parser("export", parents=[common], help="Export a run as JSON.")
    p_export.add_argument("run_id")
    p_export.add_argument("--out", help="Write to this file instead of stdout.")
    p_export.set_defaults(func=_cmd_runs_export)

    p_delete = runs_sub.add_parser(
        "delete", parents=[common], help="Delete one run (via the server when it is running)."
    )
    p_delete.add_argument("run_id")
    p_delete.set_defaults(func=_cmd_runs_delete)

    p_clear = runs_sub.add_parser("clear", parents=[common], help="Delete every run (requires --yes).")
    p_clear.add_argument("--yes", action="store_true")
    p_clear.set_defaults(func=_cmd_runs_clear)
    return parser


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        # Some redirected streams are not reconfigurable; output still works without UTF-8 setup.
        with contextlib.suppress(Exception):
            sys.stdout.reconfigure(encoding="utf-8")
            sys.stderr.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except AvatarError as exc:
        print(f"avatar: {exc.message} ({exc.code})", file=sys.stderr)
        return 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
