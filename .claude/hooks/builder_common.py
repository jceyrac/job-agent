"""Shared, pure-stdlib logic for the builder guardrail (spec 048).

Used by `statusline.py` (shows the builder and the budget, records the usage
snapshot) and `budget_guard.py` (the UserPromptSubmit hook that refuses a prompt
at the budget). Keeping the decision here means the two scripts cannot disagree
about which builder runs or what the thresholds are.

Dev tooling (Constitution VII, v2.1.3): this module may name providers and their
variables, never outputs or logs a secret value, makes no network call and
spawns no subprocess (FR-012). Every path fails open: a broken guardrail never
blocks work, it says so.
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

SUBSCRIPTION = "SUBSCRIPTION"
DEEPSEEK = "DEEPSEEK"
UNKNOWN = "UNKNOWN"

DEFAULT_CONFIG = {"weekly": 60, "five_hour": 85, "freshness_minutes": 30}
CONFIG_RELPATH = ".claude/budget.json"

# The one line pasted in the DeepSeek terminal after a refusal (US3-3, FR-009).
CONTINUATION_LINE = (
    "Continue /speckit-implement for the current spec at the first unticked task "
    "in tasks.md. First run git status and report uncommitted changes; ask me "
    "whether to keep or discard them before doing anything else."
)

# Fields allowed in a usage-log line: nothing else can leak into the log.
_LOG_FIELDS = ("builder", "five_hour_pct", "seven_day_pct", "session_id", "path", "reason")


# --- paths ------------------------------------------------------------------

def project_dir(env=None) -> Path:
    env = os.environ if env is None else env
    return Path(env.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])


def config_path(base: Path) -> Path:
    return Path(base) / ".claude" / "budget.json"


def snapshot_path(base: Path) -> Path:
    return Path(base) / ".claude" / "logs" / "usage_snapshot.json"


def log_path(base: Path) -> Path:
    return Path(base) / ".claude" / "logs" / "builder_usage.jsonl"


# --- builder detection (FR-001, FR-005) ----------------------------------------

def _endpoint_signal(env):
    """(label | None, reason) from the process environment; None = unreadable."""
    if env is None:
        return None, "environment unavailable"
    base = env.get("ANTHROPIC_BASE_URL", "")
    host = (urlparse(base).hostname or "").lower() if base else ""
    if host and "deepseek" in host:
        return DEEPSEEK, ""
    if host and host != "api.anthropic.com":
        return UNKNOWN, f"custom endpoint host {host} (foreign gateway)"
    if env.get("ANTHROPIC_API_KEY"):
        return UNKNOWN, "ANTHROPIC_API_KEY is set: API billing, not the subscription"
    if env.get("ANTHROPIC_AUTH_TOKEN"):
        return UNKNOWN, "ANTHROPIC_AUTH_TOKEN is set without a known endpoint: gateway token, not the subscription"
    return SUBSCRIPTION, ""


def _model_signal(model_id):
    if not model_id:
        return None
    m = str(model_id).lower()
    if m.startswith("claude"):
        return SUBSCRIPTION
    if "deepseek" in m:
        return DEEPSEEK
    return UNKNOWN


def detect_builder(env, model_id=None):
    """Return (label, reason). Endpoint signal first, model id second.

    - endpoint says UNKNOWN (foreign host, API key / gateway token) -> UNKNOWN
    - one signal unavailable -> the other decides
    - both available and equal -> that label; they disagree -> UNKNOWN
    The reason never contains a value of a secret variable.
    """
    end, end_reason = _endpoint_signal(env)
    mod = _model_signal(model_id)
    if end == UNKNOWN:
        return UNKNOWN, end_reason
    if end is None and mod is None:
        return UNKNOWN, "no signal available (environment unreadable, no model id)"
    if end is None:
        return (mod, "") if mod != UNKNOWN else (UNKNOWN, f"unrecognised model family {model_id}")
    if mod is None:
        return end, ""
    if mod == UNKNOWN:
        return UNKNOWN, f"unrecognised model family {model_id}"
    if mod != end:
        return UNKNOWN, f"signals disagree: endpoint says {end}, model id says {mod}"
    return end, ""


# --- config (FR-006) -----------------------------------------------------------

def _valid(key, value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    if key == "freshness_minutes":
        return value > 0
    return 0 < value <= 100


def load_config(path):
    """Return (config, warnings). Absent file = defaults, no warning."""
    cfg = dict(DEFAULT_CONFIG)
    path = Path(path)
    if not path.exists():
        return cfg, []
    try:
        raw = json.loads(path.read_text())
        if not isinstance(raw, dict):
            raise ValueError("not an object")
    except Exception:
        return cfg, [f"{CONFIG_RELPATH} is unreadable: using defaults"]
    warnings = []
    for key in DEFAULT_CONFIG:
        if key not in raw:
            continue
        if _valid(key, raw[key]):
            cfg[key] = raw[key]
        else:
            warnings.append(f"{CONFIG_RELPATH}: invalid value for {key}, using the default")
    return cfg, warnings


def _write_private(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".tmp{os.getpid()}")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        fh.write(text)
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def create_private_exclusive(path, text=""):
    """Create `path` (mode 0600) only if it does not exist. True if we created it.

    O_EXCL makes creation atomic across concurrent sessions: exactly one wins.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return False
    with os.fdopen(fd, "w") as fh:
        fh.write(text)
    return True


