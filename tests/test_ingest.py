from raglgpd.download import stable
from raglgpd.ingest import Document, _join_lines, parse_eurlex, parse_planalto


def new() -> Document:
    return Document("d", "Doc", "Doc", "https://example.org")


def test_planalto_drops_struck_text_and_amendment_notes():
    doc = new()
    parse_planalto(
        "<p>CAPÍTULO I<br/>DISPOSIÇÕES</p><p>Art. 1º Texto <strike>velho</strike> novo. "
        "<a>(Redação dada pela Lei nº 1, de 2020)</a></p><p>§ 1º (Revogado pela Lei nº 2)</p>"
        "<p>Art. 55-A. Outro.</p><p>Brasília, 14 de agosto</p><p>Art. 9 fora</p>",
        doc,
    )
    assert [u.label for u in doc.units] == ["art. 1º", "art. 55-A"]
    assert doc.text == "Art. 1º Texto novo.\n\nArt. 55-A. Outro."
    assert doc.units[0].title == "CAPÍTULO I DISPOSIÇÕES"


def test_eurlex_glues_markers_to_their_text():
    doc = new()
    parse_eurlex(
        '<div id="art_4a"><p class="title-article-norm">Artigo 4.</p>'
        '<div class="eli-title" id="art_4a.tit_1"><p class="stitle-article-norm">Dados</p></div>'
        '<p class="modref">▼M1</p>'
        '<div class="norm"><span class="no-parag">1. </span><div class="norm inline-element">'
        '<p class="norm">Regra do artigo 5.<span class="superscript">o</span>:</p>'
        '<div class="grid-container"><div class="list grid-list-column-1"><span>a) </span></div>'
        '<div class="grid-list-column-2"><p class="norm">primeira;</p>'
        "</div></div></div></div></div>",
        doc,
    )
    assert doc.units[0].label == "art. 4º-A"
    assert doc.text == "Artigo 4º-A Dados\n1. Regra do artigo 5.º:\na) primeira;"


def test_pdf_lines_are_rejoined():
    lines = ["O contro\u00ad", "lador decide.", "2.", "Outro parágrafo que", "continua aqui."]
    assert _join_lines(lines) == ["O controlador decide.", "2. Outro parágrafo que continua aqui."]


def test_download_ignores_the_firewall_token() -> None:
    """The hash must depend on the law, not on the script appended to each response."""
    page = b"<html>Art. 5</html>"
    assert stable(page + b"<script>token-1</script>", "planalto_html") == page
    assert stable(b"%PDF </html> x", "anpd_pdf") == b"%PDF </html> x"
