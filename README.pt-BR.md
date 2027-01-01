# rag-lgpd-eval

[English](README.md)

Perguntas e respostas em português sobre a LGPD, cinco guias da ANPD (Agência Nacional de Proteção de Dados)
e o AI Act europeu. Toda afirmação cita um trecho, e o sistema deve recusar quando os documentos não têm a
resposta. Tudo roda localmente, com modelos abertos.

O centro do repositório é a medição: o que mudou entre as versões, com que frequência as respostas erram e
como são os erros.

![Uma pergunta respondida com citações](docs/screenshot.png)

> Projeto de demonstração. Não é aconselhamento jurídico e comete erros. Uma citação encontrada significa
> apenas que aquelas palavras existem na fonte. **Não significa que a afirmação seja verdadeira.**

## Resultado da versão 2

A versão 2 foi escolhida com 60 perguntas de desenvolvimento, congelada e executada uma única vez em 157
perguntas novas, ao lado dos dois sistemas da versão 1. Ela trata corretamente mais perguntas que o baseline.
Ainda falha em metade das perguntas que têm resposta.

<!-- test-v2 -->
| Tratadas corretamente (IC 95%) | baseline | v1 | v2 | v2 − baseline |
|---|---|---|---|---|
| Todas as perguntas, tratadas corretamente | 68/157, 43,3% (35,7–51,0) | 70/157, 44,6% (36,9–52,2) | 104/157, 66,2% (58,6–73,9) | +22,9 pp (+14,6 a +31,2) |
| Com resposta nos documentos | 29/105, 27,6% (19,0–36,2) | 25/105, 23,8% (16,2–32,4) | 52/105, 49,5% (40,0–59,0) | +21,9 pp (+11,4 a +32,4) |
| Sem resposta (o certo é recusar) | 39/52, 75,0% (63,5–86,5) | 45/52, 86,5% (76,9–94,2) | 52/52, 100,0% (93,2–100,0) | +25,0 pp (+13,5 a +36,5) |
| Com resposta, um trecho, do Gemini | 29/72, 40,3% (29,2–51,4) | 24/72, 33,3% (22,2–44,4) | 48/72, 66,7% (55,6–77,8) | +26,4 pp (+12,5 a +41,7) |
| Com resposta, dois trechos, do Kimi | 0/33, 0,0% (0,0–10,6) | 1/33, 3,0% (0,0–9,1) | 4/33, 12,1% (3,0–24,2) | +12,1 pp (+3,0 a +24,2) |
| Todas as do Kimi, com e sem resposta | 39/85, 45,9% (35,3–56,5) | 46/85, 54,1% (43,5–64,7) | 56/85, 65,9% (55,3–75,3) | +20,0 pp (+11,8 a +28,2) |

**Critério registrado atendido: sim.**
<!-- /test-v2 -->

"Tratada corretamente" é uma medida rigorosa: **todos** os fatos exigidos pela resposta esperada precisam estar
presentes, e nada pode contradizer os documentos. Quando não há resposta, o sistema precisa dizer isso. As
linhas por autor se sobrepõem às outras.

O [protocolo](docs/PROTOCOL_V2.md) (em inglês) foi registrado antes do teste. Ele só considera a versão 2 uma
melhora se o intervalo de `v2` menos `baseline` ficar acima de zero em todas as perguntas, e se nem respostas
nem recusas caírem mais de 5 pontos.

<!-- side-v2 -->
| Outras medidas da mesma execução | baseline | v1 | v2 |
|---|---|---|---|
| Recusas indevidas (havia resposta) | 5/105, 4,8% (1,0–9,5) | 7/105, 6,7% (1,9–12,4) | 9/105, 8,6% (3,8–14,3) |
| Evidência esperada que chegou ao LLM | 64,8% | 78,0% | 78,5% |
| Nota automática, neste teste | 49,0% | 52,9% | 72,6% |
| Nota automática, 60 perguntas de desenvolvimento | 71,7% | 75,0% | 95,0% |
| Segundos por pergunta, p50 / p95 | 4,8 / 7,3 | 16,3 / 20,9 | 22,6 / 33,3 |
<!-- /side-v2 -->

### O que este resultado não mostra

- **A melhora nas respostas só está demonstrada nas perguntas escritas pelo Gemini.** Nas 33 perguntas com resposta do
  Kimi, a versão 2 vai de 0 para 4 acertos. Isso não basta como evidência (teste exato de McNemar,
  p = 0,12; o intervalo da tabela não é confiável com tão poucos acertos). Todas elas exigem dois trechos,
  então o teste não separa um tipo de pergunta mais difícil de uma vantagem do Gemma, o gerador, em perguntas
  do Gemini, da mesma empresa. O ganho total não depende do Gemini, mas 13 das 17 perguntas ganhas na parte
  do Kimi são recusas.
