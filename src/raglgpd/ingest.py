"""Turn the raw HTML and PDF files into one plain text per document plus citable units.

Every later step refers to text by (document, start, end) character offsets in this
representation. That is what lets the evaluation compare chunking strategies fairly: gold
passages are offsets too, so they do not depend on how the text was split.
"""

from __future__ import annotations

import hashlib
import json
import re
import warnings
from collections import Counter
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

import yaml
from bs4 import BeautifulSoup, Tag, XMLParsedAsHTMLWarning

from raglgpd.config import CORPUS_FILE, CORPUS_FILES, LOCKFILE, MANIFEST, RAW_DIR

# The EUR-Lex file is XHTML; the HTML parser reads it well and keeps one code path.
warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)


@dataclass
class Unit:
    """Smallest thing a reader can look up: an article, recital, annex or PDF page."""

    label: str
    title: str
    start: int
    end: int


@dataclass
class Document:
    """Normalized text of one source."""

    id: str
    title: str
    short: str
    url: str
    text: str = ""
    units: list[Unit] = field(default_factory=list)

    def add_unit(self, label: str, title: str, paragraphs: Iterable[str]) -> None:
        """Append a unit; paragraphs are separated by a newline and units by a blank line."""
        body = "\n".join(p for p in paragraphs if p)
        if not body:
            return
        if self.text:
            self.text += "\n\n"
        start = len(self.text)
        self.text += body
        self.units.append(Unit(label, title, start, len(self.text)))

    def units_in(self, start: int, end: int) -> list[Unit]:
        """Units that overlap a character range."""
        return [u for u in self.units if u.start < end and u.end > start]


def clean(text: str) -> str:
    """Collapse whitespace, including the non-breaking spaces used by both HTML sources."""
    text = re.sub(r"[\s\u00a0\u200b]+", " ", text).strip()
    return re.sub(r"\s+([,;:.)])", r"\1", text)


# Amendment notes ("Redação dada pela Lei nº ...") are metadata about the text, not the text.
_AMENDMENT = re.compile(
    r"\((?:Reda[çc][ãa]o dada|Inclu[íi]d[oa]|Revogad[oa]|Vig[êe]ncia|Promulga[çc][ãa]o|"
    r"Vide|Regulamento|Renumerad[oa]|Convertid[oa]|Transformad[oa])[^()]*(?:\([^()]*\)[^()]*)*\)",
    re.IGNORECASE,
)
_ARTICLE = re.compile(r"^Art\. ?(\d+(?:-[A-Z]+)?)")
_HEADING = re.compile(r"^(CAP[ÍI]TULO|Se[çc][ãa]o|SE[ÇC][ÃA]O)\b", re.IGNORECASE)


def parse_planalto(html: str, doc: Document) -> None:
    """Split the compiled law into articles, keeping the chapter heading as the unit title."""
    soup = BeautifulSoup(html, "lxml")
    for struck in soup.find_all(["strike", "s", "del"]):
        struck.decompose()
    label, title, heading = "", "", ""
    paragraphs: list[str] = []
    for tag in soup.find_all("p"):
        text = clean(_AMENDMENT.sub("", clean(tag.get_text(" "))))
        text = re.sub(r"([.;:]|; (?:ou|e)) Vig[êe]ncia$", r"\1", text)
        # A provision whose whole text was an amendment note leaves only its number behind.
        if not text or re.fullmatch(r"(§ ?\d+º?|[IVXL]+ ?[-–]?|[a-z]\))\.?", text):
            continue
        article = _ARTICLE.match(text)
        if article:
            if label:
                doc.add_unit(label, title, paragraphs)
            number = article.group(1)
            ordinal = "º" if number.isdigit() and int(number) < 10 else ""
            label, title, paragraphs = f"art. {number}{ordinal}", heading, [text]
        elif _HEADING.match(text):
            if label:
                doc.add_unit(label, title, paragraphs)
                label, paragraphs = "", []
            heading = text
        elif text.startswith("Brasília,"):
            break
        elif label:
            paragraphs.append(text)
    if label:
        doc.add_unit(label, title, paragraphs)


def _eurlex_paragraphs(node: Tag) -> list[str]:
    """Return the text blocks in order, gluing markers such as "a)" to the block they number."""
    result: list[str] = []
    marker = ""
    for tag in node.find_all(["p", "div", "span", "td"]):
        classes: list[str] = list(tag.get("class") or [])
        if tag.name == "span":
            if "no-parag" in classes:
                marker = f"{marker} {clean(tag.get_text(''))}".strip()
            continue
        has_children = tag.find(["p", "div"]) or tag.find("span", class_="no-parag")
        # Containers are skipped, but some blocks hold their text directly, without a paragraph.
        if tag.name != "p" and "grid-list-column-1" not in classes and has_children:
            continue
        text = clean(tag.get_text(""))
        if "grid-list-column-1" in classes:
            marker = f"{marker} {text}".strip()
        elif text and not (tag.name == "p" and tag.find_parent(class_="grid-list-column-1")):
            result.append(f"{marker} {text}".strip())
            marker = ""
    return result


