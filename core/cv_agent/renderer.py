"""renderer.py — deterministic CV render wrapper (spec 029, FR-011).

Merges the LLM-tailored content with the master CV's fixed fields, writes the
intermediate ``cv_data_<slug>.json``, then shells out to the ``.cv_pipeline``
render harness (``node render_cv.js``) and LibreOffice. All three deliverables
(``.json``/``.docx``/``.pdf``) are written into a **neutral local working dir**
(``<data>/cv_outputs/<Company> - <Title>`` by default) — publication to Nextcloud
is a separate, host-agnostic WebDAV step (``nextcloud_publish.py``), so the agent
no longer depends on the Mac's desktop-sync client.

⚠️ FACTUAL FIREWALL (research §4, contracts node-io-contract.md): this module
imports **no** ``llm``. The fields it derives are deterministic — fixed master
fields (``photo``, ``relocation``), ``contact`` (CH/FR from ``proposed_profile``)
and ``filename`` (from ``slug``). The LLM never controls output naming, the
contact block, or the photo/relocation fields (Constitution §IV: structure is
deterministic, prose is LLM). The header *subtitle* is prose: it prefers the
human override, then the LLM-adapted title, then the master default.
"""

import copy
import hashlib
import json
import os
import re
import subprocess
import sys
import unicodedata

from core import master_cv
from core.cv_agent import api_client as api
from core.paths import DATA_DIR, CV_PIPELINE_DIR, DEFAULT_HARNESS_DIR

# The render harness lives in …/AI-Suite/.cv_pipeline — a *sibling* of this
# repo (note: the spec's "~/.cv_pipeline" was stale; the real dir is here).
# `CV_PIPELINE_DIR` comes from paths.py (env-overridable for prod where the
# harness may live elsewhere).
MASTER_CV_PATH = os.path.join(CV_PIPELINE_DIR, "cv_data_master.json")

def default_output_root() -> str:
    """Neutral local working dir for rendered output (identical on both hosts).

    Rendered files land here locally; publication to Nextcloud is a separate,
    explicit WebDAV step (``nextcloud_publish.py``) so the agent no longer depends
    on the Mac's desktop-sync client. ``CV_OUTPUT_DIR`` env / config
    ``cv.output_dir`` only override this working dir (the caller resolves those,
    since config needs a DB handle this module deliberately does not hold).
    """
    return os.path.join(DATA_DIR, "cv_outputs")

# Fixed-content fields carried from the master into every tailored data file.
_FIXED_FIELDS = ("_note", "photo", "relocation")
# Content fields the LLM may re-angle (with master fallback). "title" is
# handled separately (human override > LLM-adapted title > master default), not
# via this tuple — see render_documents().
_CONTENT_FIELDS = (
    "profile", "competencies", "roles",
    "education", "languages", "interests",
)


class MasterCVUnavailable(Exception):
    """The master CV cannot be used; the message is plain words and never carries master text."""


class IdentityUnavailable(Exception):
    """The CV identity cannot be used (spec 054); plain words, never a personal value."""


class HarnessUnavailable(Exception):
    """The render harness is missing; the message names the directory, never personal data."""


def harness_dir() -> str:
    """The render harness directory: ``HARNESS_DIR`` or the committed generic ``<repo>/render``.

    Separate from ``CV_PIPELINE_DIR`` (the master export): the harness is code, the master is data.
    """
    return os.environ.get("HARNESS_DIR") or DEFAULT_HARNESS_DIR


def legacy_harness() -> bool:
    """True only when ``HARNESS_DIR`` explicitly names another harness (the documented
    Mac rollback, e.g. the old ``.cv_pipeline``). That harness owns its contact details and
    photo, so no CV identity is needed; the default harness always needs one."""
    return os.path.realpath(harness_dir()) != os.path.realpath(DEFAULT_HARNESS_DIR)


def master_source() -> str:
    """`CV_MASTER_SOURCE`: ``file`` (default, today's behaviour) or ``api`` (spec 052)."""
    v = (os.environ.get("CV_MASTER_SOURCE") or "file").strip().lower()
    if v not in ("file", "api"):
        raise MasterCVUnavailable(f"CV_MASTER_SOURCE must be 'file' or 'api' (got {v!r})")
    return v


def master_sidecar_path() -> str:
    """Hash sidecar next to the exported file: ``{"version": n, "sha256": ...}``."""
    return MASTER_CV_PATH + ".version"


# The run's pinned snapshot (api mode): fetched once, reused by every node.
_PIN: dict = {"version": None, "legacy": None}
_WARNED: dict = {"newer": False}
# The run's pinned CV identity (spec 054): fetched once per process.
_ID_PIN: dict = {"row": None, "photo": None}


