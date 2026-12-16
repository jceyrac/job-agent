"""Spec 054 spike (dev tooling): does a CV render in the `cv` container as it does on the Mac?

Synthetic fixture only (tests/fixtures/cv_identity). Prints numbers and PASS/FAIL, never content.
  python -m scripts.dev.cv_spike --host verva [--keep]

Mac reference: node + the generic harness + LibreOffice (macOS app). Container: the `cv`
target built as linux/amd64 on the build host (throw-away image, no prod volumes).
Both PDFs are analysed and rasterised by the container's poppler so the comparison does not
depend on two rasterisers. Criteria: specs/054-application-workspace/spike-criteria.md.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

from core.paths import PROJECT_ROOT  # noqa: E402  (locations come from core/paths.py only)

REPO = str(PROJECT_ROOT)
FIX = os.path.join(REPO, "tests", "fixtures", "cv_identity")
SOFFICE_MAC = "/Applications/LibreOffice.app/Contents/MacOS/soffice"
DIFF_DELTA = 32          # a pixel "differs" when any channel differs by more than this
MAX_DIFF_PCT = 1.0       # criterion 4
MAX_EXTRA_BYTES = 1_000_000_000   # criterion 5 (about 1 GB over the current runtime image)


def sh(cmd, **kw):
    return subprocess.run(cmd, check=True, text=True, capture_output=True, **kw)


def merged_data(photo_path):
    d = json.load(open(os.path.join(FIX, "cv_data_synthetic.json"), encoding="utf-8"))
    i = json.load(open(os.path.join(FIX, "identity.json"), encoding="utf-8"))
    d["identity"] = {k: i[k] for k in ("full_name", "email", "links")}
    d["contact_block"] = i["contacts"]["swiss"]
    d["photo"] = photo_path
    return d


def mac_render(work):
    out = os.path.join(work, "mac")
    os.makedirs(out)
    shutil.copy(os.path.join(FIX, "photo.png"), os.path.join(out, "photo.png"))
    json.dump(merged_data(os.path.join(out, "photo.png")), open(os.path.join(out, "data.json"), "w", encoding="utf-8"), ensure_ascii=False)
    env = dict(os.environ, NODE_PATH=os.environ.get("SPIKE_NODE_PATH", os.path.expanduser("~/AI-Suite/.cv_pipeline/node_modules")))
    sh(["node", os.path.join(REPO, "render", "render_cv.js"), os.path.join(out, "data.json"), out], env=env)
    sh([SOFFICE_MAC, "--headless", "--convert-to", "pdf", "--outdir", out, os.path.join(out, "Synthetic_CV.docx")])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="verva")
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--cold", action="store_true", help="build with --no-cache (cold build time)")
    ap.add_argument("--out", help="keep local artefacts (PNGs, texts, build logs) in this directory")
    a = ap.parse_args()
    work = tempfile.mkdtemp(prefix="cvspike-")
    rep = {}
    t0 = time.time()
    mac = mac_render(work)
    rep["mac_render_s"] = round(time.time() - t0, 1)

    ctr = os.path.join(work, "ctr")
    os.makedirs(ctr)
    shutil.copy(os.path.join(FIX, "photo.png"), os.path.join(ctr, "photo.png"))
    json.dump(merged_data("/work/ctr/photo.png"), open(os.path.join(ctr, "data.json"), "w", encoding="utf-8"), ensure_ascii=False)

    rdir = f"cv-spike-{int(time.time())}"
    img = "job-agent-cv-spike"
    ssh = ["ssh", a.host]
    tar = subprocess.Popen(
        ["tar", "czf", "-", "--exclude=.git", "--exclude=node_modules", "--exclude=web/node_modules",
         "--exclude=data", "--exclude=.venv", "--exclude=web/dist", "--exclude=__pycache__", "-C", REPO, "."],
        stdout=subprocess.PIPE)
    sh(ssh + [f"mkdir -p ~/{rdir} && tar xzf - -C ~/{rdir}"], stdin=tar.stdout)
    tar.wait()
    nocache = "--no-cache " if a.cold else ""
    t1 = time.time()
    sh(ssh + [f"cd ~/{rdir} && docker build {nocache}--progress=plain --platform linux/amd64 --target cv -t {img} . > build.log 2>&1 || (tail -20 build.log; exit 1)"])
    rep["cold_build_s"] = round(time.time() - t1, 1)
    # a normal commit changes the repo code: rebuild after a one-file change to see the warm cost
    t2 = time.time()
    sh(ssh + [f"cd ~/{rdir} && echo touch > spike_touch.txt && docker build --progress=plain --platform linux/amd64 --target cv -t {img} . > build2.log 2>&1 || (tail -20 build2.log; exit 1)"])
    rep["warm_rebuild_s"] = round(time.time() - t2, 1)
    info = sh(ssh + [f"docker image inspect {img} --format '{{{{.Size}}}} {{{{.Architecture}}}} {{{{.Os}}}}'; "
                     f"docker image inspect job-agent-api --format '{{{{.Size}}}}'"]).stdout.split()
    rep["cv_image_bytes"], rep["platform"], rep["runtime_image_bytes"] = int(info[0]), f"{info[2]}/{info[1]}", int(info[3])
    rep["extra_bytes"] = rep["cv_image_bytes"] - rep["runtime_image_bytes"]

    # ship the work dir (mac render + container inputs), run the container, bring results back
    sh(ssh + [f"mkdir -p ~/{rdir}/work && chmod 777 ~/{rdir}/work"])
    tar2 = subprocess.Popen(["tar", "czf", "-", "-C", work, "mac", "ctr"], stdout=subprocess.PIPE)
    sh(ssh + [f"tar xzf - -C ~/{rdir}/work && chmod -R a+rwX ~/{rdir}/work"], stdin=tar2.stdout)
    tar2.wait()
    script = r"""set -e
