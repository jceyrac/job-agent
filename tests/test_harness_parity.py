"""Harness parity script (spec 054, T018): pure parts. The PO runs the real comparison on the Mac."""
import io
import json
import zipfile

import pytest

from scripts.dev import harness_parity as hp

SENTINEL = "SENTINEL-054-IDENTITY"


def make_docx(xml: bytes, media: dict[str, bytes] | None = None) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", xml)
        for name, data in (media or {}).items():
            z.writestr(f"word/media/{name}", data)
        z.writestr("docProps/core.xml", b"<ts>differs-every-time</ts>")   # must be ignored
    return buf.getvalue()


def test_fingerprint_hashes_document_and_media_and_ignores_the_rest():
    a = hp.fingerprint(make_docx(b"<d>x</d>", {"image1.png": b"IMG"}))
    b = hp.fingerprint(make_docx(b"<d>x</d>", {"image1.png": b"IMG"}))
    assert a == b and len(a["document_sha256"]) == 64 and len(a["media_sha256"]) == 1


def test_compare_pass_and_fail_reasons():
    same = hp.compare(hp.fingerprint(make_docx(b"<d>x</d>", {"i.png": b"1"})),
                      hp.fingerprint(make_docx(b"<d>x</d>", {"i.png": b"1"})))
    assert same == []
    doc = hp.compare(hp.fingerprint(make_docx(b"<d>x</d>")), hp.fingerprint(make_docx(b"<d>y</d>")))
    assert doc == ["word/document.xml differs"]
    img = hp.compare(hp.fingerprint(make_docx(b"<d>x</d>", {"i.png": b"1"})),
                     hp.fingerprint(make_docx(b"<d>x</d>", {"i.png": b"2"})))
    assert img == ["embedded images differ"]


def test_build_new_data_swaps_in_the_identity_and_keeps_the_content():
    old = {"contact": "FR", "photo": "/somewhere/else.jpg", "filename": "F", "title": "T",
           "roles": [{"title": "R"}], "interests": ["i"]}
    ident = {"content": {"full_name": SENTINEL, "email": "a@example.test",
                         "links": {"linkedin": "l", "site": "s", "github": "g"},
                         "contacts": {"swiss": {"location": "CH", "phone": "+00 0", "note": ""},
                                      "french": {"location": "FR", "phone": "+00 1", "note": ""}}}}
    new = hp.build_new_data(old, ident, "/tmp/work/photo.png")
    assert new["identity"]["full_name"] == SENTINEL
    assert new["contact_block"]["location"] == "FR"
    assert new["photo"] == "/tmp/work/photo.png"
    assert new["roles"] == old["roles"] and new["title"] == "T" and new["filename"] == "F"
    assert old["photo"] == "/somewhere/else.jpg"            # input untouched


def test_build_new_data_refuses_an_unknown_contact():
    with pytest.raises(hp.ParityError):
        hp.build_new_data({"contact": "XX"}, {"content": {"contacts": {}}}, "/p.png")


def test_report_prints_hashes_and_verdict_only(capsys):
    fp = hp.fingerprint(make_docx(b"<d>" + SENTINEL.encode() + b"</d>", {"i.png": b"1"}))
    hp.report(fp, fp, [])
    out = capsys.readouterr().out
    assert "PASS" in out and fp["document_sha256"] in out and SENTINEL not in out
    hp.report(fp, fp, ["word/document.xml differs"])
    assert "FAIL" in capsys.readouterr().out


def test_main_stops_in_plain_words_without_the_harnesses(tmp_path, capsys, monkeypatch):
    data = tmp_path / "d.json"
    data.write_text(json.dumps({"contact": "CH"}), encoding="utf-8")
    code = hp.main(["--data", str(data), "--legacy-dir", str(tmp_path / "nope")])
    out = capsys.readouterr()
    assert code == 2 and "legacy harness" in (out.out + out.err)
