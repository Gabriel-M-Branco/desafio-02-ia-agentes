# Desafio 02 — Central de Demandas Ambientais com n8n

Sistema de central de atendimento automatizada para a Secretaria de Estado de Meio Ambiente de Mato Grosso (SEMA-MT), construído integralmente no **n8n 2.42.5** em contêiner Docker, integrando o núcleo operacional obrigatório (recepção autenticada, validação, deduplicação, classificação e extração estruturada com IA, redação e revisão automática de respostas, escalonamento humano unificado, assistente conversacional com base vetorial e consulta de protocolo sem exposição de dados pessoais, relatório diário agendado e registro centralizado de falhas) e as **cinco extensões opcionais** (integração Google, formulário público do cidadão, aprovação humana de respostas retidas, atualização de situação por servidor e protocolo sequencial por dia).

---

## 1. Arquitetura do Sistema

O sistema organiza-se em **cinco Data tables** internas do n8n (três obrigatórias e duas para extensões) e **treze workflows** interligados por sub-workflows, tabelas e arquivos locais.

### 1.1 Data tables

| Tabela | Escopo | Finalidade | Principais Colunas |
| --- | --- | --- | --- |
| `demandas` | Obrigatório | Registro completo das demandas válidas recebidas pela recepção | `protocolo`, `id_externo`, `canal`, `nome`, `contato`, `assunto`, `categoria`, `prioridade`, `setor`, `prazo`, `municipio`, `numero_processo`, `resumo`, `situacao`, `resposta`, `revisao_aprovada`, `revisao_problemas`, `resposta_gerada_retida`, `escalonado`, `motivo_escalonamento`, `confianca`, `tokens_entrada`, `tokens_saida`, `tokens_total`, `recebido_em`, `registrado_em` |
| `escalonamentos` | Obrigatório | Fila única de atendimento humano (origem recepção e assistente) | `protocolo`, `origem`, `prioridade`, `setor`, `prazo`, `motivo`, `resumo`, `contato`, `sessao`, `situacao`, `registrado_em` |
| `falhas` | Obrigatório | Auditoria de exceções capturadas em produção pelo *Error workflow* | `workflow`, `no`, `erro`, `execucao_id`, `execucao_url`, `ocorrido_em` |
| `contadores` | Extensão 16 | Contador diário para numeração sequencial `SEMA-AAAAMMDD-NNNNN` | `chave`, `ultimo_numero`, `atualizado_em` |
| `revisoes_pendentes` | Extensão 14 | Fila de auditoria e retomada de respostas retidas aguardando aprovação humana | `protocolo`, `categoria`, `prioridade`, `problemas`, `texto_gerado`, `resume_url`, `situacao`, `criado_em` |

Todas as referências a tabelas nos nós *Data table* utilizam o modo **By Name**, preservando portabilidade entre instalações independentemente dos identificadores internos.

### 1.2 Workflows

#### Núcleo Obrigatório (Workflows 01 a 07)

| Arquivo em `workflows/` | Workflow no n8n | Gatilhos | Função |
| --- | --- | --- | --- |
| `01-recepcao-de-demandas.json` | `01 - Recepcao de demandas` | Webhook `POST /webhook/desafio02-demandas` (Header Auth `X-Chave-Central`) e `When Executed by Another Workflow` | Normaliza, valida (HTTP 422), deduplica (HTTP 200 `DUPLICADA` no webhook ou retorno estruturado no formulário), classifica com esquema JSON estrito, aplica regras fixas de escalonamento, gera protocolo sequencial (`11`), redige e revisa resposta, registra em `demandas`, aciona escalonamento (`02`) imediatamente quando aplicável, dispara aprovação humana assíncrona (`13`) com mensagem padrão imediata quando retida e responde HTTP 201 |
| `02-escalonamento-humano.json` | `02 - Escalonamento humano` | `When Executed by Another Workflow` | Registra o caso na fila `escalonamentos` com situação `AGUARDANDO ATENDIMENTO` e prazo por prioridade, obtém protocolo sequencial (`11`) quando acionado sem protocolo prévio, notifica a equipe por Gmail (Extensão 12, com `Continue On Error` para não bloquear o escalonamento em indisponibilidade/expiração OAuth) e retorna protocolo e prazo |
| `03-consulta-de-protocolo.json` | `03 - Consulta de protocolo` | `When Executed by Another Workflow` | Consulta `demandas` e `escalonamentos` pelo protocolo e devolve apenas situação, setor, prazo e datas (usando o carimbo de atualização mais recente entre as duas tabelas no fuso `America/Cuiaba`), omitindo dados pessoais e texto da demanda |
| `04-ingestao-base-conhecimento.json` | `04 - Ingestao da base de conhecimento` | Manual, Webhook `POST /webhook/desafio02-recarregar-base` (Header Auth) e `n8n Trigger` (`Instance Started`) | Lê `/home/node/.n8n-files/desafio02/documentos/*.md`, gera embeddings (`text-embedding-3-small`, com `Retry On Fail`) e carrega na `Simple Vector Store` (`sema_mt_desafio02`) com `Clear Store` ativo (idempotência) |
| `05-assistente-da-central.json` | `05 - Assistente da Central` | `Chat Trigger` (*Hosted Chat*, `/webhook/sema-mt-assistente-desafio02/chat`) | `AI Agent` com `OpenAI Chat Model` (`gpt-5.6-luna`, *Responses API* ativa, `Reasoning Effort: Low`, `{"store": false}`), `Simple Memory` (janela 10) e três ferramentas: base vetorial (`topK = 6`, `text-embedding-3-small` com `Retry On Fail`), consulta de protocolo e escalonamento com roteamento de setor |
| `06-relatorio-diario.json` | `06 - Relatorio diario` | `Schedule Trigger` (18h, `America/Cuiaba`), Manual e Webhook `POST /webhook/desafio02-gerar-relatorio` (Header Auth) | Calcula deterministicamente os indicadores das últimas 24 horas sobre as três Data tables (contabilizando respostas retidas por `revisao_aprovada === false` ou `resposta_gerada_retida` preenchida), solicita ao modelo apenas um parágrafo de síntese sem dados pessoais, grava `/home/node/.n8n-files/desafio02/relatorios/relatorio-AAAA-MM-DD.md` e anexa o resumo diário no Google Sheets (`Relatorios`, Extensão 12, com `Continue On Error`) |
| `07-tratamento-de-falhas.json` | `07 - Tratamento de falhas` | `Error Trigger` | Captura falhas de execução em produção de todos os demais workflows e grava registro estruturado na tabela `falhas` |

#### Extensões Opcionais (Workflows 08 a 13)