def reset_master_pin() -> None:
    """Forget the pinned snapshot (new process / tests)."""
    _PIN["version"] = None
    _PIN["legacy"] = None
    _WARNED["newer"] = False
    _ID_PIN["row"] = None
    _ID_PIN["photo"] = None


def _file_sha256() -> str | None:
    try:
        with open(MASTER_CV_PATH, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return None


def _file_canonical_sha256() -> str | None:
    """sha256 of the file's *content* in canonical form, so a pure reformat (indent,
    trailing newline) is not mistaken for an edit. ``None`` when absent; the raw-bytes
    hash when it is not valid JSON (so it can never match)."""
    try:
        with open(MASTER_CV_PATH, "rb") as f:
            raw = f.read()
    except OSError:
        return None
    try:
        return hashlib.sha256(master_cv.canonical_dumps(json.loads(raw.decode("utf-8"))).encode("utf-8")).hexdigest()
    except ValueError:
        return hashlib.sha256(raw).hexdigest()


def _read_sidecar() -> dict | None:
    try:
        with open(master_sidecar_path(), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) and "sha256" in d else None
    except (OSError, ValueError):
        return None


def _atomic_write(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)   # a fresh data volume has no pipeline dir
    tmp = f"{path}.tmp{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def _check_usable(legacy) -> dict:
    """Structural check only: an empty or malformed master stops the run (edge case)."""
    if (not isinstance(legacy, dict) or not legacy.get("roles")
            or not isinstance(legacy.get("roles"), list) or not legacy.get("profile")):
        raise MasterCVUnavailable("the master CV is empty or malformed (needs a profile and at least one role)")
    return legacy


def _read_file_master() -> dict:
    try:
        with open(MASTER_CV_PATH, encoding="utf-8") as f:
            return _check_usable(json.load(f))
    except FileNotFoundError:
        raise MasterCVUnavailable(f"the master CV file is missing ({MASTER_CV_PATH})") from None
    except ValueError:
        raise MasterCVUnavailable("the master CV file is not valid JSON") from None


def _fetch_master(version: int | None) -> tuple[int, dict, str]:
    """(version, legacy dict, export sha256) from the API."""
    try:
        row = api.get_master_cv(version)
    except api.ApiError as e:
        if e.kind == "not_found":
            raise MasterCVUnavailable(
                "No master CV on the server yet (version "
                f"{version}). Import it first." if version else "No master CV on the server yet. Import it first."
            ) from None
        raise MasterCVUnavailable(f"could not read the master CV from the API: {e}") from None
    legacy = _check_usable(master_cv.to_legacy(row["content"]))
    return int(row["version"]), legacy, row.get("export_sha256") or master_cv.export_sha256(row["content"])


def _export(version: int, legacy: dict, export_hash: str) -> None:
    """Refresh the exported file, guarding hand edits (cto S2). Writes nothing on a stop."""
    on_disk = _file_canonical_sha256()
    side = _read_sidecar()
    if on_disk is not None:
        if side is None:
            if on_disk != export_hash:
                raise MasterCVUnavailable(
                    "the file changed since the migration: the exported master CV file differs from "
                    "the app version and there is no record of it. Move it aside or re-export it, then retry.")
        elif on_disk != side["sha256"]:
            raise MasterCVUnavailable(
                "the exported master CV file was edited by hand since the last export. "
                "Edit the master in the app instead; move the file aside to let the agent refresh it.")
    text = master_cv.canonical_dumps(legacy)
    if _file_sha256() != hashlib.sha256(text.encode("utf-8")).hexdigest():
        _atomic_write(MASTER_CV_PATH, text)
    _atomic_write(master_sidecar_path(), json.dumps(
        {"version": version, "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()}))


def pin_master(version: int | None = None) -> int | None:
    """Pin the master for one run; returns the version (``None`` in file mode).

    api mode: fetch ``version`` (a resume) or the current one, once; refresh the
    exported file. file mode: nothing is pinned; if the app holds a newer version
    than the file's sidecar, print one warning and continue (the API being down is
    silent: file mode is the offline rollback).
    """
    if master_source() == "file":
        side = _read_sidecar()
        if side is not None and not _WARNED["newer"]:
            try:
                current = int(api.get_master_cv()["version"])
            except Exception:
                return None
            if current > int(side.get("version") or 0):
                _WARNED["newer"] = True
                print(f"cv_agent: warning: a newer master CV exists in the app (v{current}, this file is "
                      f"v{side.get('version')}); using the file because CV_MASTER_SOURCE=file.",
                      file=sys.stderr, flush=True)
        return None
    if version is not None and _PIN["version"] == version:
        return version
    v, legacy, export_hash = _fetch_master(version)
    _export(v, legacy, export_hash)
    _PIN["version"], _PIN["legacy"] = v, legacy
    return v


def load_master(version: int | None = None) -> dict:
    """The neutral master CV data (the factual source of truth), legacy shape.

    ``file``: read the file as before. ``api``: the run's pinned snapshot
    (``version`` pins an exact one, e.g. on ``--resume``; fetched at most once).
    """
    if master_source() == "file":
        return _read_file_master()
    if _PIN["legacy"] is None or (version is not None and _PIN["version"] != version):
        pin_master(version)
    return copy.deepcopy(_PIN["legacy"])


def pin_identity() -> tuple[dict, bytes]:
    """The owner's CV identity and photo from the API, fetched once per run (spec 054).

    Raises ``IdentityUnavailable`` in plain words (naming the missing item, never a value).
    The CV always carries the photo, so a missing photo is an error too.
    """
    if _ID_PIN["row"] is not None:
        return _ID_PIN["row"], _ID_PIN["photo"]
    try:
        row = api.get_cv_identity()
    except api.ApiError as e:
        if e.kind == "not_found":
            raise IdentityUnavailable("Import your CV identity first (no identity on the server yet; "
                                      "see docs/cv-identity.md).") from None
        raise IdentityUnavailable(f"could not read the CV identity from the API: {e}") from None
    if not row.get("photo_sha256"):
        raise IdentityUnavailable("Import your CV photo (the identity on the server has none; "
                                  "see docs/cv-identity.md).")
    try:
        photo = api.get_cv_identity_photo()
    except api.ApiError as e:
        if e.kind == "not_found":
            raise IdentityUnavailable("Import your CV photo (the server has none).") from None
        raise IdentityUnavailable(f"could not read the CV photo from the API: {e}") from None
    _ID_PIN["row"], _ID_PIN["photo"] = row, photo
    return row, photo


def require_identity():
    """Start-of-run prerequisite (CLI): raise ``IdentityUnavailable`` unless the identity can
    be used. A no-op for the legacy harness (it owns its details)."""
    if legacy_harness():
        return None
    return pin_identity()


def identity_version() -> int | None:
    """The pinned identity version (``None`` before it is fetched or with the legacy harness)."""
    return (_ID_PIN["row"] or {}).get("version")


def _filename_from_slug(slug: str, full_name: str = "") -> str:
    """Derive the deterministic .docx/.pdf basename from the ASCII slug and the identity name.

    "ceffu-senior-product-manager" + "Alex Example" → "Alex_Example_CV_Ceffu_Senior_Product_Manager".
    Without a name (legacy harness) → "CV_Ceffu_Senior_Product_Manager". Accents are folded.
    """
    name = slug.replace("-", " ").title().replace(" ", "_")
    who = unicodedata.normalize("NFKD", full_name or "").encode("ascii", "ignore").decode("ascii")
    who = re.sub(r"[^A-Za-z0-9]+", "_", who).strip("_")
    return f"{who}_CV_{name}" if who else f"CV_{name}"


def _soffice() -> str:
    """Resolve the LibreOffice binary: env override → macOS app → PATH."""
    if os.environ.get("SOFFICE"):
        return os.environ["SOFFICE"]
    mac = "/Applications/LibreOffice.app/Contents/MacOS/soffice"
    if os.path.exists(mac):
        return mac
    return "soffice"


def application_folder_name(company: str, title: str) -> str:
    """The per-application folder name: a sanitised ``<Company> - <Title>``.

    Shared with ``nextcloud_publish`` so the local working folder and the remote
    WebDAV folder always match (one sanitisation, no duplication).
    """
    company = (company or "Company").strip()
    title = (title or "Role").strip()
    return re.sub(r'[\\/:*?"<>|]', "-", f"{company} - {title}").strip()


def _application_dir(job: dict, output_root: str) -> str:
    """The per-application folder under the output root (research §9)."""
    return os.path.join(
        output_root,
        application_folder_name(job.get("company"), job.get("title")),
    )


def _refuse_clobber(outdir: str, job_id: str) -> None:
    """Refuse to overwrite an existing application folder owned by another job.

    The per-application folder is named ``<Company> - <Title>``; two distinct
    postings can resolve to the same name only if their title/company collide.
    We record the owning ``job_id`` inside the folder and refuse a render whose
    ``job_id`` differs (spec 036, US1 — closes the spec-029 ``--paste`` gap that
    let two empty-title/company pastes share one folder and one id).
    """
    if not job_id:
        return
    marker = os.path.join(outdir, "job_id")
    if os.path.isfile(marker):
        with open(marker, encoding="utf-8") as f:
            existing = f.read().strip()
        if existing and existing != job_id:
            raise FileExistsError(
                f"refusing to overwrite {outdir!r}: it belongs to job {existing}, "
                f"not {job_id} — check --title/--company (two postings resolved to "
                f"the same <Company - Title> folder)"
            )


def render_documents(cv_content: dict, proposed_profile: str, slug: str, job: dict, output_root: str,
                     title_override: str = "", master_version: int | None = None) -> dict:
    """Render the tailored CV to .json/.docx/.pdf into the job's subfolder of
    ``output_root``. Returns the output paths dict (``local_dir`` included).

    ``cv_content`` is the LLM-tailored content; this function is the only place
    that assembles the final data file, layering fixed fields + derived fields
    on top of it (never trusting the LLM to name files or set the header).

    The header ``title`` (subtitle) resolution order: the human's
    ``title_override`` when set at the analysis gate, else the LLM-adapted
    ``cv_content.title``, else the master's standard title — so the subtitle can
    be re-angled to the job's domain while a human override always wins.
    """
    if proposed_profile not in ("swiss", "french"):
        raise ValueError(
            f"contact profile must be 'swiss' or 'french', got {proposed_profile!r} "
            "(deterministic profile not computed — check resolve_reference)"
        )
    master = load_master(master_version)

    # The harness and the identity are checked BEFORE anything is written (spec 054).
    render_js = os.path.join(harness_dir(), "render_cv.js")
    if not os.path.isfile(render_js):
        raise HarnessUnavailable(f"the render harness is missing (no render_cv.js in {harness_dir()}); "
                                 "set HARNESS_DIR or restore render/")
    legacy = legacy_harness()
    id_row, id_photo = (None, None) if legacy else pin_identity()

    # Derived, deterministic fields — never LLM-controlled.
    contact = "CH" if proposed_profile == "swiss" else "FR"
    filename = _filename_from_slug(slug, "" if id_row is None else id_row["content"].get("full_name", ""))

    # With the generic harness the master's own `photo` (a Mac path) is ignored: the
    # photo is the identity's. The legacy harness keeps the old fixed fields.
    fixed = _FIXED_FIELDS if legacy else tuple(f for f in _FIXED_FIELDS if f != "photo")
    data: dict = {k: master.get(k, "") for k in fixed}
    data["contact"] = contact
    data["filename"] = filename
    for key in _CONTENT_FIELDS:
        # Fall back to the master's own content when the LLM left a field empty.
        data[key] = cv_content.get(key) if cv_content.get(key) else master.get(key)
    # Title (subtitle): human override wins, else the LLM-adapted title, else
    # the master default.
    data["title"] = ((title_override or "").strip()
                     or (cv_content.get("title") or "").strip()
                     or master.get("title", ""))

    # The working folder holds all three deliverables (.json/.docx/.pdf); the
    # publish step then pushes them to Nextcloud via WebDAV (host-agnostic).
    outdir = _application_dir(job, output_root)
    _refuse_clobber(outdir, (job.get("id") or "").strip())
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, "job_id"), "w", encoding="utf-8") as f:
        f.write((job.get("id") or "") + "\n")
    if id_row is not None:
        photo_path = os.path.join(outdir, "photo.png")
        with open(photo_path, "wb") as f:
            f.write(id_photo)
        data["identity"] = id_row["content"]
        data["contact_block"] = id_row["content"]["contacts"][proposed_profile]
        data["photo"] = photo_path
    data_path = os.path.join(outdir, f"cv_data_{slug}.json")
    with open(data_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    # 1) Deterministic .docx via the Node harness (node render_cv.js <data> <outdir>).
    print("cv_agent:   building .docx (node harness)…", file=sys.stderr, flush=True)
    subprocess.run(
        ["node", render_js, data_path, outdir],
        check=True,
        capture_output=True,
    )
    docx = os.path.join(outdir, filename + ".docx")

    # 2) PDF via LibreOffice (headless).
    print("cv_agent:   converting to .pdf (LibreOffice)…", file=sys.stderr, flush=True)
    subprocess.run(
        [_soffice(), "--headless", "--convert-to", "pdf", "--outdir", outdir, docx],
        check=True,
        capture_output=True,
    )
    pdf = os.path.join(outdir, filename + ".pdf")

    return {"json": data_path, "docx": docx, "pdf": pdf, "local_dir": outdir}