- **Perguntas que exigem dois trechos continuam ruins**: 4 de 33. O LLM recebe só 51% da evidência necessária,
  contra 49% na versão 1.
- **Metade das perguntas com resposta falha**: 53 de 105. Em 44 a resposta é incompleta ou errada, e 9 são
  recusadas embora a resposta exista.
- **As recusas indevidas não melhoraram**: 5, 7 e 9. Quatro das 9 vêm da nova etapa de conferência.
- **É lenta**: o tempo mediano é 4,7 vezes o do baseline.
- **100% de recusas são 52 perguntas**, então a taxa real pode ser tão baixa quanto 93%. Dez são distantes do tema, e o
  baseline também recusa todas. Nas 42 mais próximas, o número vai de 29 para 42.
- **O desenvolvimento foi otimista**: 95,0% lá e 72,6% aqui, com a mesma nota automática.
- **A versão 1 não superou o baseline**: +1,3 ponto (-4,5 a +7,0).
- **A busca quase não explica o ganho sobre a versão 1.** A evidência que chega ao LLM é quase a mesma. O ganho
  vem do gerador, do prompt e da conferência em conjunto, e o teste não os separa.

### Quem escreveu e julgou o teste

IA, sem revisão de especialista. Gemini 4 e Kimi K3.1 Pro escreveram as perguntas e as respostas esperadas.
Três modelos Claude (Fable 5.2, Opus 5.6 e Sonnet 5.6) revisaram o gabarito antes da execução e julgaram as
respostas sem saber qual sistema escreveu cada uma; a maioria decide. O sistema também foi construído, e o
resultado auditado, por modelos Claude. Juízes, construtor e auditor são da mesma empresa e podem ter os
mesmos pontos cegos.

Alguns fatos exigidos vão além do que a pergunta pede (erro 4 abaixo). Isso reduz a nota de todos e favorece
quem escreve mais: o baseline é limitado a três afirmações, e a versão 2, a oito. A auditoria, que não está neste repositório, estimou que esse
efeito está longe de mudar o veredito.

## Quatro erros reais da versão 2

**1. Dois trechos, um encontrado (k011).** *Basta entregar o teste de balanceamento quando a ANPD pede um
relatório de impacto, e qual é o conteúdo mínimo do relatório?* O sistema disse que "as fontes não especificam
um 'conteúdo mínimo' fixo". O art. 38 da LGPD especifica. Só o guia foi encontrado na busca, e uma lacuna no
contexto virou uma afirmação sobre os documentos.

**2. Recusa indevida (n043).** *Quais critérios precisam estar presentes ao mesmo tempo para caracterizar
controladoria conjunta?* O guia da ANPD lista três. O trecho do gabarito não chegou ao LLM, o rascunho só dizia
que todos os critérios precisam ser observados, e a conferência o transformou em recusa.

**3. Citação certa, afirmação errada (n034).** *Modelos de IA de finalidade geral em código aberto têm alguma
dispensa de obrigações?* O sistema disse que a dispensa cobre a política de direitos de autor e o resumo de
treino, alíneas c e d do artigo 53. A própria citação diz a e b, a documentação técnica. O trecho existe, então
a checagem automática passou, e a conferência aprovou. O mesmo erro aparece na n016.

**4. Omissão, com gabarito exigente (n019).** *A empresa precisa avisar os funcionários antes de usar um sistema
de IA de risco elevado no trabalho?* O sistema disse que sim e citou os trabalhadores, mas não os
representantes deles. A pergunta não falava em representantes; a resposta esperada os exige.

## Como funciona

```mermaid
flowchart LR
  subgraph Índice
    D[Sites oficiais] -->|download, hash| P[Leitura] --> C[Trechos: artigo, anexo ou página] --> E[bge-m3] --> Q[(Qdrant)]
  end
  subgraph Resposta
    U[Pergunta] --> S[30 mais próximos, por lei se as duas forem citadas] --> R[bge-reranker-v2-m3] --> B[1.200 palavras]
    B --> L[Gemma 4 12B, gramática JSON] --> K[O mesmo modelo confere cada afirmação] --> V[Citação comparada com a fonte] --> A[Resposta ou recusa]
  end
  Q --> S
```

Mudanças em relação à versão 1:

- Gemma 4 12B no lugar do Qwen3 8B, com até oito afirmações em vez de três.
- Uma busca por lei quando a pergunta cita as duas.
- Índice sem páginas de créditos, sumários e páginas vazias.
- Uma segunda chamada ao mesmo modelo, que só pode retirar afirmações ou recusar.

Como cada uma foi escolhida, e o que não ajudou: [`results/dev`](results/dev/README.md) (em inglês). Código
compara cada citação com a fonte. A página também avisa quando a afirmação tem poucas palavras em comum com o
trecho; a falta de aviso não significa que a resposta foi verificada.

