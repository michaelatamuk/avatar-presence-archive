"""`avatar-adapter` CLI for the openJiuwen and JiuwenSwarm adapters."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import os
import sys
from pathlib import Path

from avatar import __version__
from avatar.config import Settings, parse_embed_origins


def _settings(home: str | None, port: int | None) -> Settings:
    base = Settings()
    return Settings(
        home=Path(home).expanduser() if home else base.home,
        port=port or base.port,
        embed_origins=parse_embed_origins(os.environ.get("AVATAR_EMBED_ORIGINS")),
    )


def _cmd_openjiuwen(args: argparse.Namespace) -> int:
    try:
        from avatar.adapters.openjiuwen.demo_agent import (
            DEFAULT_PROMPT,
            DEFAULT_TITLE,
            DemoConfigError,
            live_model_config_from_env,
            run_demo_mission,
        )
    except ModuleNotFoundError:
        print(
            "avatar-adapter: the openJiuwen extra is not installed in this interpreter.\n"
            "Install it with: uv sync --extra openjiuwen  (or pip install 'openjiuwen-avatar[openjiuwen]')",
            file=sys.stderr,
        )
        return 2

    mode = (
        "scripted"
        if args.scripted
        else "live"
        if args.live
        else ("live" if live_model_config_from_env() else "scripted")
    )
    if not args.scripted and not args.live and mode == "scripted":
        print("No model key found; using --scripted mode (deterministic, no network).", file=sys.stderr)
    if args.simulated_answer and mode != "scripted":
        print("avatar-adapter: --simulated-answer is only allowed with --scripted.", file=sys.stderr)
        return 2
    settings = _settings(args.home, args.port)
    try:
        result = asyncio.run(
            run_demo_mission(
                settings,
                mode=mode,
                base_url=args.url.rstrip("/"),
                scenario=args.scenario,
                simulated_answer=args.simulated_answer,
                prompt=args.prompt or DEFAULT_PROMPT,
                title=args.title or DEFAULT_TITLE,
                run_suffix=args.suffix,
                dwell_seconds=args.dwell,
            )
        )
    except DemoConfigError as exc:
        print(f"avatar-adapter: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("Stopped.", file=sys.stderr)
        return 130
    print(f"run_id: {result.run_id}")
    print(f"status: {result.status}")
    if result.answer:
        print(f"answer: {result.answer}")
    if result.outbox:
        print(f"outbox: {result.outbox}")
    if result.error:
        print(f"detail: {result.error}")
    return 0 if result.status == "done" else 1


def _cmd_swarm(args: argparse.Namespace) -> int:
    try:
        from avatar.adapters.jiuwenswarm.bridge import run_swarm_bridge
    except ModuleNotFoundError as exc:  # pragma: no cover - optional path
        print(f"avatar-adapter: JiuwenSwarm bridge is unavailable ({type(exc).__name__}).", file=sys.stderr)
        return 2
    settings = _settings(args.home, args.port)
    return asyncio.run(
        run_swarm_bridge(
            settings,
            session_id=args.session,
            base_url=args.url.rstrip("/"),
            data_dir=Path(args.data_dir).expanduser() if args.data_dir else None,
            history_file=Path(args.history_file).expanduser() if args.history_file else None,
            once=args.once,
            follow=not args.once,
            poll_interval=args.poll_interval,
            idle_timeout=args.idle_timeout,
        )
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="avatar-adapter", description="Drive Avatar from real agent runtimes."
    )
    parser.add_argument("--version", action="version", version=f"avatar-adapter {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--home", help="Avatar home (used for the demo outbox)")
    common.add_argument("--port", type=int, help="Local Avatar port")
    common.add_argument("--url", default="http://127.0.0.1:8790", help="Running Avatar server URL")

    p_oj = sub.add_parser(
        "openjiuwen",
        parents=[common],
        help="Run the real openJiuwen demo mission and drive Avatar (thinking, working, approval wait, answer, done/failed).",
    )
    group = p_oj.add_mutually_exclusive_group()
    group.add_argument(
        "--scripted",
        action="store_true",
        help="Use the deterministic scripted model with the real runtime/rails (no key).",
    )
    group.add_argument(
        "--live",
        action="store_true",
        help="Use a real model from the environment; approvals are answered at the terminal.",
    )
    p_oj.add_argument(
        "--simulated-answer",
        choices=["approve", "reject"],
        help="Scripted mode only: simulate the human decision and label the run accordingly.",
    )
    p_oj.add_argument(
        "--scenario",
        choices=["approve", "fail"],
        default="approve",
        help="'fail' (scripted only) raises a model error after the lookup tool.",
    )
    p_oj.add_argument("--prompt", help="Override the demo mission prompt.")
    p_oj.add_argument("--title", help="Run title shown in Avatar.")
    p_oj.add_argument("--suffix", help="Suffix for the run id.")
    p_oj.add_argument(
        "--dwell", type=float, default=0.8, help="Seconds to hold the speaking state before done."
    )
    p_oj.set_defaults(func=_cmd_openjiuwen)

    p_sw = sub.add_parser(
        "swarm",
        parents=[common],
        help="Observe a running JiuwenSwarm session from its persisted history.jsonl (read-only).",
    )
    p_sw.add_argument("--session", help="JiuwenSwarm session id (locates its history.jsonl).")
    p_sw.add_argument(
        "--history-file",
        help="Explicit history.jsonl path (overrides session lookup; for tests and unusual layouts).",
    )
    p_sw.add_argument(
        "--data-dir",
        help="JiuwenSwarm data root (default: JIUWENSWARM_DATA_DIR / JIUWENSWARM_HOME / ~/.jiuwenswarm).",
    )
    p_sw.add_argument(
        "--once", action="store_true", help="Replay the current file and stop instead of polling for more."
    )
    p_sw.add_argument(
        "--poll-interval", type=float, default=0.35, help="Seconds between polls while following."
    )
    p_sw.add_argument(
        "--idle-timeout",
        type=float,
        default=30.0,
        help="Stop following after this many seconds without file growth at a terminal state.",
    )
    p_sw.set_defaults(func=_cmd_swarm)
    return parser


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        with contextlib.suppress(Exception):
            sys.stdout.reconfigure(encoding="utf-8")
            sys.stderr.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
