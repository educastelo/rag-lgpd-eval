# rag-lgpd-eval

[English](README.md)

Perguntas e respostas sobre a LGPD, cinco guias da ANPD e o AI Act europeu, em português. Toda
afirmação precisa citar um trecho, e o sistema deve recusar quando os documentos não têm a resposta.
Tudo roda localmente, com modelos abertos.

O centro do repositório é a medição: quanto valeu cada mudança na busca, com que frequência as
respostas erram e como são os erros.

![Uma pergunta respondida com citações](docs/screenshot.png)

> Projeto de demonstração. Não é aconselhamento jurídico e comete erros, alguns descritos abaixo.

## Resultado principal

As configurações foram escolhidas com 24 perguntas de ajuste e medidas uma única vez em outras 36.

- No ajuste, cortar o texto por artigo da lei, incluir um cabeçalho e reordenar os resultados levou o
  recall de 0,64 a 1,00 e as respostas corretas de 72% a 89%.
- **No teste, esse ganho não se manteve.** O recall foi de 0,85 a 0,89, e as respostas corretas ficaram
  em 70% nos dois sistemas. As recusas certas caíram de 6 para 4, em 9.
- Com 27 perguntas com resposta e 9 sem resposta no teste, os intervalos são largos. O teste não
  mostra que o sistema escolhido é melhor que o básico, nem que é pior.
- O mesmo corte *sem* a reordenação teve o melhor recall no teste (0,94). A escolha já estava feita e
  não foi trocada depois de ver o teste.

## Arquitetura

```mermaid
flowchart LR
  subgraph Índice
    D[Sites oficiais] -->|download, hash| P[Leitura] --> C[Trechos: artigo, anexo ou página] --> E[bge-m3] --> Q[(Qdrant)]
  end
  subgraph Resposta
    U[Pergunta] --> S[30 mais próximos por vetor] --> R[bge-reranker-v2-m3] --> B[Primeiras 1.200 palavras]
    B --> L[Qwen3-8B, gramática JSON] --> V[Citação conferida na fonte] --> A[Resposta ou recusa]
  end
  Q --> S
```

O LLM só consegue emitir JSON com afirmações, o número da fonte e um trecho copiado. Quem confere se o
trecho existe na passagem citada é código, não um modelo; a página sinaliza os que não existem.

O Qwen3-8B (Q4_K_M) foi escolhido por ser Apache-2.0, lidar com português e caber com folga no limite de
8 GB de VRAM. Nenhum outro gerador foi comparado.

## Como rodar

```bash
docker compose up
```

Depois abra http://localhost:8000. A primeira execução baixa cerca de 10 GB (o LLM e dois modelos de
busca) e os documentos, e monta o índice. Roda em CPU. Os limites de
memória no `compose.yaml` somam 15 GB. Defina `PORT` se a porta 8000 estiver ocupada.

Com GPU NVIDIA e o NVIDIA Container Toolkit:
`docker compose -f compose.yaml -f compose.gpu.yaml up`. **Desse arquivo só foi validada a sintaxe**: a
máquina de desenvolvimento não tem o Container Toolkit. Os números de GPU vêm do `scripts/llm.sh`, que
usa a mesma imagem com o driver do sistema montado.

