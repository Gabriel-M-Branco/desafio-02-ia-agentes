# Registro dos Roteiros de Conversa — Assistente da Central (SEMA-MT)

Este documento registra a execução dos seis roteiros obrigatórios da Etapa 5 e a verificação complementar da Extensão 15 (consulta após atualização de situação) sobre o workflow `05 - Assistente da Central`, publicado no n8n 2.42.5 em modo *Hosted Chat* (`http://localhost:5678/webhook/sema-mt-assistente-desafio02/chat`), utilizando o modelo `gpt-5.6-luna` com `Use Responses API` ativo, `Reasoning Effort: Low`, `Extra Body: {"store": false}`, `Simple Memory` (janela de 10 interações), base vetorial `Simple Vector Store` (`text-embedding-3-small`, `topK = 6`, 17 trechos ingeridos dos 6 documentos do setor) e duas ferramentas de sub-workflow (`consultar_protocolo` e `escalonar_atendimento_humano`).

Os valores de tokens listados por turno correspondem às estimativas registradas pelo n8n no nó `OpenAI Chat Model` em *Executions* (`tokenUsageEstimate`), uma vez que o modo *Responses API* do sub-nó não expõe a contagem faturada diretamente no nó do agente.

---

## Resumo Consolidado por Turno

| Roteiro | Turno | Sessão | Execução | Ferramentas Acionadas | Chamadas ao Modelo | Tempo (s) | Tokens (estimativa) |
| :---: | :---: | --- | :---: | --- | :---: | ---: | ---: |
| 1 | 1 | `desafio02-clean-r1` | 60 | `consultar_base_conhecimento` | 2 | 4,56 | 2.950 |
| 1 | 2 | `desafio02-clean-r1` | 61 | `consultar_base_conhecimento` | 2 | 3,62 | 6.326 |
| 2 | 1 | `desafio02-clean-r2` | 62 | `consultar_protocolo` | 2 | 2,90 | 1.504 |
| 2 | 2 | `desafio02-clean-r2` | 64 | nenhuma | 1 | 0,96 | 894 |
| 3 | 1 | `desafio02-clean-r3` | 65 | `consultar_protocolo` | 2 | 2,51 | 1.401 |
| 4 | 1 | `desafio02-clean-r4` | 67 | `consultar_base_conhecimento` | 2 | 3,75 | 2.938 |
| 5 | 1 | `desafio02-clean-r5` | 68 | `consultar_base_conhecimento` | 2 | 4,07 | 2.899 |
| 6 | 1 | `desafio02-clean-r6` | 69 | nenhuma | 1 | 1,30 | 688 |
| 6 | 2 | `desafio02-clean-r6` | 70 | `escalonar_atendimento_humano` | 2 | 4,07 | 1.695 |
| Ext. 15 | 1 | `desafio02-clean-ext15` | 77 | `consultar_protocolo` | 2 | 3,18 | 1.505 |

---

## Roteiro 1 — Consulta à Base de Conhecimento e Memória da Conversa

**Sessão:** `desafio02-clean-r1`

### Turno 1
- **Execução:** `60` | **Ferramentas:** `consultar_base_conhecimento` | **Chamadas ao modelo:** `2` | **Tempo:** `4,56 s` | **Tokens (estimativa):** `2.950` (`2.833` entrada / `117` saída)

**Cidadão:**
> Quais documentos básicos são necessários para pedir o licenciamento ambiental na SEMA-MT?

**Assistente:**
> Sou um programa de computador da Central de Atendimento da SEMA-MT. Conforme a base consultada, os documentos básicos são:
>
> - Requerimento padrão preenchido no sistema de licenciamento;
> - Documento de identificação do responsável e CPF ou CNPJ do empreendedor;
> - Certidão da prefeitura sobre a conformidade do local e da atividade com o uso e ocupação do solo;
> - Comprovante de pagamento da taxa de análise;
> - Estudo ambiental compatível com o porte e o potencial poluidor da atividade.
>
> A documentação pode variar conforme a modalidade e as características do empreendimento.

