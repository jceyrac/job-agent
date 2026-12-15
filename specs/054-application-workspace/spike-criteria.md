# Spike pass criteria (written before the run, task T002)

Committed before anything is built or rendered. Data: **synthetic** identity, photo and CV only (`tests/fixtures/cv_identity/`). Result format: numbers and PASS/FAIL, no content.

| # | Criterion | Pass when |
|---|---|---|
| 1 | Page count | The container render of the fixture has the same page count as the Mac render of the same fixture with the same generic harness |
| 2 | Fonts | Carlito (regular, bold, italic as used) is embedded in the container PDF and **no fallback font** appears in its font table |
| 3 | Photo | The photo is present in the `.docx` (a media part) and visible in page 1 of the PDF (an image on page 1) |
| 4 | Visual diff | Page 1 at 150 dpi, container vs Mac: at most **1.0 %** of pixels differ (default; the PO may change the threshold at the stop, the measured value is reported) |
| 5 | Image size and build | The `cv` target is at most about 1 GB larger than the current runtime image; build time recorded |

Platform (evals A3): the `cv` target is built and run as **`linux/amd64`** (verva's architecture), on the Mac under emulation or as a throw-away build on verva with no prod volumes. The report states the platform of both renders and of the build.

A miss on any criterion is **NO-GO**; Option B is then re-planned. The PO decides GO or NO-GO at T007.
