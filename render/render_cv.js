// Reusable CV render engine. Fixed layout/boilerplate: do NOT edit per application.
// Usage: node render_cv.js <data.json> <output_dir>
// GENERIC: no personal data lives here. The data file supplies the tailored content
// AND the owner's identity: `identity` {full_name, email, links{linkedin,site,github}},
// `contact_block` {location, note, phone} and `photo` (a file path). All of it comes
// from the CV identity record in the database (spec 054), written into the data file
// by core/cv_agent/renderer.py. A missing key is a plain-words error, never a blank.
const {
  Document, Packer, Paragraph, TextRun, ImageRun, AlignmentType, TabStopType, TabStopPosition,
  BorderStyle, ExternalHyperlink, convertMillimetersToTwip, Table, TableRow, TableCell, WidthType, VerticalAlign
} = require("docx");
const fs = require("fs");
const path = require("path");

const FONT = "Calibri", INK = "1A1A1A", ACCENT = "1F3A5F", MUTED = "555555";

const dataPath = process.argv[2];
const OUT = process.argv[3] || ".";
const D = JSON.parse(fs.readFileSync(dataPath, "utf8"));
function fail(msg) { console.error("render_cv: " + msg); process.exit(2); }
const ID = D.identity || fail("the data file has no 'identity' (import your CV identity)");
for (const k of ["full_name", "email"]) if (!ID[k]) fail("identity is missing '" + k + "'");
const LK = ID.links || {};
for (const k of ["linkedin", "site", "github"]) if (!LK[k]) fail("identity.links is missing '" + k + "'");
const B = D.contact_block || fail("the data file has no 'contact_block' (import your CV identity)");
for (const k of ["location", "phone"]) if (!B[k]) fail("contact_block is missing '" + k + "'");
const EMAIL = ID.email, LINKEDIN = LK.linkedin, SITE = LK.site, GITHUB = LK.github;
const C = { loc: B.location, note: B.note || "", phone: B.phone };

// Interests is NOT optional per-application: every CV must carry it. The renderer
// (core/cv_agent/renderer.py) already falls back to the master's interests; this
// harness only refuses an empty section rather than silently dropping it.
if (!D.interests || !D.interests.length) {
  fail("no 'interests' in " + path.basename(dataPath) + ": interests must never be empty");
}

const t = (text, o = {}) => new TextRun({ text, size: o.size || 18, font: FONT, color: o.color || MUTED, bold: o.bold, italics: o.italics });
const link = (url, label) => new ExternalHyperlink({ link: url, children: [ new TextRun({ text: label, size: 18, font: FONT, color: ACCENT, underline: {} }) ] });

const kids = [];

// Header identity paragraphs (left cell of table)
const identity = [];
identity.push(new Paragraph({ spacing: { after: 20 }, children: [ new TextRun({ text: ID.full_name, bold: true, size: 40, font: FONT, color: INK }) ] }));
identity.push(new Paragraph({ spacing: { after: 120 }, children: [ new TextRun({ text: D.title, size: 21, font: FONT, color: ACCENT, bold: true }) ] }));
identity.push(new Paragraph({ spacing: { after: 40 }, children: [
  t(C.loc, { color: INK, bold: true }), t(C.note), t("   |   "), t(C.phone, { color: INK }), t("   |   "), link("mailto:" + EMAIL, EMAIL),
] }));
identity.push(new Paragraph({ spacing: { after: 40 }, children: [ link("https://www." + LINKEDIN, LINKEDIN), t("   |   "), link("https://" + SITE, SITE), t("   |   "), link("https://" + GITHUB, GITHUB) ] }));
if (D.relocation) identity.push(new Paragraph({ spacing: { after: 40 }, children: [ t(D.relocation, { color: INK, italics: true }) ] }));

// Wrap header in a borderless table: text left (wide), photo right (narrow)
if (D.photo) {
  if (!fs.existsSync(D.photo)) fail("the photo file declared in the data file does not exist");
  const imgBuf = fs.readFileSync(D.photo);
  const photoRun = new ImageRun({ data: imgBuf, transformation: { width: 100, height: 100 }, type: "png" });
  const NO_BORDER = { style: BorderStyle.NONE, size: 0, color: "FFFFFF" };
  const noBorders = { top: NO_BORDER, bottom: NO_BORDER, left: NO_BORDER, right: NO_BORDER, insideHorizontal: NO_BORDER, insideVertical: NO_BORDER };
  kids.push(new Table({
    width: { size: 100, type: WidthType.PERCENTAGE },
    columnWidths: [8600, 1500],
    layout: "fixed",
    borders: noBorders,
    rows: [ new TableRow({ children: [
      new TableCell({
        width: { size: 8600, type: WidthType.DXA },
        verticalAlign: VerticalAlign.TOP,
        margins: { top: 0, bottom: 0, left: 0, right: 200 },
        borders: noBorders,
        children: identity,
      }),
      new TableCell({
        width: { size: 1500, type: WidthType.DXA },
        verticalAlign: VerticalAlign.TOP,
        margins: { top: 0, bottom: 0, left: 0, right: 0 },
        borders: noBorders,
        children: [ new Paragraph({ alignment: AlignmentType.RIGHT, children: [ photoRun ] }) ],
      }),
    ] }) ],
  }));
} else {
  kids.push(...identity);
}

