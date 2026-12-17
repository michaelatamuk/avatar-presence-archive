"""`avatar doctor`: environment, packaged build, archive, and pinned runtime imports."""

from __future__ import annotations

import contextlib
import importlib
import io
import json
import os
import platform
import sys
from pathlib import Path
from typing import Any

from avatar import PROTOCOL, PROTOCOL_VERSION, __version__
from avatar.config import Settings
from avatar.protocol.codec import get_schema
from avatar.store.archive import Archive

_MODEL_ENV_NAMES = (
    "OPENJIUWEN_API_KEY",
    "DEEPSEEK_API_KEY",
    "ANTHROPIC_API_KEY",
    "OPENAI_API_KEY",
    "AVATAR_API_KEY",
)


def _static_build_info() -> dict[str, Any]:
    dist = Path(__file__).resolve().parents[2] / "static" / "dist"
    index = dist / "index.html"
    widget = dist / "embed" / "avatar-widget.js"
    assets = list((dist / "assets").glob("*")) if (dist / "assets").is_dir() else []
    return {
        "present": index.is_file() and widget.is_file() and len(assets) > 0,
        "index": index.is_file(),
        "widget": widget.is_file(),
        "asset_count": len(assets),
        "path": str(dist),
    }


def _openjiuwen_info() -> dict[str, Any]:
    info: dict[str, Any] = {
        "installed": False,
        "rails_ok": False,
        "version": None,
        "module_path": None,
        "error": None,
    }
    sink_out, sink_err = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(sink_out), contextlib.redirect_stderr(sink_err):
            module = importlib.import_module("openjiuwen")
            from openjiuwen.core.single_agent import ReActAgent  # noqa: F401
            from openjiuwen.harness.rails.interrupt import AskUserRail, ConfirmInterruptRail  # noqa: F401
        info.update(
            installed=True,
            rails_ok=True,
            version=getattr(module, "__version__", "unknown"),
            module_path=str(getattr(module, "__file__", "")),
        )
    except Exception as exc:  # pragma: no cover - depends on optional extra
        info["error"] = type(exc).__name__
    return info


def build_doctor_report(settings: Settings, *, check_openjiuwen: bool = True) -> dict[str, Any]:
    schema_ok = True
    try:
        get_schema()
    except Exception:  # pragma: no cover - packaged resource missing
        schema_ok = False
    static = _static_build_info()
    archive = Archive(settings)
    runs = archive.load_all(repair=False) if archive.runs_dir.exists() else {}
    try:
        archive.ensure_home()
        home_writable = os.access(settings.home, os.W_OK)
    except OSError:
        home_writable = False
    configured = [name for name in _MODEL_ENV_NAMES if bool(os.environ.get(name))]
    report: dict[str, Any] = {
        "avatar_version": __version__,
        "python": sys.version.split()[0],
        "platform": platform.system(),
        "protocol": PROTOCOL,
        "protocol_version": PROTOCOL_VERSION,
        "schema_ok": schema_ok,
        "static_build": static,
        "ready": schema_ok and static["present"],
        "home": str(settings.home),
        "home_writable": home_writable,
        "runs_archived": len(runs),
        "messages_archived": sum(len(messages) for messages in runs.values()),
        "embed_origins_configured": len(settings.embed_origins),
        "model_configured": bool(configured),
        "model_env_names_present": configured,
        "openjiuwen": _openjiuwen_info() if check_openjiuwen else {"checked": False},
    }
    return report


def print_doctor(report: dict[str, Any], *, as_json: bool) -> None:
    if as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return
    print(f"Avatar {report['avatar_version']} · protocol {report['protocol']} v{report['protocol_version']}")
    print(f"Python {report['python']} on {report['platform']}")
    print(f"Schema: {'ok' if report['schema_ok'] else 'MISSING'}")
    static = report["static_build"]
    print(f"Web build: {'ok' if static['present'] else 'MISSING'} ({static['asset_count']} assets)")
    print(f"Home: {report['home']} ({'writable' if report['home_writable'] else 'not writable'})")
    print(f"Archive: {report['runs_archived']} run(s), {report['messages_archived']} message(s)")
    print(f"Embed origins configured: {report['embed_origins_configured']}")
    print(
        f"Model configured: {'yes' if report['model_configured'] else 'no'} ({', '.join(report['model_env_names_present']) or 'no provider key env set'})"
    )
    oj = report["openjiuwen"]
    if oj.get("checked") is False:
        print("openJiuwen: not checked")
    elif oj.get("installed"):
        print(f"openJiuwen: {oj['version']} at {oj['module_path']}")
        print(f"Rails import: {'ok' if oj['rails_ok'] else 'FAILED'}")
    else:
        print("openJiuwen: not available in this interpreter (install the `openjiuwen` extra for live runs)")
    print(f"Ready: {'yes' if report['ready'] else 'no'}")
