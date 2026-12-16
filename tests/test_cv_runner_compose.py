"""The cv-runner service and the cv image target (spec 054, T024; cto C1 amended by the PO).

The runner parses documents from job ads and runs LibreOffice and Node, so the container is
hardened: root WITHOUT capabilities (the data volume is root-owned), a read-only root
filesystem, a tmpfs for scratch, a memory limit, no published ports, one volume.
"""
import os
import re

import yaml

from core.tasks import CV_TASK_TYPES

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMPOSE = yaml.safe_load(open(os.path.join(ROOT, "docker-compose.yml"), encoding="utf-8"))
SVC = COMPOSE["services"]["cv-runner"]
DOCKERFILE = open(os.path.join(ROOT, "Dockerfile"), encoding="utf-8").read()


def stage(name: str) -> str:
    """The text of one Dockerfile stage (from its FROM to the next FROM)."""
    parts = re.split(r"(?m)^FROM ", DOCKERFILE)
    for p in parts[1:]:
        if re.match(rf"\S+\s+AS\s+{name}\b", p):
            return p
    raise AssertionError(f"no stage {name}")


# ── compose service ─────────────────────────────────────────────────────────

def test_builds_the_cv_target():
    assert SVC["build"]["target"] == "cv"


def test_runs_as_root_without_capabilities():
    assert "user" not in SVC                                  # root, by the PO's C1 amendment
    assert SVC["cap_drop"] == ["ALL"] and "cap_add" not in SVC
    assert "no-new-privileges:true" in SVC["security_opt"]
    assert not SVC.get("privileged")


def test_read_only_root_with_a_tmpfs_and_a_memory_limit():
    assert SVC["read_only"] is True
    assert any(str(t).startswith("/tmp") for t in SVC["tmpfs"])
    assert SVC.get("mem_limit")


def test_no_ports_no_host_network_one_volume():
    assert "ports" not in SVC and "expose" not in SVC
    assert SVC.get("network_mode") != "host"
    assert SVC["volumes"] == ["job_data:/app/data"]


def test_command_is_restricted_to_the_cv_task_types():
    cmd = SVC["command"]
    cmd = " ".join(cmd) if isinstance(cmd, list) else cmd
    assert cmd.startswith("python -m core.worker --types ")
    types = cmd.split("--types ")[1].split()[0].split(",")
    assert tuple(types) == CV_TASK_TYPES


def test_environment_keeps_state_on_the_volume_and_forces_the_api_master():
    env = dict(e.split("=", 1) for e in SVC["environment"])
    assert env["CV_MASTER_SOURCE"] == "api"
    for k in ("CV_OUTPUT_DIR", "CV_PIPELINE_DIR", "CV_AGENT_CHECKPOINT_DB"):
        assert env[k].startswith("/app/data/"), k
    assert env["JOB_AGENT_API_URL"].startswith("http://host.docker.internal:")   # the internal listener
    assert "HARNESS_DIR" not in env                                               # the generic harness


def test_other_services_are_untouched():
    assert COMPOSE["services"]["worker"]["command"] == "python -m core.worker"
    for name in ("tracker", "api", "api-internal", "worker", "agent"):
        assert COMPOSE["services"][name]["build"] == "."


# ── Dockerfile cv target ────────────────────────────────────────────────────

def test_cv_target_pins_libreoffice():
    base = stage("cv-base")
    assert re.search(r"libreoffice-writer=4:\d+\.\d+\.\d+\.\d+-\S+", base), "libreoffice-writer must be pinned"
    assert "poppler-utils" in base and "fonts-crosextra-carlito" in base


def test_cv_target_has_no_user_line_and_runs_as_root():
    for name in ("cv-base", "cv"):
        assert not re.search(r"(?m)^USER\s", stage(name)), f"{name} must not switch user"
    assert "useradd" not in DOCKERFILE


def test_default_target_is_still_the_last_stage():
    last = re.split(r"(?m)^FROM ", DOCKERFILE)[-1]
    assert not re.match(r"\S+\s+AS\s+(cv|cv-base|harness)\b", last)


# ── staging (spec 054, T036) ────────────────────────────────────────────────

def _staging():
    with open(os.path.join(os.path.dirname(os.path.dirname(__file__)), "scripts", "staging.sh"), encoding="utf-8") as f:
        return f.read()


def test_staging_builds_and_runs_the_cv_runner_hardened():
    s = _staging()
    assert "--target cv" in s and 'docker run -d --name "$CV_CONTAINER"' in s
    block = s[s.index('docker run -d --name "$CV_CONTAINER"'):s.index("Staging CV runner up")]
    for flag in ("--read-only", "--cap-drop ALL", "no-new-privileges:true", "--memory 2g", "--tmpfs /tmp",
                 "CV_PUBLISH=off", "CV_MASTER_SOURCE=api", "--types cv_prepare,cv_resume", "-e JOB_AGENT_API_TOKEN="):
        assert flag in block, flag
    assert "-p " not in block and "--publish" not in block and "--user" not in block


def test_staging_switches_linkedin_off_before_anything_can_run():
    s = _staging()
    assert "scripts.dev.staging_seed" in s
    assert s.index("scripts.dev.staging_seed") < s.index('docker run -d --name "$CV_CONTAINER"')
    assert s.index("scripts.dev.staging_seed") < s.index('docker run -d --name "$WORKER_CONTAINER"')
    assert "scraper.linkedin.enabled" in open(os.path.join(os.path.dirname(os.path.dirname(__file__)),
                                              "scripts", "dev", "staging_seed.py"), encoding="utf-8").read()


def test_staging_down_removes_the_runner_container_and_image():
    s = _staging()
    assert 'docker rm -f "$CV_CONTAINER"' in s and 'docker rmi "$CV_IMAGE"' in s
    assert "leftover: container $CV_CONTAINER" in s and "leftover: image $CV_IMAGE" in s


def test_staging_waits_for_the_internal_listener_before_blaming_the_firewall():
    s = _staging()
    block = s[s.index("The listener needs a few seconds"):s.index("is not reachable from the staging network")]
    assert "seq 1 20" in block and "sleep 3" in block and 'break' in block
