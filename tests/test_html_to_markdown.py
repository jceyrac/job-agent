"""Sanitized HTML → Markdown (spec 050, T002/K5)."""
from core.html_to_markdown import html_to_markdown


def test_headings_and_lists_kept():
    md = html_to_markdown("<h3>Responsibilities</h3><ul><li>Ship the roadmap</li></ul><p>We use Rust.</p>")
    assert "### Responsibilities" in md
    assert "- Ship the roadmap" in md
    assert "We use Rust." in md


def test_script_dropped():
    md = html_to_markdown("<script>alert('xss')</script><p>Safe text</p>")
    assert "alert" not in md
    assert "Safe text" in md


def test_style_iframe_form_dropped():
    md = html_to_markdown(
        "<style>body{color:red}</style><iframe src='https://evil.example'></iframe>"
        "<form><input name='x'></form><p>Body</p>"
    )
    assert "evil.example" not in md
    assert "<form" not in md and "<input" not in md
    assert "Body" in md


def test_javascript_link_stripped_https_kept():
    md = html_to_markdown(
        "<a href='javascript:alert(1)'>bad</a> "
        "<a href='https://example.com'>good</a>"
    )
    assert "javascript:" not in md
    assert "[good](https://example.com)" in md


def test_no_raw_html_passthrough():
    md = html_to_markdown("<div onclick='x'>text</div>")
    assert "<div" not in md and "onclick" not in md
    assert "text" in md


def test_emphasis_kept():
    md = html_to_markdown("<p><strong>Bold</strong> and <em>italic</em></p>")
    assert "**Bold**" in md
    assert "*italic*" in md


def test_strong_section_title_kept_as_bold():
    # ATS descriptions mark section titles with <strong>; the converter emits
    # bold Markdown and the *splitter* (not the converter) turns it into a heading.
    md = html_to_markdown(
        "<p><strong>Why join us</strong></p><p>Brex is a platform.</p>"
        "<p><strong>Requirements</strong></p><p>5 years PM.</p>"
    )
    assert "**Why join us**" in md
    assert "**Requirements**" in md


def test_bold_inside_paragraph_not_a_heading():
    md = html_to_markdown("<p>We need <strong>5 years</strong> of PM experience.</p>")
    assert md == "We need **5 years** of PM experience."  # inline bold, not a heading


def test_container_blocks_not_glued():
    # A <div> wrapping two <p>s must not glue the <strong> title to the body —
    # the splitter needs a standalone `**Title**` line (Greenhouse API content).
    md = html_to_markdown(
        "<div><p><strong>Why join us</strong></p><p>Brex is a platform.</p></div>"
    )
    assert "**Why join us**\nBrex is a platform." in md