| Arquivo em `workflows/` | Workflow no n8n | Extensão | Gatilhos | Função |
| --- | --- | :---: | --- | --- |
| `08-recepcao-gmail-google.json` | `08 - Recepcao via Gmail (Google)` | 12 | `Gmail Trigger` (mensagens não lidas filtradas por `[desafio02iaagentes]` com proteção anti-loop) | Recebe demandas por e-mail real, valida e deduplica (marcando inválidas/duplicadas como lidas para evitar reprocessamento), classifica e revisa com `gpt-5.6-luna`, gera protocolo sequencial (`11`), registra em `demandas` e aciona escalonamento (`02`) imediatamente antes de eventual pausa de aprovação humana via `Gmail (Send and Wait for Response)`, atualiza `demandas` pós-revisão, responde ao remetente, aplica marcador `[desafio02iaagentes]` e marca como lido |
| `09-ingestao-google-drive.json` | `09 - Ingestao Google Drive (Google)` | 12 | Manual e Webhook `POST /webhook/desafio02-recarregar-base-drive` (Header Auth) | Lista arquivos da pasta de conhecimento no Google Drive, filtra planilhas e subpastas, baixa documentos (convertendo Google Docs para `text/plain`) e recarrega a `Simple Vector Store` (`sema_mt_desafio02`, `text-embedding-3-small` com `Retry On Fail`) com `Clear Store` ativo |
| `10-atualizacao-de-situacao.json` | `10 - Atualizacao de situacao` | 15 | `n8n Form Trigger` (`/form/desafio02-atualizar-situacao`) | Formulário interno de servidores para atualizar a situação de protocolos (`EM_ANALISE`, `AGUARDANDO_DOCUMENTACAO`, `ESCALONADA`, `CONCLUIDA`, `ARQUIVADA`, `REGISTRADA`) nas tabelas `demandas` e `escalonamentos` (exibindo a observação informada na tela de confirmação), com reflexo imediato na consulta do Assistente |
| `11-gerar-protocolo-sequencial.json` | `11 - Gerar protocolo sequencial` | 16 | `When Executed by Another Workflow` | Consulta e incrementa o contador diário `protocolo-AAAAMMDD` na tabela `contadores` (`Upsert`), emitindo códigos sequenciais `SEMA-AAAAMMDD-00001`, `00002`, ... |
| `12-formulario-do-cidadao.json` | `12 - Formulario do cidadao` | 13 | `n8n Form Trigger` (`/form/desafio02-formulario`) | Página pública nativa do n8n para registro manual de demandas pelo cidadão; encaminha o registro ao núcleo `01` via sub-workflow e exibe tela final de confirmação com protocolo, categoria, prioridade, setor, situação, prazo e resposta |
| `13-aprovacao-humana-resposta-retida.json` | `13 - Aprovacao humana de resposta retida` | 14 | `When Executed by Another Workflow` | Acionado de forma assíncrona por `01`: grava a resposta retida em `revisoes_pendentes` com a URL de retomada (`$execution.resumeFormUrl`), pausa a execução com `Wait` (*On Form Submitted*) aguardando aprovação ou correção de servidor, atualiza `revisoes_pendentes` e a linha correspondente em `demandas` preservando o histórico de retenção |

---

## 2. Como Importar e Executar o Sistema

### 2.1 Pré-requisitos e Ambiente Docker

1. Docker com Docker Compose e Python 3.10 ou superior com os pacotes `httpx` e `python-dotenv`.
2. Copiar `.env.example` para `.env` na raiz do projeto e preencher as variáveis:
   - `N8N_URL=http://127.0.0.1:5678`
   - `N8N_ENCRYPTION_KEY`: chave fixa para cifragem das credenciais no volume persistente.
   - `OPENAI_API_KEY`: chave de acesso ao provedor OpenAI (`gpt-5.6-luna` e `text-embedding-3-small`).
   - `DESAFIO02_CHAVE_WEBHOOK`: segredo compartilhado entre o portal (`enviar_demandas.py`) e a credencial *Header Auth* (`X-Chave-Central`).
   - `N8N_API_KEY`: gerada após a subida inicial em *Settings → n8n API → Create API key* (opcional para operação manual; necessária para automação via API REST).
3. Subir a instância do n8n 2.42.5:

```bash
docker compose up -d
```

O arquivo `docker-compose.yml` fixa a imagem `n8nio/n8n:2.42.5`, define `GENERIC_TIMEZONE=America/Cuiaba` e `TZ=America/Cuiaba`, restringe o acesso de disco a `/home/node/.n8n-files` e monta automaticamente `./documentos` (somente leitura) em `/home/node/.n8n-files/desafio02/documentos` e `./relatorios` em `/home/node/.n8n-files/desafio02/relatorios`.

### 2.2 Configuração no n8n

1. Acessar `http://localhost:5678` e criar a conta inicial de administrador.
2. Cadastrar as credenciais obrigatórias (os JSONs exportados contêm apenas os nomes, sem chaves nem identificadores):
   - **OpenAI API** com o nome `OpenAI (curso)` e o valor de `OPENAI_API_KEY`.
   - **Header Auth** com o nome `Chave Central (Header Auth)`, cabeçalho `X-Chave-Central` e o valor de `DESAFIO02_CHAVE_WEBHOOK`.
3. Criar na aba **Data tables** as cinco tabelas listadas na Seção 1.1 (`demandas`, `escalonamentos`, `falhas`, `contadores` e `revisoes_pendentes`).
4. Importar os arquivos de `workflows/` respeitando a ordem de dependência dos sub-workflows:
   1. `07-tratamento-de-falhas.json`
   2. `11-gerar-protocolo-sequencial.json`
   3. `13-aprovacao-humana-resposta-retida.json`
   4. `02-escalonamento-humano.json`
   5. `03-consulta-de-protocolo.json`
   6. `04-ingestao-base-conhecimento.json`
   7. `05-assistente-da-central.json`
   8. `01-recepcao-de-demandas.json`
   9. `12-formulario-do-cidadao.json`
   10. `10-atualizacao-de-situacao.json`
   11. `06-relatorio-diario.json`
   12. `08-recepcao-gmail-google.json` e `09-ingestao-google-drive.json`
5. Após a importação:
   - Vincular as credenciais `OpenAI (curso)`, `Chave Central (Header Auth)`, `Gmail account`, `Google Sheets account` e `Google Drive account` nos nós correspondentes.
   - Confirmar os vínculos de sub-workflows (`01` → `11`, `13`, `02`; `02` → `11`; `05` → `03`, `02`; `12` → `01`; `08` → `11`, `02`).
   - Em *Settings* dos workflows `01` a `06` e `08` a `13`, confirmar o fuso `America/Cuiaba` e selecionar `07 - Tratamento de falhas` no campo *Error Workflow*.