const heading = (text) => new Paragraph({ spacing: { before: 320, after: 90 }, keepNext: true,
  border: { bottom: { color: ACCENT, space: 3, style: BorderStyle.SINGLE, size: 8 } },
  children: [ new TextRun({ text: text.toUpperCase(), bold: true, size: 20, font: FONT, color: ACCENT, characterSpacing: 12 }) ] });

heading && kids.push(heading("Profile"));
kids.push(new Paragraph({ spacing: { after: 60, line: 250 }, alignment: AlignmentType.JUSTIFIED,
  children: [ new TextRun({ text: D.profile, size: 19, font: FONT, color: INK }) ] }));

kids.push(heading("Core Competencies"));
for (const [label, content] of D.competencies) {
  kids.push(new Paragraph({ spacing: { after: 50, line: 240 }, children: [
    new TextRun({ text: label + "  ", bold: true, size: 18, font: FONT, color: ACCENT }),
    new TextRun({ text: content, size: 18, font: FONT, color: INK }),
  ] }));
}

kids.push(heading("Languages"));
const langRuns = [];
for (const [lang, level] of D.languages) {
  langRuns.push(new TextRun({ text: lang + " ", bold: true, size: 18, font: FONT, color: INK }));
  langRuns.push(new TextRun({ text: level + "      ", size: 18, font: FONT, color: MUTED }));
}
kids.push(new Paragraph({ spacing: { after: 40 }, children: langRuns }));

kids.push(heading("Professional Experience"));
for (const r of D.roles) {
  const bullets = r.bullets || [];
  // keepNext chains title → sub → bullets so a role block never splits across
  // pages: a role's header must stay with its bullets (cosmetic rule, enforced
  // here for every CV — not left to the LLM).
  kids.push(new Paragraph({ spacing: { before: 130, after: 6 }, keepNext: true,
    tabStops: [{ type: TabStopType.RIGHT, position: TabStopPosition.MAX }],
    children: [ new TextRun({ text: r.title, bold: true, size: 19, font: FONT, color: INK }),
      new TextRun({ text: "\t" + r.dates, size: 17, font: FONT, color: MUTED }) ] }));
  kids.push(new Paragraph({ spacing: { after: 40 }, keepNext: true,
    children: [ new TextRun({ text: r.sub, italics: true, size: 18, font: FONT, color: ACCENT }) ] }));
  bullets.forEach((b, i) => {
    kids.push(new Paragraph({ spacing: { after: 30, line: 235 }, bullet: { level: 0 },
      keepNext: i < bullets.length - 1, keepLines: true,
      children: [ new TextRun({ text: b, size: 18, font: FONT, color: INK }) ] }));
  });
}

kids.push(heading("Education & Certifications"));
for (const [lead, detail] of D.education) {
  kids.push(new Paragraph({ spacing: { after: 40, line: 235 }, children: [
    new TextRun({ text: lead + "  ", bold: true, size: 18, font: FONT, color: INK }),
    new TextRun({ text: detail, size: 18, font: FONT, color: MUTED }),
  ] }));
}

// Always rendered — see the fallback-to-master logic above. Interests is not an
// optional section that a tailored data file can silently drop.
kids.push(heading("Interests"));
for (const [lead, content] of D.interests) {
  kids.push(new Paragraph({ spacing: { after: 40, line: 235 }, children: [
    new TextRun({ text: lead + "  ", bold: true, size: 18, font: FONT, color: INK }),
    new TextRun({ text: content, size: 18, font: FONT, color: MUTED }),
  ] }));
}

const doc = new Document({
  creator: ID.full_name, title: ID.full_name + " — CV",
  styles: { default: { document: { run: { font: FONT } } } },
  sections: [{ properties: { page: { margin: {
    top: convertMillimetersToTwip(14), bottom: convertMillimetersToTwip(12),
    left: convertMillimetersToTwip(16), right: convertMillimetersToTwip(16) } } }, children: kids }],
});
Packer.toBuffer(doc).then(buf => {
  const out = OUT + "/" + D.filename + ".docx";
  fs.writeFileSync(out, buf);
  console.log("docx written:", out, buf.length, "bytes");
});