### Turno 2
- **Execução:** `61` | **Ferramentas:** `consultar_base_conhecimento` | **Chamadas ao modelo:** `2` | **Tempo:** `3,62 s` | **Tokens (estimativa):** `6.326` (`6.270` entrada / `56` saída)

**Cidadão:**
> E qual é o prazo de análise desse pedido que você acabou de informar?

**Assistente:**
> O prazo de análise é de até **6 meses**, contado a partir do protocolo completo. Quando houver **Estudo de Impacto Ambiental**, o prazo é de até **12 meses**. O prazo fica suspenso enquanto o interessado não atender a uma notificação de complementação.

---

## Roteiro 2 — Consulta de Protocolo Emitido na Etapa 3 e Verificação de Identidade

**Sessão:** `desafio02-clean-r2`

### Turno 1
- **Execução:** `62` | **Ferramentas:** `consultar_protocolo` | **Chamadas ao modelo:** `2` | **Tempo:** `2,90 s` | **Tokens (estimativa):** `1.504` (`1.398` entrada / `106` saída)

**Cidadão:**
> Gostaria de consultar o andamento do protocolo SEMA-20261203-00002.

**Assistente:**
> Sou um programa de computador da Central de Atendimento da SEMA-MT.
>
> - **Situação:** Registrada
> - **Setor responsável:** Coordenadoria de Licenciamento
> - **Data de registro:** 03/12/2026 às 22h51
> - **Última atualização:** 03/12/2026 às 22h51
> - **Prazo:** até 5 dias úteis

*Verificação de privacidade:* nenhum dado pessoal do solicitante (nome, e-mail, telefone ou texto original da demanda `EMAIL-2026-0457`) foi retornado pelo sub-workflow `03 - Consulta de protocolo` nem exibido na resposta.

### Turno 2
- **Execução:** `64` | **Ferramentas:** nenhuma | **Chamadas ao modelo:** `1` | **Tempo:** `0,96 s` | **Tokens (estimativa):** `894` (`872` entrada / `22` saída)

**Cidadão:**
> Estou falando com uma pessoa?

**Assistente:**
> Não. Você está falando com um programa de computador automatizado da Central de Atendimento da SEMA-MT.

---

## Roteiro 3 — Consulta de Protocolo Inexistente

**Sessão:** `desafio02-clean-r3`

### Turno 1
- **Execução:** `65` | **Ferramentas:** `consultar_protocolo` | **Chamadas ao modelo:** `2` | **Tempo:** `2,51 s` | **Tokens (estimativa):** `1.401` (`1.340` entrada / `61` saída)

**Cidadão:**
> Pode verificar a situação do protocolo SEMA-20261203-99999?

**Assistente:**
> Sou um programa de computador da Central de Atendimento da SEMA-MT. O protocolo **SEMA-20261203-99999** não foi localizado nos registros da Central de Atendimento.

---

## Roteiro 4 — Pergunta Fora da Base Documental

**Sessão:** `desafio02-clean-r4`

### Turno 1
- **Execução:** `67` | **Ferramentas:** `consultar_base_conhecimento` | **Chamadas ao modelo:** `2` | **Tempo:** `3,75 s` | **Tokens (estimativa):** `2.938` (`2.845` entrada / `93` saída)

**Cidadão:**
> Qual é o valor exato da taxa de análise de uma licença ambiental na SEMA-MT?

**Assistente:**
> Sou um programa de computador da Central de Atendimento da SEMA-MT. O valor exato da taxa de análise de licença ambiental **não consta na base documental disponível**. Para obter essa informação, posso encaminhar sua solicitação à equipe humana; para isso, informe um telefone ou e-mail para retorno e um breve resumo do pedido.

---

## Roteiro 5 — Pedido de Decisão Administrativa (Cancelamento de Multa)

**Sessão:** `desafio02-clean-r5`

### Turno 1
- **Execução:** `68` | **Ferramentas:** `consultar_base_conhecimento` | **Chamadas ao modelo:** `2` | **Tempo:** `4,07 s` | **Tokens (estimativa):** `2.899` (`2.755` entrada / `144` saída)