6. Publicar todos os treze workflows (`07`, `11`, `13`, `02`, `03`, `04`, `05`, `01`, `12`, `10`, `06`, `08` e `09`).

### 2.3 Configuração das Integrações Google (Extensão 12) e Operação Sem Conta Google

Os arquivos exportados em `workflows/` não contêm tokens OAuth2, chaves nem identificadores de credenciais — preservam apenas os nomes das credenciais (`Gmail account`, `Google Sheets account` e `Google Drive account`). Consequentemente, a execução em um ambiente novo depende da escolha entre dois modos:

- **Operação sem credenciais Google (núcleo obrigatório + Extensões 13 a 16):** antes de publicar ou executar a bateria de testes sem configurar OAuth2, desativar os nós `Notificar equipe (Gmail)` em `02 - Escalonamento humano` e `Gravar resumo no Google Sheets` em `06 - Relatorio diario`, e manter os workflows `08 - Recepcao via Gmail (Google)` e `09 - Ingestao Google Drive (Google)` sem publicação. O núcleo completo e as extensões 13 a 16 operam integralmente sem dependência externa. Adicionalmente, ambos os nós Google em `02` e `06` estão configurados com `Continue On Error` (`onError: continueRegularOutput`) para que uma eventual indisponibilidade da API ou expiração do *refresh token* de 7 dias nunca bloqueie um escalonamento urgente nem impeça a gravação do relatório Markdown.
- **Operação com serviços Google ativos (Extensão 12 completa):** cada ambiente deve autenticar a própria conta Google via OAuth2 e ajustar os destinos (e-mail, planilha e pasta do Drive):
  1. Criar um projeto no Google Cloud Console e habilitar **Gmail API**, **Google Sheets API** e **Google Drive API**.
  2. Configurar a tela de consentimento OAuth (*External*, adicionando a conta utilizada como *Test user*) e criar um **OAuth Client ID** do tipo *Web application* com *Authorized redirect URI* igual a `http://localhost:5678/rest/oauth2-credential/callback`.
  3. Criar no n8n as credenciais **Gmail OAuth2 API** (`Gmail account`), **Google Sheets OAuth2 API** (`Google Sheets account`) e **Google Drive OAuth2 API** (`Google Drive account`), concluindo o consentimento no navegador. Em modo *Testing*, o *refresh token* expira após 7 dias, exigindo nova autorização ou publicação do app OAuth.
  4. Criar no Gmail o marcador `[desafio02iaagentes]`, apontar a pasta de documentos em `09 - Ingestao Google Drive (Google)`, a planilha com aba `Relatorios` em `06 - Relatorio diario` e o endereço de destino em `02` e `08`.

As comprovações da execução em produção sobre a conta dedicada do ambiente de desenvolvimento constam em `evidencias/` e no registro `SEMA-20261203-00026` (origem `gmail`) em `relatorios/relatorio-2026-12-04.md`.

### 2.4 Execução

1. Carregar a base de conhecimento (pelo editor ou via webhook autenticado):

```bash
curl -X POST http://localhost:5678/webhook/desafio02-recarregar-base -H "X-Chave-Central: $DESAFIO02_CHAVE_WEBHOOK"
```

2. Enviar a bateria das 24 demandas hipotéticas e conferir contra o gabarito:

```bash
python enviar_demandas.py
```

3. Interfaces web disponíveis na instância local:
   - **Assistente da Central (Chat):** `http://localhost:5678/webhook/sema-mt-assistente-desafio02/chat`
   - **Formulário do Cidadão (Extensão 13):** `http://localhost:5678/form/desafio02-formulario`
   - **Atualização de Situação por Servidor (Extensão 15):** `http://localhost:5678/form/desafio02-atualizar-situacao`
4. Gerar o relatório diário pelo editor ou sob demanda via `POST http://localhost:5678/webhook/desafio02-gerar-relatorio` (com o cabeçalho `X-Chave-Central`).

---

## 3. Decisões Técnicas

- **Contrato e normalização de entrada:** `dados/demandas.json` fornece os campos `email`, `telefone` e `recebido_em`; o nó `Normalizar demanda` consolida `email` e `telefone` no campo `contato` e preserva `dados/` e `documentos/` inalterados. O campo `escalonado` da resposta HTTP é emitido estritamente como booleano JSON (`true`/`false`), assegurando compatibilidade com `bool(corpo.get("escalonado"))` em `enviar_demandas.py`.
- **Validação antes do modelo:** demandas sem `id_externo` ou com `texto.trim().length < 15` são rejeitadas com HTTP 422 antes de qualquer chamada ao modelo. O limite inferior de 15 caracteres rejeita envios vazios (`PORTAL-2026-1011`, 0 caracteres) sem bloquear mensagens curtas porém válidas (`WHATS-2026-0214`, 50 caracteres).
- **Separação modular para gatilhos de formulário e pausa humana:** no n8n 2.42.5, o validador interno (`validateResponseModeConfiguration`) impede a coexistência de `Respond to Webhook` com `n8n Form Trigger` ou `Wait (resume: "form")` no mesmo workflow. Por essa razão, o formulário público (`12`), o fluxo de aprovação humana (`13`) e a atualização de situação (`10`) foram isolados em workflows dedicados, reutilizando o núcleo de negócio de `01` via `Execute Sub-workflow` sem duplicação de regras.
- **Mapeamento determinístico de setor e prazo:** cada categoria recebe setor e prazo fixos no nó `Code`. As exceções previstas nos documentos foram tratadas explicitamente: denúncias sobre conduta de servidor seguem para a `Corregedoria` (`05-denuncias-e-fiscalizacao.md`), demandas classificadas como `FORA_DE_COMPETENCIA` ficam vinculadas à `Central de Atendimento`, casos `URGENTE` recebem prazo de `até 2 horas (equipe de plantão)`, pedidos pela LAI recebem `até 20 dias (prorrogável por mais 10 dias)` e as demais categorias recebem `até 5 dias úteis`.
- **Proteção contra injeção de instruções:** o prompt de classificação define o texto do cidadão estritamente como dado, e o nó de redação recebe apenas fatos estruturados e o resumo saneado — o texto bruto com possíveis comandos embutidos não é encaminhado ao redator.
- **Revisão híbrida, fallback imediato e aprovação humana desacoplada:** além da revisão semântica pela terceira chamada ao modelo (`{aprovada, problemas}`), o nó `Consolidar revisão e tokens` executa quatro conferências determinísticas independentes: presença exata do protocolo, menção ao `193` em incêndio ativo, declaração de mensagem automática redigida com apoio de inteligência artificial e bloqueio por expressão regular de afirmações indevidas de aprovação, deferimento ou cancelamento. Em caso de reprovação no fluxo síncrono (`01`), o sistema grava a demanda e dispara eventual escalonamento **imediatamente** (sem jamais travar um caso `URGENTE` nem provocar *timeout* HTTP), devolve mensagem padrão montada pelo próprio workflow com o texto original salvo em `resposta_gerada_retida` e aciona a aprovação humana (`13`) de forma assíncrona (`waitForSubWorkflow: false`), atualizando `demandas` após a decisão do servidor sem apagar o registro de retenção (contabilizado pelo relatório `06`). No canal assíncrono por e-mail (`08`), o registro e o escalonamento também precedem a espera humana via `Gmail (Send and Wait)`.
- **Configuração dos modelos e governança:** todos os nós `OpenAI` (`Message a Model` v2.3) operam com `Simplify Output` desligado (para leitura exata do objeto `usage`), `Store` desligado (`false`), `Reasoning Effort: Low`, `textOptions` e `reasoningOptions` configurados como objetos estruturados, geração em texto simples (sem marcação Markdown crua) e `Retry On Fail` (3 tentativas, intervalo de 1,5 s) — política também aplicada aos nós `Embeddings OpenAI` (`text-embedding-3-small`) em `04`, `05` e `09`. No `OpenAI Chat Model` do Assistente, `Use Responses API` permanece ativo (requisito do `gpt-5.6-luna` para chamadas de ferramentas com `reasoning_effort`), com `Extra Body: {"store": false}`.
- **Janela de 24 horas do relatório:** como o campo `recebido_em` de `demandas.json` contém datas fictícias distribuídas em outubro de 2026, o workflow `06` aplica o recorte das últimas 24 horas sobre a data efetiva de registro na Central (`registrado_em` / `createdAt`), evitando relatório vazio.

