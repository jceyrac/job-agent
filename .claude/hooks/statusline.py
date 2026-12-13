#!/usr/bin/env python
"""Status-line command: shows the builder and the budget, records the usage.

Claude Code runs this on every refresh with a JSON object on stdin (shape in
`specs/048-model-routed-build/research.md`: `model.id`, `session_id`, and for a
subscription session after its first response `rate_limits.five_hour|seven_day`
= `{used_percentage (percent), resets_at (epoch seconds)}`). It prints one line
and, in a subscription session, records the latest figures in
`.claude/logs/usage_snapshot.json` for the prompt hook (`budget_guard.py`).

Dev tooling (Constitution VII, v2.1.3): no network call, no secret read into
output or logs, never raises (FR-012). Pure stdlib.
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import sys
import time
from pathlib import Path



def _load_common():
    """Load the sibling module by file path (the repo forbids import-path edits)."""
    path = Path(__file__).resolve().parent / "builder_common.py"
    spec = importlib.util.spec_from_file_location("builder_common", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses resolve their module through sys.modules
    spec.loader.exec_module(module)
    return module


bc = _load_common()

RED = "\x1b[31m"
RESET = "\x1b[0m"


def _red(text):
    return f"{RED}{text}{RESET}"


_MARKER_MAX_AGE = 14 * 86400


def _seen_marker(base, session_id):
    """One marker file per session: creating it atomically decides who logs the start."""
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", str(session_id))[:64]
    return Path(base) / ".claude" / "logs" / "sessions" / safe


def _first_time(base, session_id, now):
    """True only for the one refresh that creates the session's marker (race-free)."""
    if not session_id:
        return False
    marker = _seen_marker(base, session_id)
    if not bc.create_private_exclusive(marker):
        return False
    for old in marker.parent.iterdir():  # markers are tiny; drop the ones from old sessions
        try:
            if old != marker and now - old.stat().st_mtime > _MARKER_MAX_AGE:
                old.unlink()
        except OSError:
            pass
    return True


def _window(payload, key):
    """The window as {used_percentage, resets_at} if well-formed, else None."""
    rl = payload.get("rate_limits")
    w = rl.get(key) if isinstance(rl, dict) else None
    if not isinstance(w, dict):
        return None
    used, resets = w.get("used_percentage"), w.get("resets_at")
    if isinstance(used, bool) or not isinstance(used, (int, float)):
        return None
    if isinstance(resets, bool) or not isinstance(resets, (int, float)):
        return None
    return {"used_percentage": used, "resets_at": resets}


def _segment(label, window, threshold, now):
    if window["resets_at"] <= now:
        return f"{label} reset"
    return (f"{label} {bc._pct(window['used_percentage'])} "
            f"(resets {bc.format_reset(window['resets_at'])}) /{threshold:g}")


def render(payload, env, now, base):
    model = payload.get("model")
    model_id = model.get("id") if isinstance(model, dict) else None
    session_id = payload.get("session_id")
    builder, reason = bc.detect_builder(env, model_id)

    bc.ensure_config(base, now=now)  # first run: defaults file + one log line
    cfg, warnings = bc.load_config(bc.config_path(base))

    five, week = _window(payload, "five_hour"), _window(payload, "seven_day")
    first = _first_time(base, session_id, now)

    if builder == bc.SUBSCRIPTION and (five or week):
        bc.write_snapshot(bc.snapshot_path(base), {
            "recorded_at": now, "session_id": session_id, "builder": builder,
            "model_id": model_id, "five_hour": five, "seven_day": week,
        })
    if first:
        fields = {"builder": builder, "session_id": session_id}
        if builder == bc.SUBSCRIPTION:
            fields.update(five_hour_pct=five["used_percentage"] if five else None,
                          seven_day_pct=week["used_percentage"] if week else None)
        bc.append_log(bc.log_path(base), "session_start", now=now, **fields)

    if builder == bc.DEEPSEEK:
        return f"DEEPSEEK | {model_id or 'model unknown'}"
    if builder == bc.UNKNOWN:
        return _red(f"BUILDER UNKNOWN: {reason}")

    parts = ["SUBSCRIPTION"]
    if five:
        parts.append(_segment("5h", five, cfg["five_hour"], now))
    if week:
        parts.append(_segment("week", week, cfg["weekly"], now))
    if not (five or week):
        parts.append("usage: unknown — check /usage")
    line = " | ".join(parts)
    shown = list(warnings)
    hook_warning = bc.read_warning(base, now)  # left by the prompt hook on the last prompt
    if hook_warning:
        shown.append(hook_warning)
    if shown:
        line += " | " + _red("GUARDRAIL OFF: " + " ".join(shown))
    return line


def run(payload, env=None, now=None, base=None):
    """Return the status line; never raises."""
    try:
        env = os.environ if env is None else env
        now = time.time() if now is None else now
        base = bc.project_dir(env) if base is None else base
        return render(payload, env, now, base)
    except Exception as exc:
        return f"statusline error: {type(exc).__name__}"


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        payload = None
    print(run(payload))
    return 0


if __name__ == "__main__":
    sys.exit(main())