Os comandos para reproduzir a avaliação estão no [README em inglês](README.md#run).

## Dados

60 perguntas: 45 com resposta (7 exigem dois trechos, em geral de dois documentos) e 15 sem resposta.
Cada resposta aponta para trechos literais, e `rag check` confere se eles existem nos documentos. Um
pedaço de texto conta como relevante quando se sobrepõe a esses trechos, então o gabarito não depende de
como o texto foi cortado.

**Perguntas, respostas esperadas e gabarito foram redigidos com IA. Os trechos foram checados por
script. A revisão humana está pendente** (a planilha para isso é [`eval/review.csv`](eval/review.csv)).

Fontes, versões e licenças: [`docs/SOURCES.md`](docs/SOURCES.md) (em inglês).

## Busca

`recall@1200w` é a parte da evidência esperada que está nas 1.200 palavras enviadas ao LLM. É a métrica
principal porque o recall@5 favorece pedaços grandes. Cada linha muda uma coisa em relação à linha
indicada em "Comparada com". Os intervalos são bootstrap pareado, 95%.

**Teste, 27 perguntas, rodado uma vez:**

<!-- retrieval-test -->
| Configuração | recall@1200w | recall@5 | MRR | nDCG@10 | Comparada com | Δ recall no contexto (IC 95%) |
|---|---|---|---|---|---|---|
| baseline | 0.85 | 0.78 | 0.58 | 0.63 | – | – |
| size-100 | 0.83 | 0.70 | 0.54 | 0.58 | baseline | -0.02 (-0.13 a +0.09) |
| size-400 | 0.59 | 0.70 | 0.55 | 0.61 | baseline | -0.26 (-0.43 a -0.11) |
| structural | 0.83 | 0.81 | 0.62 | 0.67 | baseline | -0.02 (-0.15 a +0.11) |
| structural+header | 0.94 | 0.87 | 0.72 | 0.76 | structural | +0.11 (+0.00 a +0.22) |
| bm25-only | 0.63 | 0.59 | 0.43 | 0.48 | baseline | -0.22 (-0.41 a -0.04) |
| hybrid | 0.78 | 0.76 | 0.61 | 0.64 | baseline | -0.07 (-0.19 a +0.00) |
| rerank | 0.89 | 0.85 | 0.72 | 0.76 | baseline | +0.04 (-0.04 a +0.13) |
| hybrid+rerank | 0.83 | 0.80 | 0.70 | 0.74 | hybrid | +0.06 (-0.04 a +0.19) |
| structural+header+hybrid | 0.81 | 0.78 | 0.71 | 0.74 | structural+header | -0.13 (-0.26 a -0.02) |
| structural+header+rerank | 0.89 | 0.87 | 0.81 | 0.81 | structural+header | -0.06 (-0.15 a +0.00) |
| all | 0.87 | 0.87 | 0.80 | 0.81 | structural+header+hybrid | +0.06 (-0.04 a +0.19) |
<!-- /retrieval-test -->

O que se manteve nos dois conjuntos: incluir o documento e o artigo no trecho ajudou; busca só por
palavras (BM25) foi pior; pedaços de 400 palavras foram piores dentro do mesmo limite. A busca híbrida
ajudou no ajuste e atrapalhou no teste, então esta amostra não permite confiar em nenhum dos dois sinais.

<details><summary>Ajuste, 18 perguntas (usadas para escolher)</summary>

<!-- retrieval-tune -->
| Configuração | recall@1200w | recall@5 | MRR | nDCG@10 | Comparada com | Δ recall no contexto (IC 95%) |
|---|---|---|---|---|---|---|
| baseline | 0.64 | 0.64 | 0.56 | 0.56 | – | – |
| size-100 | 0.64 | 0.53 | 0.46 | 0.49 | baseline | +0.00 (-0.22 a +0.22) |
| size-400 | 0.53 | 0.64 | 0.46 | 0.50 | baseline | -0.11 (-0.33 a +0.11) |
| structural | 0.61 | 0.61 | 0.58 | 0.56 | baseline | -0.03 (-0.25 a +0.19) |
| structural+header | 0.75 | 0.75 | 0.68 | 0.67 | structural | +0.14 (+0.00 a +0.31) |
| bm25-only | 0.58 | 0.53 | 0.50 | 0.50 | baseline | -0.06 (-0.33 a +0.22) |
| hybrid | 0.72 | 0.72 | 0.54 | 0.56 | baseline | +0.08 (+0.00 a +0.22) |
| rerank | 0.81 | 0.81 | 0.70 | 0.72 | baseline | +0.17 (+0.00 a +0.33) |
| hybrid+rerank | 0.86 | 0.83 | 0.71 | 0.73 | hybrid | +0.14 (+0.00 a +0.31) |
| structural+header+hybrid | 0.78 | 0.69 | 0.61 | 0.65 | structural+header | +0.03 (-0.14 a +0.19) |
| structural+header+rerank | 1.00 | 0.97 | 0.97 | 0.97 | structural+header | +0.25 (+0.06 a +0.44) |
| all | 0.92 | 0.92 | 0.92 | 0.91 | structural+header+hybrid | +0.14 (-0.03 a +0.33) |
<!-- /retrieval-tune -->

</details>

## Respostas

**Teste, 36 perguntas, rodado uma vez:**

<!-- answers-test -->
| Métrica | baseline | structural+header+rerank | Diferença pareada |
|---|---|---|---|
| Resposta contém todos os fatos esperados | 70% (52–85, n=27) | 70% (52–85, n=27) | +0 pp (-15, +15; n=27) |
| Recusa indevida (havia resposta) | 7% (0–19, n=27) | 7% (0–19, n=27) | +0 pp (-11, +11; n=27) |
| Recusa certa (sem resposta no corpus) | 67% (33–100, n=9) | 44% (11–78, n=9) | -22 pp (-56, +0; n=9) |
| Evidência chegou ao LLM | 85% (74–94, n=27) | 89% (78–96, n=27) | +4 pp (-7, +15; n=27) |
| Citações que apontam para o trecho esperado | 73% (59–86, n=25) | 69% (55–81, n=25) | -2 pp (-16, +13; n=24) |
| Evidências esperadas que foram citadas | 82% (68–94, n=25) | 88% (76–98, n=25) | +8 pp (+0, +21; n=24) |
| Trechos copiados que existem literalmente na fonte | 92% (85–98, n=28) | 95% (90–100, n=30) | +3 pp (-6, +11; n=27) |
| Respostas com todos os números presentes na fonte citada | 100% (100–100, n=28) | 100% (100–100, n=30) | +0 pp (+0, +0; n=27) |
| Afirmações sustentadas, segundo o LLM juiz | 79% (68–89, n=53) | 84% (73–93, n=56) | – |
| Tempo de geração p50 / p95 | 4.2 s / 5.7 s | 4.3 s / 6.3 s | – |
<!-- /answers-test -->

"Contém todos os fatos esperados" é uma comparação rígida por padrões de texto, escrita antes do teste.
Os tempos de geração são do LLM em uma RTX 3060.

Citação literal não é resposta correta. Os trechos quase sempre existiam, e mesmo assim a resposta
falhou em 30% dos casos.

### O juiz

Um segundo modelo, de outra família (Granite 3.3 8B), avalia se cada afirmação decorre do trecho. Antes,
ele foi testado em pares montados com perguntas de ajuste, cujo gabarito é conhecido:

<!-- judge -->
| Pares de teste do juiz | Juiz acertou |
|---|---|
| Afirmação verdadeira, trecho certo | 80% (60–100, n=15) |
| Um fato alterado | 54% (31–77, n=13) |
| Trecho de outra pergunta | 100% (100–100, n=15) |
<!-- /judge -->

O juiz reconhece um trecho sem relação, mas deixa passar cerca de metade das afirmações com um fato
alterado, perto de um cara ou coroa. **Portanto, a nota dele não prova que as respostas são fiéis**, e
nenhuma decisão usou essa nota. Nos erros abaixo, ele pegou o primeiro e aprovou o segundo.

## Três erros reais do teste

**1. Citação certa, lei errada (q58).** *Qual é o prazo de prescrição para pedir indenização na Justiça
por vazamento de dados?* Os documentos não dizem. O sistema respondeu "cinco anos" citando o art. 75-C do
AI Act, que limita os poderes do Serviço Europeu para a IA. A citação é literal, então a checagem
automática passou. É o tipo de erro mais perigoso aqui, porque parece verificado. O prompt manda recusar,
mas nada confere se o trecho trata do mesmo assunto.

**2. Regra invertida (q09).** *Em que situações uma empresa pode guardar dados pessoais depois que o
tratamento termina?* O sistema disse que os dados podem ser guardados quando a finalidade foi alcançada.
O art. 15 da LGPD traz isso como motivo para o tratamento *terminar*. O trecho certo, o art. 16, veio em
primeiro lugar e também foi citado; o modelo juntou os dois e omitiu três das quatro exceções da lei.

**3. Comparação com metade da evidência (q39).** *Compare a multa máxima por infração na LGPD com a multa
máxima do AI Act por práticas proibidas.* Todos os trechos no contexto eram do AI Act, porque uma única
busca ordena tudo contra uma pergunta que mistura dois assuntos. O sistema recusou, o que é melhor que
inventar, mas a resposta existe. O próximo passo óbvio é fazer uma busca por documento. Não foi testado.

### Erros da própria avaliação

Encontrados na leitura das respostas do teste. Os números acima **não** foram corrigidos por causa deles.

- q28 e q21: as respostas parecem certas (médico autônomo pode ser controlador; score de crédito é de
  risco elevado), mas falta uma palavra exigida pelo padrão.
- q47 e q53: o sistema disse que os documentos não especificam a informação, em forma de resposta com
  citação. Conta como falha de recusa.
- q55 pergunta quem dirige a ANPD *hoje*. Foi marcada como sem resposta, mas a página de créditos de um
  guia de 2022 traz um nome, e o sistema o apresentou como atual. A justificativa do gabarito está
  errada; a resposta continua insegura.

## Latência

Uma pergunta por vez, na aplicação em execução, com perguntas de ajuste.

<!-- latency -->
| Segundos, p50 / p95 | Ryzen 7 5800X, 6 threads, LLM on CPU (n=10) | Ryzen 7 5800X, 6 threads, LLM on RTX 3060 (n=18) |
|---|---|---|
| Busca e reordenação | 27.6 / 45.3 | 12.0 / 15.9 |
| Geração | 122.8 / 174.7 | 4.8 / 6.8 |
| Total | 152.1 / 203.6 | 17.0 / 20.8 |
<!-- /latency -->

A coluna de CPU é a pilha do `docker compose up`, em uma máquina compartilhada e com pouca memória livre,
então leia como faixa superior; com 10 perguntas, o p95 fica perto da mais lenta. Em CPU, serve para
demonstração, não para alguém esperando a resposta. A busca roda em CPU nas duas colunas, e a maior parte
dela é a reordenação, cujo ganho o teste não confirmou. Para desligar:
`RETRIEVAL=structural+header docker compose up`.

## Limitações

- Amostra pequena, redigida com IA e sem revisão humana. Pessoas reais perguntam de outro jeito.
- Um só gerador e uma só família de prompt. Um primeiro prompt foi substituído durante o ajuste; os
  resultados dele estão em `results/prompt1`.
- O texto do AI Act é a versão consolidada de 27 de julho de 2026, sem valor jurídico e sem os
  considerandos.
- Os guias da ANPD são de 2021 a 2024 e podem ser anteriores a regras mais novas. As resoluções da ANPD
  não estão nos documentos.
- A precisão das citações conta como errado qualquer trecho diferente do gabarito, mesmo quando ele
  também sustenta a afirmação.

## Testes

`pytest`, `ruff` e `mypy` rodam na CI sem rede, GPU ou modelos. A CI também falha se uma tabela deste
arquivo divergir de `results/`.

## Licença

Código sob [MIT](LICENSE). Documentos e modelos mantêm suas licenças. Os guias da ANPD são publicados sob
CC BY-ND 3.0, por isso o repositório traz o script de download e citações curtas, não os textos.