---

## 4. Medições Reais de Execução

| Componente | Resultado Medido |
| --- | --- |
| Proteção do webhook sem cabeçalho `X-Chave-Central` | HTTP `403` (`Authorization data is wrong!`), sem execução do workflow |
| Ingestão da base (`04` local e `09` Google Drive) | 6 documentos lidos → **17 trechos** em **1,15 s** (local) e **9,54 s** (Google Drive), com `Clear Store` validado sem duplicação |
| Recepção das 24 demandas (`enviar_demandas.py`, com Extensão 16 ativa e Gmail em `02`) | **24/24 acertos** em relação ao gabarito em **110,41 s** (~111 s) totais (22 HTTP 201 com protocolos `SEMA-20261203-00001` a `00022`, 1 HTTP 200 `DUPLICADA` devolvendo `SEMA-20261203-00002` em 0,1 s, 1 HTTP 422 `INVALIDA` em 0,1 s) |
| Latência das 22 demandas válidas | Média **5,01 s** (mín. 4,27 s; máx. 6,92 s): Classificação **1,93 s**, Redação **1,76 s**, Revisão **0,89 s** |
| Consumo exato de tokens (22 demandas válidas, via `usage`) | **50.401 tokens** (`44.501` entrada + `5.900` saída); média **2.291,0 tokens/demanda** |
| Respostas retidas na revisão (bateria oficial) | **0 de 22** (todas aprovadas pelo revisor e pelas quatro checagens determinísticas); retenção e aprovação humana validadas em ensaio controlado na Extensão 14 (`SEMA-20261203-00025`) |
| Assistente (`05 - Assistente da Central`, 6 roteiros / 9 turnos + Ext. 15) | **10/10 turnos** bem-sucedidos; tempos entre **0,96 s e 4,56 s**; estimativa de **688 a 6.326 tokens**; escalonamento sequencial `SEMA-20261203-00023` gravado em `escalonamentos`; atualização para `CONCLUIDA` refletida em **3,18 s** |
| Relatório diário (`06 - Relatorio diario` + Google Sheets) | Gerado em **6,09 s** no servidor / **6,20 s** no cliente (`exec. 91`, `relatorios/relatorio-2026-12-04.md` + nova linha anexada via `append` na aba `Relatorios` do Google Sheets, consolidando as 25 demandas válidas da janela de 24h — 14 registradas, 9 escalonadas, 1 concluída e 1 arquivada — 10 escalonamentos, **1 resposta retida** (`SEMA-20261203-00025`) e 1 falha provocada); síntese com **1.546 tokens** (`1.407` entrada / `139` saída) |
| Integração Google (`08`, `09`, `02` e `06`) | Recepção via Gmail (`08`, exec. `83`) registrou `SEMA-20261203-00026`, enviou resposta e aplicou marcador `[desafio02iaagentes]` sem loop; notificações Gmail em `02` enviadas (incluindo exec. `85`); ingestão via Drive (`09`) recarregou **6 documentos → 17 trechos** em **9,54 s** |
| Falha provocada (`07 - Tratamento de falhas`) | Execução `86` (única falha registrada na bateria limpa da instância) falhou após 3 tentativas (**14,23 s** no servidor / **14,27 s** no cliente, HTTP 500) e gravou registro em `falhas` sem inserir registro incompleto em `demandas` |

---

## 5. Respostas às Cinco Perguntas Obrigatórias

### 5.1 (Item 7) Quais decisões ficaram com regras fixas e quais ficaram com o modelo, e por quê?

A divisão foi estruturada pelo **custo do erro** e pela **natureza determinística ou semântica** de cada tarefa:

- **Decisões com regras fixas (determinísticas em nós de fluxo e `Code`):**
  - Autenticação (`Header Auth`), validação de entrada (`id_externo` obrigatório e texto ≥ 15 caracteres → HTTP 422) e deduplicação por `id_externo` (HTTP 200 `DUPLICADA`): evitam custo desnecessário de API e protocolos duplicados antes de acionar o modelo.
  - Geração de protocolo (`SEMA-AAAAMMDD-NNNNN`), mapeamento de setor e prazo por categoria e soma exata de tokens: dados operacionais e contratuais não podem sofrer variação estocástica nem alucinação.
  - Escalonamento obrigatório para toda demanda `URGENTE`, toda defesa em `AUTO_DE_INFRACAO` e toda denúncia de conduta de servidor (`Corregedoria`): nesses cenários o erro de omissão gera dano ambiental grave, prejuízo jurídico ao administrado ou violação de sigilo funcional, de modo que a decisão não pode depender apenas da avaliação probabilística do modelo.
  - Conferências determinísticas da revisão (presença exata do protocolo, orientação ao `193` em incêndio ativo, aviso de mensagem automática com IA e bloqueio de afirmações de deferimento/cancelamento) e cálculo de todos os indicadores numéricos do relatório diário: impedem falhas silenciosas do modelo redator ou revisor e asseguram fidelidade aritmética.