cd /work/ctr
node /app/render/render_cv.js /work/ctr/data.json /work/ctr >/dev/null
soffice --headless -env:UserInstallation=file:///tmp/lo --convert-to pdf --outdir /work/ctr /work/ctr/Synthetic_CV.docx >/dev/null 2>&1
for d in ctr mac; do
  pdfinfo /work/$d/Synthetic_CV.pdf | grep '^Pages:' | tr -s ' ' > /work/$d/pages.txt
  pdffonts /work/$d/Synthetic_CV.pdf > /work/$d/fonts.txt
  pdfimages -list -f 1 -l 1 /work/$d/Synthetic_CV.pdf > /work/$d/images.txt
  pdftoppm -r 150 -f 1 -l 1 -png /work/$d/Synthetic_CV.pdf /work/$d/p
  pdftotext -layout /work/$d/Synthetic_CV.pdf /work/$d/text.txt
done
python -c 'import zipfile;print(sum("word/media/" in n and not n.endswith("/") for n in zipfile.ZipFile("/work/ctr/Synthetic_CV.docx").namelist()))' > /work/ctr/media.txt
soffice --version > /work/ctr/lo_version.txt 2>&1 || true
"""
    # the script goes in on stdin: no quoting through ssh and the remote shell
    sh(ssh + [f"docker run --rm -i --platform linux/amd64 -v ~/{rdir}/work:/work {img} sh -s"], input=script)
    back = os.path.join(work, "back")
    os.makedirs(back)
    pull = subprocess.Popen(ssh + [f"tar czf - -C ~/{rdir}/work ctr mac"], stdout=subprocess.PIPE)
    sh(["tar", "xzf", "-", "-C", back], stdin=pull.stdout)
    pull.wait()
    sh(ssh + [f"cp ~/{rdir}/build.log ~/{rdir}/build2.log ~/{rdir}/work/ctr/ 2>/dev/null; true"])
    pull2 = subprocess.Popen(ssh + [f"tar czf - -C ~/{rdir}/work ctr"], stdout=subprocess.PIPE)
    sh(["tar", "xzf", "-", "-C", back], stdin=pull2.stdout)
    pull2.wait()
    if not a.keep:
        sh(ssh + [f"docker rmi {img} >/dev/null 2>&1; rm -rf ~/{rdir}"])

    def txt(p):
        return open(os.path.join(back, p), encoding="utf-8", errors="replace").read()

    pages = {d: int(txt(f"{d}/pages.txt").split()[-1]) for d in ("ctr", "mac")}
    fonts = txt("ctr/fonts.txt").splitlines()[2:]
    names = [l.split()[0] for l in fonts if l.strip()]
    rep["pages"] = pages
    rep["fonts_container"] = sorted({n.split("+")[-1] for n in names})
    rep["photo_in_docx"] = int((txt("ctr/media.txt").strip() or "0")) > 0
    rep["photo_in_pdf_page1"] = len([l for l in txt("ctr/images.txt").splitlines()[2:] if l.strip()]) >= 1

    from PIL import Image, ImageChops
    ia = Image.open(os.path.join(back, "ctr", "p-1.png")).convert("RGB")
    ib = Image.open(os.path.join(back, "mac", "p-1.png")).convert("RGB")
    rep["page1_size"] = [list(ia.size), list(ib.size)]
    if ia.size == ib.size:
        diff = ImageChops.difference(ia, ib)
        px = list(diff.getdata())
        total = ia.size[0] * ia.size[1]
        any_diff = sum(1 for p in px if max(p) > 0)
        big_diff = sum(1 for p in px if max(p) > DIFF_DELTA)
        rep["diff_pct_any"] = round(100 * any_diff / total, 3)
        rep["diff_pct_gt32"] = round(100 * big_diff / total, 3)
    else:
        rep["diff_pct_any"] = rep["diff_pct_gt32"] = None

    rep["text_identical"] = txt("ctr/text.txt") == txt("mac/text.txt")
    rep["lo_container"] = txt("ctr/lo_version.txt").strip().split("\n")[0][:60]
    try:
        rep["lo_mac"] = sh([SOFFICE_MAC, "--version"]).stdout.strip().split("\n")[0][:60]
    except Exception:  # noqa: BLE001
        rep["lo_mac"] = "unknown"
    if ia.size == ib.size:
        # diagnostics only (not a criterion): allow a 1 px shift, and see where the differences sit
        best = None
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                shifted = ImageChops.offset(ib, dx, dy)
                d = ImageChops.difference(ia, shifted)
                best = d if best is None else ImageChops.darker(best, d)
        bp = list(best.getdata())
        rep["diag_diff_pct_gt32_after_1px_shift"] = round(100 * sum(1 for p in bp if max(p) > DIFF_DELTA) / total, 3)
        w, h = ia.size
        head = [max(p) > DIFF_DELTA for p in list(diff.crop((0, 0, w, int(h * 0.15))).getdata())]
        rep["diag_diff_share_in_top15pct"] = round(100 * sum(head) / max(1, big_diff), 1)
    res = {
        "1_page_count_equal": pages["ctr"] == pages["mac"],
        "2_carlito_only": bool(names) and all("Carlito" in n for n in names),
        "3_photo_present": rep["photo_in_docx"] and rep["photo_in_pdf_page1"],
        "4_page1_diff_le_1pct": rep["diff_pct_gt32"] is not None and rep["diff_pct_gt32"] <= MAX_DIFF_PCT,
        "5_size_le_1GB_extra": rep["extra_bytes"] <= MAX_EXTRA_BYTES,
    }
    print(json.dumps(rep, indent=2))
    for k, v in res.items():
        print(("PASS " if v else "FAIL ") + k)
    print("OVERALL", "GO" if all(res.values()) else "NO-GO")
    if a.out:
        shutil.copytree(back, a.out, dirs_exist_ok=True)
    shutil.rmtree(work, ignore_errors=True)
    return 0 if all(res.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