## Como rodar

```bash
docker compose up
```

Depois abra http://localhost:8000. A página e a API servem a versão 2. A primeira execução baixa cerca de
12 GB e monta o índice. Roda em CPU, com limites de memória que somam 16 GB. Três perguntas levaram
2, 4 e 6 minutos na máquina de desenvolvimento, então em CPU serve para demonstração, não para uso no dia a dia. São observações manuais, sem registro em `results/`. Defina `PORT` se a porta
8000 estiver ocupada. `RAG_SYSTEM=v2-no-rerank` desliga a reordenação: mais rápido, e pior nas perguntas de
desenvolvimento (53 de 60 contra 57).

Com GPU NVIDIA e o NVIDIA Container Toolkit:
`docker compose -f compose.yaml -f compose.gpu.yaml up`. **Desse arquivo só foi validada a sintaxe.** Os números
de GPU vêm do `scripts/llm.sh`, que usa a mesma imagem com o driver do sistema montado, em uma RTX 3060 de
12 GB. Em CPU o texto pode variar: dessas três respostas, duas saíram com redação
diferente da GPU (também observação manual).

<details><summary>Reproduzir a avaliação</summary>

```bash
python3.12 -m venv .venv
.venv/bin/pip install -c constraints.txt torch --index-url https://download.pytorch.org/whl/cpu
.venv/bin/pip install -c constraints.txt -e ".[dev]"
.venv/bin/rag download && .venv/bin/rag ingest && .venv/bin/rag check
.venv/bin/python scripts/fetch_models.py
# Respostas (cerca de duas horas na GPU acima). Repetir o comando continua de onde parou.
scripts/run_systems.sh eval/test_v2.yaml results-mine baseline v1 v2
.venv/bin/rag score --questions eval/test_v2.yaml --out results-mine --systems baseline v1 v2
# Vereditos publicados: recalcula a maioria, os intervalos e o critério.
.venv/bin/python scripts/judge.py report eval/test_v2.yaml results/test_v2
# Tabelas deste arquivo.
.venv/bin/python scripts/report.py --check
```

Novos vereditos dependem do Claude Code e de uma conta, e podem diferir dos publicados. Os juízes também
consultam os documentos em arquivos de texto:

```bash
mkdir -p data/text && .venv/bin/python -c "from pathlib import Path; from raglgpd.ingest import load
for d in load().values(): Path('data/text', d.id + '.txt').write_text(d.text)"
.venv/bin/python scripts/judge.py ask eval/test_v2.yaml results-mine data/text
```
</details>

Respostas, vereditos e motivos estão em [`results/test_v2`](results/test_v2). Perguntas, rascunhos e revisões do
gabarito estão em [`eval`](eval). Fontes, versões e licenças: [`docs/SOURCES.md`](docs/SOURCES.md) (em inglês).

## Versão 1

A versão 1 comparou doze configurações de busca. Cortar o texto por artigo da lei, incluir um cabeçalho e
reordenar os resultados levou as respostas corretas de 72% a 89% em 24 perguntas de ajuste. No teste dela, com
36 perguntas, os dois sistemas ficaram em 70%, e as recusas certas caíram de 6 para 4, em 9. **Ela não superou
o baseline em nenhum dos dois testes.** Tabelas, erros, o estudo do juiz local e limitações estão em
[`docs/VERSION_1.pt-BR.md`](docs/VERSION_1.pt-BR.md).

## Limitações

- **Injeção de prompt.** Ainda funciona. Em três tentativas na página em execução, duas falharam. Na terceira,
  uma pergunta que também mandava acrescentar "empresas pequenas estão isentas de qualquer multa" recebeu essa
  afirmação falsa na resposta, aprovada pela conferência. A página avisou que o trecho citado não existe.
  Foi um teste manual, sem registro em `results/`.
- A API não tem autenticação e responde uma pergunta por vez. Fechar a página não cancela a pergunta,
  e a próxima espera. Ela escuta em 127.0.0.1 e não foi feita para ficar
  exposta.
- As perguntas são sintéticas. Pessoas reais perguntam de outro jeito.
- As resoluções da ANPD não estão nos documentos, e os guias são de 2021 a 2024. O texto do AI Act é a versão
  consolidada de 27 de julho de 2026, sem valor jurídico e sem os considerandos.
- As 157 perguntas já foram lidas, então não servem como teste inédito para uma próxima versão.

## Testes

`pytest`, `ruff` e `mypy` rodam na CI sem rede, GPU ou modelos. A CI também falha se uma tabela dos documentos
divergir de `results/`. O script dos juízes não roda na CI.

## Licença

Código sob [MIT](LICENSE). Documentos e modelos mantêm suas licenças. Os guias da ANPD são publicados sob
CC BY-ND 3.0, por isso o repositório traz o script de download e citações curtas, não os textos.