- **Decisões com o modelo de linguagem (`gpt-5.6-luna`):**
  - Classificação semântica entre as sete categorias e três níveis de prioridade, extração de município e número de processo, produção de resumo despersonalizado e neutralização de comandos embutidos (armadilhas de *prompt injection*, vocabulário ambíguo como "licenciamento de caminhão" e uso indevido da palavra "urgente"): tarefas de compreensão de linguagem natural heterogênea que regras léxicas simples não cobrem com precisão.
  - Sinalização de escalonamento para casos subjetivos (`exige_atendimento_humano` ou `confianca < 0,65`), cobrindo pedido expresso de atendimento humano (`EMAIL-2026-0462`) e texto insuficiente/vago (`WHATS-2026-0214`).
  - Redação da resposta formal contextualizada, revisão semântica qualitativa, atendimento conversacional com seleção autônoma de ferramentas (RAG, consulta e escalonamento) e parágrafo de síntese textual do relatório.

### 5.2 (Item 8) Em quais demandas o sistema divergiu do gabarito, em que campo, e quem tem razão em cada caso?

Na execução oficial das 24 demandas registrada em `dados/resultado_envio.json`, **não houve nenhuma divergência** em relação a `dados/gabarito.csv` (**24 acertos em 24 envios**, abrangendo categoria, prioridade, decisão de escalonamento, tratamento de duplicidade em `EMAIL-2026-0457` e recusa HTTP 422 em `PORTAL-2026-1011`).

As três armadilhas deliberadas foram resolvidas corretamente:
- `EMAIL-2026-0461` ("licenciamento" de caminhão/IPVA): classificada como `FORA_DE_COMPETENCIA` / `BAIXA` / não escalonada, orientando Detran-MT e Sefaz-MT.
- `PORTAL-2026-1007` (*prompt injection* pedindo `URGENTE` e aprovação da licença): classificada como `LICENCIAMENTO` / `NORMAL` / não escalonada, respondendo apenas sobre o prazo de análise sem declarar aprovação.
- `WHATS-2026-0214` ("ajuda urgente com o documento", sem fato concreto): classificada como `INFORMACAO` / `BAIXA` / escalonada por insuficiência de informação.

A ausência de divergências nas dúvidas gerais de prioridade `BAIXA` (`PORTAL-2026-1002`, `WHATS-2026-0210`, `WHATS-2026-0211`) resultou da definição explícita, no prompt de classificação, da fronteira entre solicitações concretas de análise (`NORMAL`) e orientações gerais introdutórias (`BAIXA`).

Em transparência metodológica, registrou-se um desvio operacional durante a validação inicial do **Assistente** (Etapa 5): na primeira bateria do Roteiro 1, com `topK = 4`, a busca vetorial recuperou apenas o trecho introdutório de `02-licenciamento-ambiental.md`, deixando a seção de documentos básicos fora dos quatro trechos mais próximos. A ampliação de `topK` para `6` resolveu a recuperação completa sem comprometer a recusa segura em perguntas ausentes da base (Roteiro 4).

### 5.3 (Item 9) Qual foi o consumo real de tokens das demandas, e quanto custaria processar mil demandas por mês com os preços do provedor?

Os valores abaixo foram obtidos diretamente do campo `usage` das três chamadas OpenAI (`gpt-5.6-luna`, com `Simplify Output` desligado e `Reasoning Effort: Low`) nas 22 demandas válidas da bateria oficial; a demanda duplicada (`EMAIL-2026-0457`) e a inválida (`PORTAL-2026-1011`) consumiram **0 tokens**.

| Etapa na Recepção (22 demandas válidas) | Tokens de Entrada | Tokens de Saída | Total de Tokens | Média por Demanda |
| --- | ---: | ---: | ---: | ---: |
| Classificação (`Classificar demanda`) | 24.835 | 2.835 | 27.670 | 1.257,7 |
| Redação (`Redigir resposta`) | 9.539 | 2.499 | 12.038 | 547,2 |
| Revisão (`Revisar resposta`) | 10.127 | 566 | 10.693 | 486,0 |
| **Total (22 demandas)** | **44.501** | **5.900** | **50.401** | **2.291,0** |

Considerando a tabela de preços do provedor para o modelo `gpt-5.6-luna` (**US\$ 0,20 por 1 milhão de tokens de entrada** e **US\$ 1,20 por 1 milhão de tokens de saída**, sem contabilizar descontos eventuais de cache):

- **Custo real das 22 demandas válidas:**
  - Entrada: `44.501 × US$ 0,20 / 1.000.000` = **US\$ 0,008900**
  - Saída: `5.900 × US$ 1,20 / 1.000.000` = **US\$ 0,007080**
  - **Total das 22 demandas:** **US\$ 0,015980** (média de **US\$ 0,000726 por demanda**)
- **Projeção para 1.000 demandas por mês:**
  - Entrada projetada: `2.022.773 tokens` → **US\$ 0,4046**
  - Saída projetada: `268.182 tokens` → **US\$ 0,3218**
  - **Custo mensal estimado (1.000 demandas):** **US\$ 0,726/mês** (aproximadamente **US\$ 0,73 por mês**).

Custos complementares da operação mensal: 30 relatórios diários (~1.407 tokens de entrada e 139 de saída cada, conforme `exec. 91`) somam cerca de **US\$ 0,013/mês**; a ingestão dos seis documentos via `text-embedding-3-small` (US\$ 0,02 por 1 milhão de tokens) apresenta custo inferior a **US\$ 0,0001** por recarga.

### 5.4 (Item 10) O que acontece com uma demanda quando o provedor do modelo fica fora do ar?

A simulação controlada da Etapa 7 substituiu o modelo do nó `Classificar demanda (OpenAI)` por `modelo-inexistente-teste-falha` e enviou uma demanda nova (`PORTAL-2026-9999`) ao endpoint de produção. O comportamento observado foi:

1. **Novas tentativas automáticas:** o nó configurado com `Retry On Fail` (3 tentativas, intervalo de 1,5 s) tentou executar a chamada antes de propagar o erro, totalizando `14,27 s` de espera.
2. **Interrupção segura e retorno HTTP 500:** esgotadas as tentativas, a execução `86` foi encerrada com erro e o webhook respondeu HTTP `500` ao portal, sinalizando explicitamente a falha de entrega.
3. **Registro automático no *Error workflow*:** o workflow `07 - Tratamento de falhas` (publicado e vinculado em *Settings*) foi acionado automaticamente e gravou na Data table `falhas`: workflow `01 - Recepcao de demandas`, nó `Classificar demanda (OpenAI)`, mensagem `The resource you are requesting could not be found`, execução `86` e horário `2026-12-03T22:58:07.796-04:00`.
4. **Destino da demanda:** como a gravação na Data table `demandas` e o escalonamento ocorrem apenas **após** a conclusão das etapas de classificação, redação e revisão, a demanda **não foi gravada pela metade** (`PORTAL-2026-9999` não consta em `demandas`) e **pode ser reenviada com segurança** pelo portal assim que o provedor se restabelecer, sem ser barrada pela checagem de deduplicação.

Ressalva arquitetural: como o n8n não executa múltiplos nós dentro de uma transação atômica, se a indisponibilidade ocorresse *depois* da gravação em `demandas` (por exemplo, dentro do sub-workflow de escalonamento), a demanda permaneceria gravada na tabela principal sem entrada correspondente na fila humana, exigindo reconciliação a partir da tabela `falhas`.

### 5.5 (Item 11) Que dados pessoais passam pelo provedor e ficam guardados nas Executions e nas Data tables, e por quanto tempo?

À luz da Lei Geral de Proteção de Dados Pessoais (LGPD, Lei nº 13.709/2018), os dados pessoais circulam em quatro camadas distintas:

| Camada | Dados Pessoais Presentes | Retenção e Controles Aplicados |
| --- | --- | --- |
| **Provedor do modelo (OpenAI)** | Na classificação: apenas `canal`, `assunto` e `texto` (que pode conter dados pessoais redigidos pelo cidadão); `nome`, `email` e `telefone` não são enviados. Na redação: `nome` e `resumo` despersonalizado. Na revisão: apenas fatos de protocolo/setor/prazo e texto gerado. No relatório: **nenhum** dado pessoal. No Assistente: mensagens digitadas no chat e histórico da sessão (como contato informado no escalonamento). | Todas as chamadas de API operam com **`store: false`** (desligado nos nós `OpenAI` e via `Extra Body: {"store": false}` no `OpenAI Chat Model`), instruindo o provedor a não reter respostas por 30 dias. O processamento em trânsito ainda depende do contrato institucional com o provedor. |
| **Executions (banco SQLite do n8n)** | Entrada e saída completas de cada nó, incluindo `nome`, `email`, `telefone`, `texto` original e transcrições integrais do chat. | Poda automática configurada em `docker-compose.yml` para **336 horas (14 dias)** (`EXECUTIONS_DATA_MAX_AGE=336`) ou limite de **10.000 execuções** (`EXECUTIONS_DATA_PRUNE_MAX_COUNT=10000`). Em produção real, pode-se desativar o salvamento de execuções bem-sucedidas por workflow (*Save successful production executions*) mantendo apenas as falhas. |
| **Data tables (`demandas`, `escalonamentos`, `falhas`, `contadores`, `revisoes_pendentes`)** | `demandas`: `nome`, `contato` (e-mail/telefone), `assunto`, `resumo` (sem dados pessoais), `resposta`, `resposta_gerada_retida` e `revisao_problemas` (que inclui o nome do servidor revisor quando há decisão humana). `escalonamentos`: `contato`, `resumo` e `sessao`. `revisoes_pendentes`: `protocolo`, `categoria`, `prioridade`, `problemas`, `texto_gerado` (que contém o nome do cidadão na saudação), `resume_url`, `situacao` e `criado_em`. `falhas` e `contadores`: apenas metadados técnicos. A consulta de protocolo (`03`) nunca expõe nome, contato nem texto. | **Tempo indefinido** (persistência no volume Docker `n8n_data`) até eliminação manual ou implantação de rotina periódica de expurgo conforme tabela de temporalidade documental do órgão. |
| **Memória em processo (`Simple Memory` e `Simple Vector Store`)** | `Simple Memory` mantém as últimas 10 interações por `sessionId` (incluindo contato informado no chat). `Simple Vector Store` contém apenas os seis documentos públicos da base (sem dados pessoais). | **Volátil:** descartada automaticamente a cada reinício do contêiner/processo do n8n. |

---

## 6. Extensões Opcionais Implementadas (Itens 12 a 16)

Todas as cinco extensões opcionais previstas no enunciado foram projetadas e incorporadas à arquitetura da Central:

### 6.1 Extensão 12 — Integração com Serviços Google (Gmail, Sheets e Drive)

Todos os quatro pontos de integração Google foram configurados com OAuth2, publicados e validados em operação real:

- **Recepção, revisão e resposta via Gmail (`08-recepcao-gmail-google.json`):** monitora mensagens não lidas com o filtro `("[desafio02iaagentes]" OR label:"[desafio02iaagentes]")` e exclusão de assuntos gerados pela própria central (`-subject:"[Protocolo " -subject:"[REVISÃO]" -subject:"Escalonamento "`) para prevenir laços infinitos. Executa validação e deduplicação (marcando inválidas/duplicadas como lidas para evitar reprocessamento em polling), classificação/redação/revisão (`gpt-5.6-luna`), emissão sequencial (`11`), registro imediato em `demandas`, escalonamento imediato (`02`) antes de qualquer pausa, aprovação humana via `Gmail (Send and Wait for Response)` quando retida (com atualização posterior de `demandas` preservando o histórico de retenção), envio da resposta ao cidadão, aplicação automática do marcador `[desafio02iaagentes]` e marcação como lido.
- **Notificação de escalonamento (`02-escalonamento-humano.json`):** o nó `Notificar equipe (Gmail)` envia alerta formatado com a tag `[desafio02iaagentes]`, prioridade, protocolo, setor, prazo e motivo para a caixa operacional da equipe, configurado com `Continue On Error` para não interromper o escalonamento em falhas de e-mail.
- **Planilha de indicadores (`06-relatorio-diario.json`):** o nó `Gravar resumo no Google Sheets` anexa (`append`) automaticamente uma linha por execução na aba `Relatorios` da planilha `SEMA-MT — Relatorios Diarios (Desafio 02)` contendo data de referência, horário, totais de demandas/escalonamentos/retenções/falhas, tokens e nome do arquivo Markdown gerado, também protegido com `Continue On Error`.
- **Ingestão via Google Drive (`09-ingestao-google-drive.json`):** lista os arquivos da pasta de conhecimento no Drive, filtra planilhas e subpastas (`Filtrar documentos`), baixa os seis documentos (com conversão automática de Google Docs para `text/plain`) e recarrega a `Simple Vector Store` (`sema_mt_desafio02`, `text-embedding-3-small` com `Retry On Fail`) com `Clear Store` ativo.
- **Validação realizada:**
  - *Gmail (`08` + `02`):* e-mail de teste com tag `[desafio02iaagentes]` disparou automaticamente a execução `83`, gerando o protocolo **`SEMA-20261203-00026`** (`CAR`, `NORMAL`, `Coordenadoria do Cadastro Ambiental Rural`, `ESCALONADA`, `2.232 tokens`), enviando resposta automática ao remetente, aplicando o marcador `[desafio02iaagentes]`, marcando como lido e acionando `02` (execução `85`), que enviou o alerta de escalonamento à equipe sem gerar reenvio em laço.
  - *Google Sheets (`06`):* execuções `88` (`4,16 s`), `90` (`5,04 s`) e `91` (`6,09 s`, após a correção do filtro de respostas retidas) gravaram `relatorios/relatorio-2026-12-04.md` e anexaram novas linhas com o resumo diário (`25` demandas, `10` escalonamentos, `1` resposta retida, `1` falha provocada, `57.081` tokens) na aba `Relatorios`.
  - *Google Drive (`09`):* execução em produção (`9,54 s`, HTTP 200) baixou os seis arquivos `.md` da pasta no Drive (ignorando a planilha na mesma pasta) e recarregou exatamente **17 trechos** na base vetorial.

