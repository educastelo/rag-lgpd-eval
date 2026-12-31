import pytest

from raglgpd.ingest import Document


@pytest.fixture
def corpus() -> dict[str, Document]:
    law = Document("law", "Lei de Teste", "Lei", "https://example.org/lei")
    law.add_unit("art. 1º", "Objeto", ["Art. 1º Esta lei trata de dados pessoais.", "I - item um;"])
    law.add_unit("art. 2º", "Multa", ["Art. 2º A multa é de até 2% do faturamento anual."])
    guide = Document("guide", "Guia de Teste", "Guia", "https://example.org/guia")
    guide.add_unit("p. 3", "", ["Cookies de terceiros são criados por outro domínio."])
    return {"law": law, "guide": guide}