def ensure_config(base, now=None):
    """Create `.claude/budget.json` (mode 0600) with the defaults if absent.

    Logs one `config_created` line when it creates the file. Returns True if created.
    """
    path = config_path(base)
    if path.exists():
        return False
    if not create_private_exclusive(path, json.dumps(DEFAULT_CONFIG, indent=2) + "\n"):
        return False  # another session created it first: it logs, we do not
    append_log(log_path(base), "config_created", now=now, path=str(path))
    return True


# --- snapshot and log files (FR-002, FR-010) ----------------------------------

def load_snapshot(path):
    try:
        data = json.loads(Path(path).read_text())
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def write_snapshot(path, snapshot):
    _write_private(Path(path), json.dumps(snapshot))


def append_log(logfile, event, now=None, **fields):
    rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(now if now is not None else time.time())),
           "event": event}
    rec.update({k: v for k, v in fields.items() if k in _LOG_FIELDS})
    logfile = Path(logfile)
    logfile.parent.mkdir(parents=True, exist_ok=True)
    with open(logfile, "a") as fh:
        fh.write(json.dumps(rec) + "\n")


# --- hook warning marker (fail-open warnings are shown by the status line) ----

_WARNING_MAX_AGE = 6 * 3600


def warning_path(base):
    return Path(base) / ".claude" / "logs" / "guardrail_warning.json"


def write_warning(base, message, now=None):
    now = time.time() if now is None else now
    _write_private(warning_path(base), json.dumps({"recorded_at": now, "message": " ".join(str(message).split())}))


def clear_warning(base):
    try:
        warning_path(base).unlink()
    except FileNotFoundError:
        pass


def read_warning(base, now=None):
    """The current hook warning text, or None (absent, unreadable or older than 6 h)."""
    now = time.time() if now is None else now
    data = load_snapshot(warning_path(base))
    if not data or not isinstance(data.get("message"), str):
        return None
    recorded = data.get("recorded_at")
    if isinstance(recorded, (int, float)) and now - recorded > _WARNING_MAX_AGE:
        return None
    return data["message"]


# --- the decision (FR-003, FR-004; pure) ---------------------------------------

@dataclass
class Decision:
    action: str            # allow | warn | refuse
    message: str = ""
    figures: dict = field(default_factory=dict)


def format_reset(epoch):
    return time.strftime("%a %H:%M", time.localtime(epoch))


def _pct(value):
    return f"{value:g}%" if isinstance(value, (int, float)) else "?"


def _window(snapshot, key, now):
    """(used, resets_at) of a window, or None if absent, malformed or already reset."""
    w = snapshot.get(key)
    if not isinstance(w, dict):
        return None
    used, resets = w.get("used_percentage"), w.get("resets_at")
    if isinstance(used, bool) or not isinstance(used, (int, float)):
        return None
    if isinstance(resets, bool) or not isinstance(resets, (int, float)) or resets <= now:
        return None  # the limit has reset: the stored figure is old news
    return used, resets


def decide(snapshot, config, builder, now, config_warnings=()):
    """Allow, warn (allow + visible warning) or refuse a prompt. Never raises."""
    try:
        return _decide(snapshot, config, builder, now, list(config_warnings))
    except Exception as exc:  # fail open, visibly
        return Decision("warn", f"Guardrail error ({type(exc).__name__}): prompt accepted, usage not checked.")


def _decide(snapshot, config, builder, now, config_warnings):
    if builder == DEEPSEEK:
        return Decision("allow")
    if builder != SUBSCRIPTION:
        return Decision("warn", "Guardrail not applied: builder unknown. Check the status line for the reason.")
    if not isinstance(snapshot, dict):
        return Decision("warn", "usage: unknown — check /usage (no usage recorded yet; prompt accepted).")
    recorded = snapshot.get("recorded_at")
    if isinstance(recorded, bool) or not isinstance(recorded, (int, float)):
        return Decision("warn", "usage: unknown — check /usage (usage record unreadable; prompt accepted).")
    if now - recorded > config["freshness_minutes"] * 60:
        return Decision("warn", "usage: unknown — check /usage (usage record is stale; prompt accepted).")

    week = _window(snapshot, "seven_day", now)
    five = _window(snapshot, "five_hour", now)
    figures = {"seven_day": week[0] if week else None, "five_hour": five[0] if five else None}
    if week is None and five is None:
        return Decision("warn", "usage: unknown — check /usage (no live usage window; prompt accepted).", figures)

    reasons = []
    if week and week[0] >= config["weekly"]:
        reasons.append(f"weekly usage {_pct(week[0])} reached the budget of {_pct(config['weekly'])} "
                       f"(window resets {format_reset(week[1])})")
    if five and five[0] >= config["five_hour"]:
        reasons.append(f"5-hour usage {_pct(five[0])} reached the budget of {_pct(config['five_hour'])} "
                       f"(window resets {format_reset(five[1])})")
    if reasons:
        msg = (
            "Budget guardrail: " + "; ".join(reasons) + ".\n"
            "Finish or commit what you are doing, then continue in the DeepSeek terminal:\n"
            f"  ./claude-deepseek.sh   then paste:\n  {CONTINUATION_LINE}\n"
            f"To go on here anyway, raise the threshold in {CONFIG_RELPATH} (the only override).\n"
            "Note: usage refreshes after each response, so a long turn can overshoot the budget."
        )
        return Decision("refuse", msg, figures)
    if config_warnings:
        return Decision("warn", "Guardrail config: " + " ".join(config_warnings), figures)
    return Decision("allow", "", figures)
