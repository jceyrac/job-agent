"""Harness parity check (spec 054, dev tooling, run by the PO on the Mac).

Renders ONE real tailored data file twice, with the old harness (the personal
`.cv_pipeline`) and with the new generic harness (`render/`) fed the real identity
from the API, then compares the two .docx files: the SHA-256 of `word/document.xml`
and of every embedded image. Prints hashes and PASS/FAIL only, never a value.

  python -m scripts.dev.harness_parity --data <cv_data_<slug>.json> [--legacy-dir DIR]

Needs `JOB_AGENT_API_URL` and a `read:me` token (`JOB_AGENT_API_TOKEN`, or the agent
token file), the CV identity imported, `npm install` done in `render/` and in the
legacy dir. Work files live in a private temp dir that is removed at the end.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

from core.paths import CV_PIPELINE_DIR, DEFAULT_HARNESS_DIR


class ParityError(Exception):
    """A plain-words stop; never carries a personal value."""


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def fingerprint(docx_bytes: bytes) -> dict:
    """SHA-256 of word/document.xml and of every embedded image (sorted); the rest of the
    package (timestamps, properties) is ignored on purpose."""
    import io
    with zipfile.ZipFile(io.BytesIO(docx_bytes)) as z:
        doc = _sha(z.read("word/document.xml"))
        media = sorted(_sha(z.read(n)) for n in z.namelist() if n.startswith("word/media/"))
    return {"document_sha256": doc, "media_sha256": media}


def compare(old: dict, new: dict) -> list[str]:
    problems = []
    if old["document_sha256"] != new["document_sha256"]:
        problems.append("word/document.xml differs")
    if old["media_sha256"] != new["media_sha256"]:
        problems.append("embedded images differ")
    return problems


def build_new_data(old: dict, identity_row: dict, photo_path: str) -> dict:
    """The new harness's data file: the same tailored content, identity from the API."""
    ident = identity_row["content"]
    profile = {"CH": "swiss", "FR": "french"}.get(str(old.get("contact", "")).upper())
    if profile is None or profile not in (ident.get("contacts") or {}):
        raise ParityError("the data file's contact is not CH or FR, or the identity lacks that block")
    new = copy.deepcopy(old)
    new["identity"] = ident
    new["contact_block"] = ident["contacts"][profile]
    new["photo"] = photo_path
    return new


def report(old: dict, new: dict, problems: list[str]) -> None:
    print(f"old document.xml sha256={old['document_sha256']}")
    print(f"new document.xml sha256={new['document_sha256']}")
    print(f"old images sha256={','.join(old['media_sha256']) or 'none'}")
    print(f"new images sha256={','.join(new['media_sha256']) or 'none'}")
    print("PASS: the two harnesses produce the same document and the same images" if not problems
          else "FAIL: " + "; ".join(problems))


def _render(harness_dir: str, data_path: str, out_dir: str, filename: str) -> bytes:
    js = os.path.join(harness_dir, "render_cv.js")
    r = subprocess.run(["node", js, data_path, out_dir], capture_output=True)
    if r.returncode != 0:
        raise ParityError(f"a harness failed (exit {r.returncode}); run `npm install` in its directory")
    with open(os.path.join(out_dir, filename + ".docx"), "rb") as f:
        return f.read()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m scripts.dev.harness_parity", description=__doc__.split("\n")[0])
    ap.add_argument("--data", required=True, help="a real tailored cv_data_<slug>.json (the old harness's input)")
    ap.add_argument("--legacy-dir", default=CV_PIPELINE_DIR, help="the old harness directory")
    args = ap.parse_args(argv)
    work = None
    try:
        if not os.path.isfile(os.path.join(args.legacy_dir, "render_cv.js")):
            raise ParityError("the legacy harness is missing (no render_cv.js in --legacy-dir)")
        if not os.path.isfile(os.path.join(DEFAULT_HARNESS_DIR, "render_cv.js")):
            raise ParityError("the generic harness is missing (render/render_cv.js)")
        try:
            with open(args.data, encoding="utf-8") as f:
                old = json.load(f)
        except (OSError, ValueError):
            raise ParityError("the data file is missing or is not valid JSON") from None
        from core.cv_agent import api_client as api
        try:
            row = api.get_cv_identity()
            photo = api.get_cv_identity_photo()
        except api.ApiError as e:
            raise ParityError(f"could not read the CV identity from the API: {e}") from None
        work = tempfile.mkdtemp(prefix="harness-parity-")
        os.chmod(work, 0o700)
        photo_path = os.path.join(work, "photo.png")
        with open(photo_path, "wb") as f:
            f.write(photo)
        new_data = build_new_data(old, row, photo_path)
        new_path = os.path.join(work, "new.json")
        with open(new_path, "w", encoding="utf-8") as f:
            json.dump(new_data, f, ensure_ascii=False)
        filename = old.get("filename") or "cv"
        out_old, out_new = os.path.join(work, "old"), os.path.join(work, "new")
        os.makedirs(out_old)
        os.makedirs(out_new)
        fp_old = fingerprint(_render(args.legacy_dir, args.data, out_old, filename))
        fp_new = fingerprint(_render(DEFAULT_HARNESS_DIR, new_path, out_new, filename))
        problems = compare(fp_old, fp_new)
        report(fp_old, fp_new, problems)
        return 1 if problems else 0
    except ParityError as e:
        print(f"STOP: {e}", file=sys.stderr)
        return 2
    finally:
        if work:
            shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