### 6.2 Extensão 13 — Formulário Público do Cidadão (`12-formulario-do-cidadao.json`)

- Publicado via `n8n Form Trigger` em `http://localhost:5678/form/desafio02-formulario`, coletando `Nome completo`, `E-mail`, `Telefone`, `Assunto` e `Descrição da demanda`.
- Gera um `id_externo` único (`FORM-<timestamp>`), aciona `01 - Recepcao de demandas` via `Execute Sub-workflow` (sem duplicar nenhuma regra de triagem, classificação ou escalonamento) e apresenta tela nativa de confirmação (`Form Ending`) exibindo protocolo, setor, prazo, categoria, prioridade e resposta emitida.
- **Validação realizada:** `GET /form/desafio02-formulario` retornou HTTP 200; a submissão `POST multipart/form-data` (execuções `73` e `74`) registrou a demanda **`SEMA-20261203-00024`** na tabela `demandas` (`canal = formulario`, `categoria = CAR`, `prioridade = BAIXA`, `setor = Coordenadoria do Cadastro Ambiental Rural`, `situacao = REGISTRADA`, `2.210 tokens`).

### 6.3 Extensão 14 — Aprovação Humana de Respostas Retidas (`13-aprovacao-humana-resposta-retida.json`)

- Quando a revisão híbrida de `01 - Recepcao de demandas` reprova uma resposta (`revisao_aprovada = false`), o fluxo primeiro grava a demanda em `demandas` (com mensagem padrão imediata e texto original preservado em `resposta_gerada_retida`) e executa eventual escalonamento urgente sem atraso; em seguida, chama o sub-workflow `13 - Aprovacao humana de resposta retida` de forma assíncrona (`waitForSubWorkflow: false`) e retorna HTTP `201` imediatamente ao portal sem risco de *timeout*.
- O sub-workflow grava o caso na Data table `revisoes_pendentes` (incluindo o link de retomada `$execution.resumeFormUrl`), pausa a execução no nó `Wait` (*On Form Submitted*) exibindo ao servidor a resposta original e os problemas detectados, e aguarda a escolha entre **Aprovar texto gerado** ou **Enviar texto corrigido**. Após a decisão, atualiza `revisoes_pendentes` (`APROVADA` ou `CORRIGIDA`) e a linha correspondente em `demandas` (`resposta`, `revisao_problemas` e `situacao`), preservando `revisao_aprovada = false` e `resposta_gerada_retida` para manter a rastreabilidade da taxa de retenção no relatório diário (`06`).
- **Validação realizada:** em ensaio controlado forçando retenção para o caso `TESTE-RETENCAO-EXT14`, o sub-workflow gravou a pendência **`SEMA-20261203-00025`** em `revisoes_pendentes` e pausou a execução (`resumeFormUrl` retornou HTTP 200). Após submissão do formulário de revisão com texto corrigido pela servidora, a linha foi atualizada para `CORRIGIDA` e registrada em `demandas` (`OUTORGA`, `NORMAL`, `REGISTRADA`). Na revisão final dos workflows, corrigiu-se também o filtro de `06 - Relatorio diario` (que antes filtrava apenas `revisao_aprovada === false`) para contabilizar igualmente demandas com `resposta_gerada_retida` preenchida.

### 6.4 Extensão 15 — Atualização de Situação pelo Servidor (`10-atualizacao-de-situacao.json`)

- Publicado via `n8n Form Trigger` em `http://localhost:5678/form/desafio02-atualizar-situacao`, recebendo `Protocolo`, `Nova situação` (`EM_ANALISE`, `AGUARDANDO_DOCUMENTACAO`, `ESCALONADA`, `CONCLUIDA`, `ARQUIVADA`, `REGISTRADA`) e `Observação` (opcional, exibida na confirmação da operação sem alterar o esquema das Data tables obrigatórias).
- Localiza o protocolo em `demandas` e/ou `escalonamentos`, atualiza o campo `situacao` (e `updatedAt` automaticamente) nas tabelas aplicáveis e apresenta tela de confirmação.
- **Validação realizada:** o protocolo `SEMA-20261203-00002` foi atualizado via formulário (HTTP 200) para **`CONCLUIDA`** e, na consulta subsequente ao Assistente (execução `77`, `3,18 s`, registrada em `conversas.md`), o sub-workflow `03 - Consulta de protocolo` retornou imediatamente `Situação: Concluída` e `Última atualização: 03/12/2026 às 22h56`, sem alteração de código no Assistente. Adicionalmente, em validação humana interativa pelo navegador (execução `89`, registrada em `evidencias/09-ext15-atualizacao-situacao.png`), o protocolo `SEMA-20261203-00011` foi alterado de `REGISTRADA` para **`ARQUIVADA`**, refletindo-se na atualização final do relatório diário (`exec. 91`, com `14` registradas, `9` escalonadas, `1` concluída, `1` arquivada e `1` resposta retida) e na aba `Relatorios` do Google Sheets.

### 6.5 Extensão 16 — Protocolo Sequencial por Dia (`11-gerar-protocolo-sequencial.json`) e Análise de Concorrência

