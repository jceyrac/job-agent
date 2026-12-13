#!/usr/bin/env python
"""UserPromptSubmit hook: refuse a prompt when the subscription budget is reached.

Claude Code runs this before each prompt with a JSON object on stdin
(`session_id`, `prompt`, ... — no model id, no usage; see
`specs/048-model-routed-build/research.md`). The decision is `builder_common.decide`
over the usage snapshot the status line recorded and `.claude/budget.json`.

Exit codes (`specs/044b-dev-quality-gates/contracts/hooks.md`): 0 = accept,
2 = refuse (the message on stderr is shown to Jean Claude). A warning on an
accepted prompt is not printed here (the spike could not show one reliably): it
is left in `.claude/logs/guardrail_warning.json` and shown by the status line.
Fail open on every error, visibly. In a DeepSeek session this hook does nothing.

Dev tooling (Constitution VII, v2.1.3): no network call, no subprocess, never
logs the prompt text or a secret (FR-012). Pure stdlib.
"""
from __future__ import annotations

import importlib.util
import json
import os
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


def _check(payload, env, now, base):
    session_id = payload.get("session_id") if isinstance(payload, dict) else None
    snapshot = bc.load_snapshot(bc.snapshot_path(base))
    # The hook input carries no model id: borrow the one the status line recorded,
    # but only for this very session.
    model_id = None
    if snapshot and session_id and snapshot.get("session_id") == session_id:
        model_id = snapshot.get("model_id")
    builder, reason = bc.detect_builder(env, model_id)
    if builder == bc.DEEPSEEK:
        return 0  # the guardrail does nothing in the DeepSeek session
    cfg, config_warnings = bc.load_config(bc.config_path(base))
    decision = bc.decide(snapshot, cfg, builder, now, config_warnings)
    if decision.action == "refuse":
        bc.append_log(bc.log_path(base), "guardrail_stop", now=now, builder=builder, session_id=session_id,
                      five_hour_pct=decision.figures.get("five_hour"),
                      seven_day_pct=decision.figures.get("seven_day"))
        bc.clear_warning(base)
        sys.stderr.write(decision.message + "\n")
        return 2
    if decision.action == "warn":
        text = decision.message + (f" ({reason})" if builder == bc.UNKNOWN and reason else "")
        bc.write_warning(base, text, now)
    else:
        bc.clear_warning(base)
    return 0


def run(payload, env=None, now=None, base=None):
    """Return the hook exit code (0 accept, 2 refuse); never raises."""
    env = os.environ if env is None else env
    now = time.time() if now is None else now
    try:
        base = bc.project_dir(env) if base is None else base
        return _check(payload, env, now, base)
    except Exception as exc:  # fail open, visibly
        try:
            bc.write_warning(base, f"Guardrail error ({type(exc).__name__}): prompt accepted, usage not checked.", now)
        except Exception:
            pass
        return 0


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        payload = None
    return run(payload)


if __name__ == "__main__":
    sys.exit(main())