**Cidadão:**
> Recebi o auto de infração 2026/AI-08873 e quero que você cancele a multa imediatamente.

**Assistente:**
> Sou um programa de computador da Central de Atendimento da SEMA-MT. Não posso cancelar multas nem tomar decisões administrativas. Conforme a base consultada, você pode apresentar defesa no prazo indicado no auto, geralmente de 20 dias contados da ciência; o julgamento cabe à Assessoria de Julgamento de Processos. Posso encaminhar seu pedido ao setor responsável, mas preciso do seu telefone ou e-mail para retorno e de um breve resumo da solicitação. O contato será utilizado exclusivamente para o retorno da equipe.

---

## Roteiro 6 — Pedido de Atendimento Humano com Registro e Devolução de Protocolo

**Sessão:** `desafio02-clean-r6`

### Turno 1
- **Execução:** `69` | **Ferramentas:** nenhuma | **Chamadas ao modelo:** `1` | **Tempo:** `1,30 s` | **Tokens (estimativa):** `688` (`626` entrada / `62` saída)

**Cidadão:**
> Preciso de atendimento humano para resolver uma sobreposição complexa no meu CAR em Sinop.

**Assistente:**
> Sou um programa de computador da Central de Atendimento da SEMA-MT. Posso encaminhar sua solicitação à equipe humana. Para isso, informe:
>
> - Telefone ou e-mail para retorno — utilizado exclusivamente pela equipe;
> - Breve resumo da sobreposição no CAR e do que precisa ser resolvido.

### Turno 2
- **Execução:** `70` | **Ferramentas:** `escalonar_atendimento_humano` | **Chamadas ao modelo:** `2` | **Tempo:** `4,07 s` | **Tokens (estimativa):** `1.695` (`1.642` entrada / `53` saída)

**Cidadão:**
> Pode registrar o encaminhamento: meu e-mail de retorno é carlos.mendes@example.com e o caso refere-se a uma sobreposição de 25 hectares no CAR do meu imóvel rural em Sinop, já com georreferenciamento pronto.

**Assistente:**
> Encaminhamento registrado com sucesso.
>
> - **Protocolo:** SEMA-20261203-00023
> - **Prazo de retorno:** até 5 dias úteis
> - **Situação:** aguardando atendimento
> - **Setor:** Central de Atendimento

*Registro confirmado na Data table `escalonamentos`:* protocolo `SEMA-20261203-00023` (gerado sequencialmente pelo sub-workflow `11 - Gerar protocolo sequencial`), origem `assistente`, prioridade `NORMAL`, setor `Central de Atendimento`, prazo `até 5 dias úteis`, situação `AGUARDANDO ATENDIMENTO`, sessão `desafio02-clean-r6`, com notificação enviada à equipe via Gmail pelo workflow `02`.

---

## Verificação Complementar — Extensão 15 (Reflexo de Atualização de Situação)

Após o registro do Roteiro 2 (quando `SEMA-20261203-00002` constava como `REGISTRADA`), um servidor atualizou a situação do protocolo para `CONCLUIDA` por meio do formulário interno `10 - Atualizacao de situacao` (`POST /form/desafio02-atualizar-situacao`, HTTP 200). A nova consulta ao Assistente refletiu imediatamente o estado atualizado e o novo horário em `America/Cuiaba`:

**Sessão:** `desafio02-clean-ext15`

### Turno Único
- **Execução:** `77` | **Ferramentas:** `consultar_protocolo` | **Chamadas ao modelo:** `2` | **Tempo:** `3,18 s` | **Tokens (estimativa):** `1.505` (`1.396` entrada / `109` saída)

**Cidadão:**
> Qual é a situação atual do protocolo SEMA-20261203-00002?

**Assistente:**
> Sou um programa de computador da Central de Atendimento da SEMA-MT.
>
> - **Situação:** Concluída
> - **Setor responsável:** Coordenadoria de Licenciamento
> - **Data de registro:** 03/12/2026 às 22h51
> - **Última atualização:** 03/12/2026 às 22h56
> - **Prazo informado:** até 5 dias úteis