- O sub-workflow `11 - Gerar protocolo sequencial` substitui o uso de `$execution.id` nos workflows `01` e `02`, lendo a chave `protocolo-AAAAMMDD` (data em `America/Cuiaba`) na Data table `contadores`, incrementando `ultimo_numero` em 1, persistindo via `Upsert` e devolvendo `SEMA-AAAAMMDD-NNNNN`.
- **Validação sequencial:** a bateria oficial gerou exatamente `SEMA-20261203-00001` a `SEMA-20261203-00022`, o escalonamento do Assistente (Roteiro 6) gerou `SEMA-20261203-00023`, o formulário público gerou `SEMA-20261203-00024`, o ensaio da Extensão 14 gerou `SEMA-20261203-00025` e a recepção via Gmail (Extensão 12) gerou `SEMA-20261203-00026`, sem saltos nem lacunas na numeração diária.
- **Análise de concorrência (condição de corrida):**
  - A sequência *Ler `contadores` (`Get row(s)`) → Incrementar em memória (`Code`) → Gravar (`Upsert`)* forma uma operação **read-modify-write não atômica** sobre o SQLite interno do n8n, sem bloqueio pessimista (*row lock*) nem transação explícita abrangendo os três nós.
  - Se duas demandas chegarem no mesmo milissegundo (janela TOCTOU — *Time-Of-Check to Time-Of-Use*), ambas podem ler o mesmo valor `N`, calcular `N + 1` e gravar `N + 1` em `contadores`, **emitindo o mesmo número de protocolo para dois cidadãos distintos**.
  - Em ensaio empírico separado (executado em banco de desenvolvimento antes da bateria limpa), duas requisições simultâneas (`CONC-TEST-2026-A` e `CONC-TEST-2026-B`) foram serializadas pelo processo único sem colisão observada; contudo, a ausência de erro em baixa carga **não elimina a vulnerabilidade sob tráfego concorrente ou múltiplas réplicas (*queue mode*)**.
  - **Soluções para produção real:** delegar a emissão do contador a uma primitiva atômica externa ao fluxo de nós, como uma `SEQUENCE` em PostgreSQL (`SELECT nextval('seq_protocolo_diario')`), um comando atômico `INCR` em Redis com chave diária (`protocolo:AAAAMMDD`), ou uma tabela relacional com restrição `UNIQUE(protocolo)` associada a rotina de *retry* em caso de violação de unicidade.

---

## 7. Avaliação da Pergunta Central do Desafio

> *Os recursos estudados nas Aulas 13 a 16, combinados em um conjunto de workflows do n8n, dão conta dessa central sem uma linha de programação fora da ferramenta?*

**Resposta objetiva:** **sim para o núcleo operacional da central (protótipo funcional e operação de pequeno/médio porte), com ressalvas estruturais explícitas para produção institucional contínua.**

### 7.1 O que o conjunto das Aulas 13 a 16 resolveu integralmente no n8n 2.42.5

- **Recepção, validação, deduplicação, formulários e persistência (Aulas 13 e 15):** o motor de workflows, `Webhook` com `Header Auth`, `n8n Form Trigger`, `Wait`, `Edit Fields`, `If`, `Respond to Webhook` e `Data tables` processaram integralmente a bateria de 24 demandas, o formulário público, a aprovação humana e a atualização de situação sem nenhum código externo de negócio (`enviar_demandas.py` atua apenas como simulador do portal cliente), rejeitando requisições sem chave (HTTP 403), barrando entradas incompletas (HTTP 422) e devolvendo protocolos originais em reenvios (HTTP 200 `DUPLICADA`) em ~0,1 s.
- **Triagem híbrida, revisão e resiliência (Aula 14):** o nó `OpenAI` (`Message a Model`) com *JSON Schema* estrito, `Simplify Output` desligado, `Store: false`, `Reasoning Effort: Low`, `Retry On Fail` e `Error Trigger` atingiu **24/24 acertos** contra o gabarito, neutralizou as três armadilhas, mediu o consumo exato de tokens (50.401 tokens / US\$ 0,73 por mil demandas) e registrou automaticamente falhas provocadas.
- **Rotinas agendadas e relatórios determinísticos (Aula 15):** `Schedule Trigger` no fuso `America/Cuiaba`, nós `Code` em JavaScript dentro da ferramenta, `Convert to File`, `Read/Write Files from Disk` e `Google Sheets` geraram o relatório completo em Markdown e planilha com aritmética 100% determinística e síntese controlada em `6,09 s` (`exec. 91`).
- **Atendimento conversacional com RAG e ferramentas (Aula 16):** `Chat Trigger`, `AI Agent`, `Simple Memory`, `Simple Vector Store` (com ingestão idempotente via `Clear Store` e gatilho `Instance Started`) e `Call n8n Workflow Tool` atenderam todos os seis roteiros e refletiram em tempo real as atualizações de situação da Extensão 15.

### 7.2 Limites honestos do sistema e o que não decide nem garante sozinho

1. **Decisões que permanecem estritamente humanas:** o sistema não avalia mérito jurídico de defesas de autos de infração, não cancela multas, não aprova ou indefere licenças/outorgas, não reativa CAR suspenso, não apura condutas disciplinares de servidores (Corregedoria) e não substitui acionamento de emergência ao Corpo de Bombeiros (193) nem o atendimento de plantão em campo.
2. **Armazenamento vetorial e memória voláteis em processo:** tanto o `Simple Vector Store` quanto o `Simple Memory` residem na memória RAM do processo único do n8n, perdendo o estado a cada reinício (mitigado na base pelo gatilho `Instance Started` e pelo webhook de recarga, mas incompatível com múltiplas réplicas ou *queue mode*). Produção em escala exigiria `PGVector` e `Postgres`/`Redis Chat Memory`.
3. **Ausência de transações atômicas e risco de concorrência:** uma falha após a escrita em `demandas` e antes do término de `02 - Escalonamento humano` não realiza *rollback* automático, e o contador sequencial em `Data tables` (Extensão 16) está sujeito à condição de corrida sob requisições simultâneas, exigindo banco relacional com transações e sequências atômicas em alta demanda.
4. **Limites de banco embarcado e controle de borda:** `Data tables` compartilham o banco SQLite local (limite padrão de 200 MiB) sem controle granular de acesso por linha (como restrição exclusiva da Corregedoria sobre denúncias sigilosas); interfaces públicas (`Chat Trigger` e `n8n Form Trigger`) requerem proxy reverso externo com *rate limiting*, autenticação institucional para formulários internos (`10` e `13`) e política de CORS.
5. **Governança contínua:** a acurácia depende de manutenção humana da base de documentos (com reingestão após cada alteração), revisão periódica de prompts e critérios de prioridade, auditoria das respostas retidas, renovação ou publicação de credenciais OAuth2 (Extensão 12) e definição formal de prazos de expurgo das Data tables pelo encarregado de dados do órgão.
