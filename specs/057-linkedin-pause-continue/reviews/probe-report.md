# T022 staging probe report (spec 057), 2026-12-20, SHA 55499ec

Run: `python -m scripts.linkedin_probe --staging` in the staging worker container, on the PO's go. No DB write; staging LinkedIn switch stayed off. Counts only.

Outcome completed. Searches 3/3, listings 30, descriptions 5, known skipped 1, failed 0, requests 11, refusals 3 (all HTTP 429, all on descriptions), retries 3, pause 487.1 s, descriptions capped 24, duration 492.5 s.

Per request: kind, HTTP status, retry number, pause before (s)
1 listing 200 0 0.0
2 listing 200 0 51.6
3 listing 200 0 46.3
4 description 200 0 0.0
5 description 429 0 28.1
6 description 429 1 98.8
7 description 200 2 101.2
8 description 429 0 29.2
9 description 200 1 86.0
10 description 200 0 23.3
11 description 200 0 22.7

Read: one page per call confirmed, search pauses in 35-55 s, description pauses in 15-30 s, repeat pauses in 60-120 s, at most 2 repeats on a request, 3 of 8 allowed refusals used. Description refusals were 3 of 8 description requests (about 38 percent): too few to judge SC-002.

T025 note (PO, 2026-12-20): if descriptions are refused at 30 percent or more in the first runs, propose raising DETAIL_PAUSE to (25, 45). Do not change it without the PO's go.
