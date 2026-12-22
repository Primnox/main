"""Pages and feeds built to be slow to read. A pattern that goes over the same text again from each of
its positions holds Python's lock while it does, so one such page froze every other request too.
Each of these took from a minute to hours at the size a fetch may bring (5 MB), or used to fail."""
from __future__ import annotations

import time
from types import SimpleNamespace

import pytest

from primnox2.integrations import reach, text, web

GAP = " " * 400_000
ITEM = "<item><title>One</title><link>https://e.org/1</link><description>&lt;p&gt;Hi &lt;b&gt;you&lt;/b&gt;&lt;/p&gt;</description></item>"


def _quick(run, limit=6.0):
    began = time.monotonic()
    out = run()
    assert time.monotonic() - began < limit
    return out


@pytest.mark.parametrize("page", [
    f"<pre>one{GAP}two</pre>",
    f"<p>one{GAP}two</p>",
    "<pre>one" + "\t \n" * 150_000 + "two</pre>",
    "<pre>one" + "&#32;" * 200_000 + "two</pre>",
])
def test_long_gaps_are_shortened_and_the_words_kept(page):
    _, out = _quick(lambda: text.html_to_text(page))
    assert "one" in out and "two" in out and len(out) < 1000
    assert "two" in _quick(lambda: text.fragment_to_markdown(page))


def test_a_gap_a_person_would_write_is_left_alone():
    code = "<pre>a" + " " * 60 + "b\n\n    indented</pre>"
    assert "a" + " " * 60 + "b\n\n    indented" in text.html_to_text(code)[1]


@pytest.mark.parametrize("tag", ["div", "b", "blockquote", "ul><li", "article", "table><tr><td"])
def test_a_page_nested_too_deeply_still_gives_its_words(tag):
    page = f"<title>Deep</title><{tag}>" * 1 + f"<{tag}>" * 3000 + "the words"
    title, out = _quick(lambda: text.html_to_text(page))
    assert title == "Deep" and "the words" in out


def test_a_page_too_long_to_format_in_time_is_given_as_plain_words(monkeypatch):
    page = "<h1>Title</h1>" + "<p>Some <b>words</b>.</p>" * 200
    assert "# Title" in text.html_to_text(page)[1]
    monkeypatch.setattr(text, "MARKDOWN_S", 0.0)
    _, out = text.html_to_text(page)
    assert "# Title" not in out and out.startswith("Title") and out.count("words") == 200


@pytest.mark.parametrize("charset, read_as", [
    ("iso-8859-1", "iso-8859-1"), ('"UTF-8"', "UTF-8"), ("punycode", "utf-8"), ("idna", "utf-8"),
    ("unicode_escape", "utf-8"), ("undefined", "utf-8"), ("zip", "utf-8"), ("no-such", "utf-8"), ("a\0b", "utf-8"),
])
def test_only_encodings_a_page_can_be_in(charset, read_as):
    assert web._charset(SimpleNamespace(headers={"content-type": f"text/html; charset={charset}"})) == read_as


# ── feeds ────────────────────────────────────────────────────────────────────
RSS = f'<rss version="2.0"><channel><title>Café news</title><link>https://e.org</link>{ITEM}</channel></rss>'
ATOM = ('<feed xmlns="http://www.w3.org/2005/Atom"><title>Café news</title>'
        '<entry><title>One</title><link href="https://e.org/1"/><summary>Hi you</summary></entry></feed>')
RDF = ('<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns="http://purl.org/rss/1.0/">'
       '<channel><title>Café news</title></channel><item><title>One</title><link>https://e.org/1</link></item></rdf:RDF>')
PREFIXED = ATOM.replace("<feed xmlns=", "<a:feed xmlns:a=").replace("</", "</a:").replace("<title", "<a:title") \
    .replace("<entry", "<a:entry").replace("<link", "<a:link").replace("<summary", "<a:summary")


@pytest.mark.parametrize("body", [
    RSS.encode(),
    b"\xef\xbb\xbf" + RSS.encode(),
    b'\n  <?xml version="1.0"?>\n<!-- made by hand -->\n' + RSS.encode(),
    b'<?xml version="1.0" encoding="ISO-8859-1"?>' + RSS.encode("latin-1"),
    b"<?xml version='1.0' encoding='windows-1252' standalone='yes'?>" + RSS.encode("cp1252"),
    b'<?xml version="1.0"?><!DOCTYPE rss [<!ENTITY nbsp "&#160;">]>' + RSS.encode(),
    ('<?xml version="1.0" encoding="utf-16"?>' + RSS).encode("utf-16"),
    ('<?xml version="1.0"?>' + RSS).encode("utf-16-le"),
    RSS.encode("utf-16-be"),
    RSS.encode("utf-32"),
    ATOM.encode(),
    b'<?xml version="1.0" encoding="utf-8"?><?xml-stylesheet href="s.xsl"?>' + ATOM.encode(),
    PREFIXED.encode(),
    RDF.encode(),
])
def test_a_feed_reads_the_same_however_it_is_written(body):
    result = reach.read_feed(body, "https://e.org/feed")
    assert result["status"] == "success" and "(1 entries)" in result["summary"]
    assert "Café news" in result["output"] and "1. One\n   https://e.org/1" in result["output"]


@pytest.mark.parametrize("before", [
    '<?xml ' + 'encoding="' * 60_000,
    '<?xml version="1.0"?>' + 'encoding="x" ' * 60_000,
    "<!DOCTYPE \n" * 80_000,
    "<!ENTITY \n" * 80_000,
])
@pytest.mark.parametrize("encoding", ["utf-8", "utf-16"])
def test_what_stands_before_a_feed_is_not_gone_over_again_and_again(before, encoding):
    result = _quick(lambda: reach.read_feed((before + RSS).encode(encoding), "https://e.org/feed"))
    assert "1. One" in result["output"]


@pytest.mark.parametrize("body", [b"", b"{}", b"<html><body>Not a feed</body></html>", b"<!ENTITY \n" * 80_000, b"\xff\xfe<"])
def test_what_is_not_a_feed_is_said_to_be(body):
    result = _quick(lambda: reach.read_feed(body, "https://e.org/feed"))
    assert result["status"] == "error" and "couldn't be parsed" in result["output"]


def test_a_feed_with_nothing_in_it_yet_is_still_a_feed():
    result = reach.read_feed(b"<rss><channel><title>Quiet</title></channel></rss>", "https://e.org/feed")
    assert result["status"] == "success" and result["summary"].startswith("Quiet (0 entries)")