def parse_eurlex(html: str, doc: Document) -> None:
    """Split the consolidated AI Act into articles and annexes.

    Consolidated versions published by the EU leave the recitals out.
    """
    soup = BeautifulSoup(html, "lxml")
    # Arrows such as "▼M1" tell which amendment wrote a passage; they are not part of the law.
    for noise in soup.select("p.modref, p.footnote, hr"):
        noise.decompose()
    for mark in soup.select("span.superscript"):
        if mark.get_text() == "o":
            mark.string = "º"
    for node in soup.find_all("div", id=re.compile(r"^(art|anx)_[0-9]*[a-zIVXLC]*$")):
        kind, number = str(node["id"]).split("_")
        if kind == "art":
            heading = node.select_one("p.stitle-article-norm")
            title = clean(heading.get_text("")) if heading else ""
            digits, suffix = re.fullmatch(r"(\d+)([a-z]*)", number).groups()  # type: ignore[union-attr]
            name = (
                digits
                + ("º" if int(digits) < 10 else "")
                + (f"-{suffix.upper()}" if suffix else "")
            )
            for extra in node.select("p.title-article-norm, p.stitle-article-norm"):
                extra.decompose()
            doc.add_unit(
                f"art. {name}", title, [f"Artigo {name} {title}", *_eurlex_paragraphs(node)]
            )
        else:
            heading = node.select_one("p.title-annex-2")
            title = clean(heading.get_text("")) if heading else ""
            doc.add_unit(f"anexo {number}", title, _eurlex_paragraphs(node))


def _join_lines(lines: list[str]) -> list[str]:
    """Rebuild paragraphs from PDF lines.

    A PDF stores lines, not paragraphs. A new paragraph is assumed after a line that ends a
    sentence, or before a list marker. Errors here only move paragraph boundaries; no word is
    lost, which is what the literal-quote check depends on.
    """
    paragraphs: list[str] = []
    for line in lines:
        starts_item = re.match(r"^(\d{1,3}\.|[a-z][.)]|\([a-z]\)|[IVX]+ [-–]|[•⚫●])(\s|$)", line)
        if paragraphs and not starts_item and not re.search(r"[.:;?!”]$", paragraphs[-1]):
            previous = paragraphs[-1]
            # Discretionary hyphens split words across lines.
            if re.search(r"\w[-\u00ad\ufffe\u2010]$", previous) and line[:1].islower():
                paragraphs[-1] = previous[:-1] + line
            else:
                paragraphs[-1] = f"{previous} {line}"
        elif paragraphs and re.fullmatch(r"(\d{1,3}\.|[•⚫●])", paragraphs[-1]):
            paragraphs[-1] = f"{paragraphs[-1]} {line}"
        else:
            paragraphs.append(line)
    return paragraphs


def parse_pdf(path: str, doc: Document) -> None:
    """Extract one unit per PDF page, dropping running headers and footers."""
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(path)
    pages: list[list[str]] = []
    for page in pdf:
        raw = page.get_textpage().get_text_bounded()
        raw = re.sub(r"[\ufffe\u00ad\x02]\s*\n?", "\u00ad\n", raw)
        pages.append([line for line in (clean(x) for x in raw.splitlines()) if line])
    # A line repeated on over a third of the pages is a running header, not content.
    frequency = Counter(line for page in pages for line in set(page))
    running = {line for line, count in frequency.items() if count > len(pages) / 3}
    for number, lines in enumerate(pages, start=1):
        kept = [
            line
            for line in lines
            if line not in running and not re.fullmatch(r"\d{1,3}( de \d+)?", line)
        ]
        # Covers and tables of contents only add noise. The credits on page 3 are indexed too, which
        # was noticed after the first test: that corpus is frozen, and version 2 leaves them out.
        if number <= 2 or any(re.match(r"^(sum[áa]rio|índice)$", x, re.IGNORECASE) for x in lines):
            continue
        doc.add_unit(f"p. {number}", "", _join_lines(kept))


def without_pages(doc: Document, pages: Iterable[int]) -> Document:
    """Return the document without some of its page units.

    The text itself is kept. Structural chunks are made from units, so a page without a unit can
    be neither retrieved nor cited, while every offset, and with it every label, stays valid.
    """
    dropped = {f"p. {page}" for page in pages}
    unknown = dropped - {u.label for u in doc.units}
    if unknown:
        raise ValueError(f"{doc.id}: pages to skip were not indexed: {sorted(unknown)}")
    return replace(doc, units=[u for u in doc.units if u.label not in dropped])


def _write(path: Path, documents: list[Document]) -> str:
    """Write one corpus file and return its SHA-256."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps([asdict(d) for d in documents], ensure_ascii=False), encoding="utf-8"
    )
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(update_lock: bool = False) -> list[Document]:
    """Parse all raw files and write the corpus of version 1 and the one of version 2."""
    documents: list[Document] = []
    second: list[Document] = []
    for spec in yaml.safe_load(MANIFEST.read_text(encoding="utf-8"))["documents"]:
        doc = Document(spec["id"], spec["title"], spec["short"], spec["url"].split("/@@")[0])
        path = RAW_DIR / spec["file"]
        if spec["parser"] == "planalto_html":
            parse_planalto(path.read_text(encoding="cp1252"), doc)
        elif spec["parser"] == "eurlex_html":
            parse_eurlex(path.read_text(encoding="utf-8"), doc)
        else:
            parse_pdf(str(path), doc)
        documents.append(doc)
        second.append(without_pages(doc, spec.get("v2_skip_pages", [])))
        print(f"{doc.id}: {len(doc.units)} units, {len(doc.text.split())} words")
    digest = _write(CORPUS_FILE, documents)
    digest_v2 = _write(CORPUS_FILES["v2"], second)
    if update_lock:
        lock = json.loads(LOCKFILE.read_text())
        lock["corpus_json"] = {"sha256": digest}
        lock["corpus_v2_json"] = {"sha256": digest_v2}
        LOCKFILE.write_text(json.dumps(lock, indent=2, ensure_ascii=False) + "\n")
    return documents


def load(version: str = "v1") -> dict[str, Document]:
    """Read a parsed corpus."""
    result = {}
    for raw in json.loads(CORPUS_FILES[version].read_text(encoding="utf-8")):
        units = [Unit(**u) for u in raw.pop("units")]
        result[raw["id"]] = Document(**raw, units=units)
    return result
