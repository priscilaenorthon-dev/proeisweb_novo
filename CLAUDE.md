# CPROEIS — Automação de marcação de vagas no PROEIS RJ

> Memória do projeto. Este arquivo é lido no início de toda sessão do Claude Code.
> Objetivo do dono: **não perder vaga TITULAR** que abre às **6h de quinta-feira**.

## ⭐ CHECAR PRIMEIRO na próxima quinta (30/07) — dúvida do dono
Ler o log `run_scheduled` da quinta (agora completo, 8000 linhas) e responder:
1. **Horário EXATO (Brasília) de cada vaga marcada** — foi antes ou depois das 6h00?
2. **Apareceu alguma vaga TITULAR antes das 6h00** no dropdown/na varredura?
   (Hoje 23/07 não deu pra provar: o log tinha só 2000 linhas e cortou o começo.)
Grep no `content` por: `Clicando em 'Eu Vou'`, `Clicado Eu vou`, `Marcacao confirmada`,
e pelos horários `[HH:MM:SS]` (UTC; Brasília = -3h). Reportar ao dono.

## O que é
App que automatiza a marcação de plantões voluntários (vagas) no site do PROEIS RJ
(`www.proeis.rj.gov.br`, ASP.NET WebForms com __VIEWSTATE e captcha). O usuário
cadastra "eventos" (convênio + CPA + data + hora + tipo) e o sistema loga, resolve
o captcha e marca a vaga.

- **Dono/usuário:** Helpmacae (tihelpmacae@gmail.com). Responder sempre em **português**.
- **Login PROEIS:** ID funcional 51134322 (usuário "AUGUSTO RODRIGUES QUITAR").
- Regra do site: **1 sessão ativa por conta** — um segundo login derruba o primeiro.
- Regra do site: **todas as vagas atualizam 6h de quinta**; cada quinta abre um
  conjunto de datas (a vaga só aparece na data em que o plantão acontece).

## Infra (Google Cloud) — projeto `gen-lang-client-0105958041`
- **Cloud Run:** serviço `proeisweb-novo`, região `southamerica-east1`.
  URL: `https://proeisweb-novo-lgiom3zfja-rj.a.run.app`
  min=max=1 instância (sempre quente), cpuIdle=True, timeout 1800s.
- **Firestore:** database `proeis`. Coleções: `events`, `operation_logs`
  (TTL 14 dias), `captcha_dataset` (TTL 60d), `proeis_session` (doc `current`).
- **Cloud Build:** deploy manual via REST (ver abaixo).
- **Cloud Scheduler** (fuso America/Sao_Paulo, toda quinta):
  - `proeis-warmup-5h47/5h52/5h55` → POST `/api/session-keepalive-web` (aquece a sessão)
  - `proeis-robo-quinta` (5h58) → POST `/api/run-scheduled` (marcação, janela 600s)
  - Avisos (Routine/trigger do Claude, push+email): 6h09 lê o resultado e notifica.

## Custo — REGRA IMPORTANTE
**NÃO usar Gemini em massa.** A IA de captcha é um modelo próprio (ONNX) que resolve
de graça. Gemini só como fallback raro. Rótulos de treino vêm do próprio site
(captchas `accepted=true` no Firestore = rótulo grátis).

## Captcha (OCR próprio)
- CNN PyTorch → ONNX (onnxruntime), preprocess BILINEAR 160x64, CHARS "0123456789ABCDEF".
- Código: `captcha_tests/train/` (train_real.py, export_onnx.py, model.onnx).
- Modelo em produção: ~75% gold (28 imgs humanas), ~92% em holdout real.
- Retreino: `train_real.py` (pré-treino sintético + fine-tune nos reais). Só faz
  deploy do modelo novo se o gold for **>=** o atual. Trigger semanal existe.

## Arquivos principais
- `proeis_http.py` — engine da automação (login, captcha, filtros, marcação em lote
  `run_batch_events`/`run_one_batch_event`, `choose_target_event`).
- `api/index.py` — FastAPI. Endpoints: `/api/run`, `/api/run-batch-fast` (SSE),
  `/api/run-scheduled` (robô 6h, protegido por header `X-Scheduler-Secret`),
  `/api/list-vagas` (SSE), `/api/events`, `/api/session-keepalive-web`, etc.
- `web/` — PWA (app.js, index.html, styles.css, proeis-fixes.js). Sem service worker.

## 🔑 Acesso ao Google Cloud (configurado em 19/08)
Credencial permanente: **conta de serviço `claudinho@gen-lang-client-0105958041.iam.gserviceaccount.com`**,
guardada na **variável de ambiente `CLAUDINHO_SA_KEY`** do ambiente do Claude Code (JSON em uma linha).
Sobrevive à reciclagem do container — não precisa mais pedir reautorização ao dono.

Para obter um token no início da sessão (script versionado, não some com o container):
```bash
TOKEN=$(python3 scripts/gcp_auth.py)
curl -H "Authorization: Bearer $TOKEN" https://firestore.googleapis.com/v1/projects/...
```
Papéis da `claudinho@`: `run.admin`, `cloudscheduler.admin`, `datastore.user`,
`storage.objectAdmin`, `cloudbuild.builds.editor`, `iam.serviceAccountUser` —
cobre Firestore, Cloud Run, Scheduler, Storage e deploys. **Não tem** poder de IAM
nem de faturamento (proposital).
⚠️ Se `CLAUDINHO_SA_KEY` não estiver setada, o dono precisa colá-la nas configurações
do ambiente. **A chave NUNCA vai pro git** — continua valendo a regra.

## Como fazer deploy (fluxo testado)
1. Precisa de token OAuth Google (escopo cloud-platform). O usuário autoriza; o
   refresh_token/SA key ficam no **scratchpad da sessão** (NÃO no git).
2. `git archive HEAD` → upload p/ `gs://gen-lang-client-0105958041_cloudbuild/source/src-<sha>.tar.gz`
3. POST em Cloud Build: steps docker build/push + `gcloud run services update
   proeisweb-novo --image ... --region southamerica-east1`. Espera SUCCESS.
4. Confirma `latestReadyRevision` + `CONDITION_SUCCEEDED` + tráfego 100.
- Branch de trabalho: `claude/cloud-logs-access-12zrvi`.
- **Credenciais nunca vão pro git.** Ficam no scratchpad ou como env var do serviço.

## Como marcar/estudar depende de ler LOGS do Firestore
- `operation_logs` guarda cada operação (kind: `run_scheduled`, `run_batch_fast`,
  `run`, `listar`). Campo `content` = log completo (até 8000 linhas).
- Query com filtro `kind` + `orderBy created_at` **já funciona** — o índice composto
  (`kind` ASC + `created_at` DESC) foi criado em 06/08 e está READY. Antes disso o
  Firestore devolvia `400 FAILED_PRECONDITION "The query requires an index"`, o que
  quebrava o cron de aviso das 6h09 (o dono recebia push dizendo que "o Google
  bloqueou e pediu para ajustar"). Não precisa mais contornar no Python.

## Estado atual das melhorias (roadmap)
Feito:
- Robô agendado 6h (Cloud Scheduler → /api/run-scheduled), titular-only.
- Aquecimento pré-6h (keepalive 5h47/52/55) — entra cedo, mantém sessão viva.
- Fix `KeyError 'data'` (página vazia sob carga vira retry, não crash) via `require_fields`.
- Robô agendado ignora endereço no casamento (env `SCHEDULED_MATCH_ENDERECO=1` reativa).
- Listagem web ao vivo (SSE padding 8KB + flush).
- Log 8000 linhas, TTL 14 dias.
- **Melhoria 1 — cortar datas mortas:** após grace (~6h01), descarta evento sem vaga
  por N rodadas (`BATCH_DEAD_GRACE_SECONDS`, `BATCH_DEAD_DROP_AFTER`).
Em andamento (implementar/testar antes de 30/07):
- **Melhoria 2 — pegar várias vagas na mesma tela** (mesmo convênio+data): marcar
  todas de uma vez sem re-navegar (evita perder vaga enquanto processa outro evento).
- **Melhoria 3 — re-scan na virada das 6h**: descartar telas antigas exatamente às
  6h00 pra pegar o lote novo que cai nesse instante.

## Aprendizados sobre os erros das 6h (da análise dos logs)
- Maior gargalo: **site sobrecarregado às 6h** recusa captcha VÁLIDO em massa
  (a IA acerta, o site rejeita) + derruba conexão (SSL EOF). Defesa = insistência.
- "sem Eu Vou" = data não tem plantão daquele evento (data morta) → melhoria 1.
- "pendente" = vaga existia mas marcação falhou (captcha/site) → melhorias 2 e 3.
- Cada convênio publica datas diferentes; conferir com **Listar Vagas** quais datas
  realmente têm vaga antes de cadastrar.

### Rodada de 06/08 (quinta) — 2 marcadas, 1 titular perdida
- Marcou **MOTO PATRULHA SÃO FIDÉLIS 13/08 e 15/08** (6h00:01 e 6h00:58). IA de
  captcha: **147 resolvidos, 100% OCR-local, 0 Gemini** (conf até 1.00) — a IA não
  falhou nenhuma vez.
- **Perdeu a RAS SÃO FIDÉLIS titular**: o robô achou a vaga e clicou "Eu Vou" **3x**,
  e nas 3 o site respondeu "Confirmacao de sucesso NAO encontrada" (site sobrecarregado
  recusando submissão válida). Sinais de pico: 93 páginas vazias, 36 captchas recusados
  no filtro, 9 quedas de conexão.
- **Próxima melhoria (a fazer):** quando achar a titular mas o site recusar a
  confirmação, **insistir muito mais** nesse evento (usou só 536s de 600s — sobra tempo)
  e **parar de rotular como "sem vaga (data sem plantao)"**, que é diagnóstico errado.
- Lição: às 8h30 o lote já esvaziou (rodada manual deu 0/30). Só vale insistir NA HORA.

## ⚖️ REGRAS OFICIAIS do PROEIS (pesquisadas em 06/08) — LER ANTES DE MEXER NO ROBÔ
**Decreto 48.192/2022** (Diário Oficial RJ, fonte oficial) alterou o Dec. 43.538/2012:
- **§13 — teto semanal: no máximo 2 serviços em dias ÚTEIS + 2 em dias NÃO ÚTEIS, por ciclo semanal.**
- **§4º — no máximo 120 horas efetivas/mês** (= 15 turnos de 8h) e **mínimo 8h de repouso entre serviços**.
- §6º — durante **férias e licença especial PODE** participar (não bloquear por férias).
**Diretriz PM/3 nº 014/11** (BolPM 064): uma vez escalado, **obriga-se a cumprir** (salvo força maior);
**"tentar burlar a regulamentação" = suspensão de 3 meses + falta GRAVÍSSIMA**, reincidência = exclusão;
atestado/afastamento >72h em 30 dias exclui (retorno após 3 meses); restrição médica exclui.

📌 **DECISÃO DO DONO (06/08): não implementar controle de cota no robô e NÃO levantar mais esse
assunto.** O registro acima fica só como referência factual da pesquisa. O controle de quantos
plantões marcar é do dono, não do robô. Não sugerir trava de dias úteis/não úteis novamente.

NÃO encontrado em norma nenhuma (não inventar): horário "6h de quinta" (só "ciclos semanais");
conceito de titular vs reserva; significado de `curso: S/N`.

## Diagnóstico da recusa (por que perdemos vaga) — implementado 06/08
Antes, `confirm_if_needed` logava só `final_text[:1200]` = o dropdown de convênios; sucesso e recusa
saíam **idênticos** no log, então "site sobrecarregado" era dedução, não prova.
Agora `ProeisHTTP.extract_site_feedback()` tira o boilerplate e loga: mensagens de labels/spans
(id/class ~ msg|erro|alerta|valida), `alert()` do ASP.NET, o texto útil, e — o mais importante —
**se o rótulo da vaga alvo ainda aparece na página**:
- alvo **presente** → o site recusou nossa submissão;
- alvo **sumiu** → outro voluntário levou a vaga (corrida), insistir não adianta.
Na próxima quinta, **ler esses `[diagnostico]` no log** antes de decidir qualquer nova melhoria.

### Rodada de 10/09 — 1 marcada, 1 titular perdida (tela vazia)
Marcou só `35 ZE 19/09`. Descartou 4 eventos como "data morta" — e um deles (35 ZE
**15/09, 4 postos titular**) tinha vaga de verdade. Usou 295s de 600s: desistiu com
5 min de janela sobrando. Duas causas, **ambas corrigidas** (commit `405c328`):
1. A carência do corte de datas mortas contava do **início da rodada** (5h58+180s →
   expirava 6h01), mas o site só publicou as datas ~6h02 (depois de 4 erros 500).
   Agora é ancorada nas **6h00** (6h00+180s = 6h03).
2. **Tela vazia** (nenhuma linha "Eu Vou", nem de outros eventos) contava como rodada
   morta. É o site engasgando, não ausência de plantão — quando a data realmente não
   tem vaga, a tela volta com as vagas dos OUTROS eventos. Agora `choose_target_event`
   marca com `PAGINA_VAZIA_MARCA` e `is_empty_page_error()` faz o lote não contar.

### Rodada de 29/10 (quinta) — 4 marcadas, MELHOR resultado até hoje
Marcou 4 titular do lote 02–08/11: **RAS SÃO FIDÉLIS 04/11 22h, 06/11 22h, 07/11 14h,
08/11 06h** (+ a MOTO PATRULHA 01/11 13h da semana anterior = 5 no total, todas TITULAR).
Captcha: **0 recusados, 0 Gemini** — a IA não falhou nenhuma vez. 23.901 linhas de log.
Três problemas reais encontrados, **todos corrigidos** (ver abaixo):
1. **Log cortado:** o cap de 800KB guardava só a CAUDA; o log salvo começava às 6h05 e
   justamente as 4 marcações (6h00–6h05) ficaram de fora. Não deu pra provar horário.
2. **Data errada:** o log disse `08/11 22:00 confirmado`, mas o site gravou **06/11 22:00**.
   O clique caiu numa tela que não era a data pedida (VIEWSTATE/tela velha).
3. **Tempo mal gasto (o pior):** 20 tentativas foram todas em 06/11 e 07/11, que o site
   devolvia **em branco** (170 telas vazias, 9 quedas de conexão), enquanto a data 02/11
   — cortada como "data sem plantão" às ~6h03 com 6 tentativas — publicou a vaga
   **MOTO PATRULHA 02/11 13:00 titular** DEPOIS do corte. Ninguém voltou nela.
   Também escaparam 3 titular visíveis em 07/11 (RAS 06h, MOTO 13h, RAS 22h).

### Correções de 29/10 (as três)
1. **Log guarda começo + fim + linhas-chave** (`_log_excerpt`/`_log_head_tail` em
   `api/index.py`): bloco `=== LINHAS-CHAVE ===` no topo (marcação, `[diagnostico]`,
   `[auditoria]`, resumo por evento — nunca se perdem), depois 60% do começo e 40% do
   fim com marcador `[N linhas omitidas no meio]`. Env: `LOG_HEAD_RATIO` (0.6),
   `LOG_KEY_MAX_LINES` (600).
2. **Travessa de data + auditoria** (`proeis_http.py`): `page_selected_date()` lê a data
   que o site mostra como selecionada. A conferência roda em DOIS pontos: em `fill_filters`
   logo após filtrar (loga `[data-tela] confere/DIVERGENCIA/nao deu para ler` em toda
   filtragem) e de novo em `choose_target_event` antes do clique — ambos **se recusam a
   usar a tela** se não for a data pedida (erro comum → refaz o filtro, não conta como
   "sem vaga"). Validado contra o site real em 29/10: 35 filtragens, 35 `confere`,
   0 divergência, 0 falso positivo.
   Depois do sucesso, `audit_marking()` lê a lista oficial de marcados e loga
   `[auditoria] OK` ou `[auditoria] DIVERGENCIA` com a data real. Env: `CHECK_PAGE_DATE`,
   `AUDIT_MARKING`. Helpers novos: `extract_iso_date()`, `same_site_date()`.
3. **Rotação justa + re-admissão de datas** (`run_batch_events`): a fila agora é
   `vaga comprovada → demais → travados em tela vazia` (tela vazia vai pro fim, não
   monopoliza a rodada); e quando sobra janela e só restam eventos travados em tela
   vazia, as datas cortadas **voltam pra fila** (`Re-admitindo ...`). Env:
   `BATCH_DEAD_REVIVE_MAX` (3), `BATCH_DEAD_REVIVE_MIN_REMAINING` (60s).

### Rodada de 05/11 — 0 marcadas: o robô desistiu na porta de entrada
**Linha do tempo (Brasília):** 5h47:13 login OK, site rápido · 5h54:29 ainda saudável ·
**5h55:12 o site passa a RECUSAR CONEXÃO** (connect timeout, nem abre TCP) · 5h58:06 robô
inicia (6 sub-eventos, janela 600s) · 5h58:45 checagem de sessão falha · 5h58:45→6h00:04
**3 tentativas de login × 4 retries = 12 conexões, todas timeout** · **6h00:04 o robô
desiste** (`status=erro`, 0/6) usando só **118s dos 600s** · **6h02:21 o site VOLTA**
("Sessao ativa — menu carregado com sucesso", registrado por outra parte do próprio
sistema que seguiu tentando).

**A queda do site foi o gatilho; a perda foi nossa.** `login_with_retries` tinha
`attempts=3` e sua exceção **matava a rodada inteira** — toda a insistência de
`run_batch_events` (re-admissão de datas, priorizar vaga comprovada, insistir até o fim
da janela) **nunca chegou a rodar**. Era o bug mais caro do projeto: anulava as outras
melhorias. Depois sobrou só RESERVA nas 6 datas; nenhuma titular.

**Correção (05/11):** no robô agendado o login virou
`recover_until_ready(client, "Login via robo agendado", janela_login)`, que insiste até
sobrar apenas o tempo reservado para marcar. `janela_login = window - reserva - decorrido`
(env `SCHEDULED_LOGIN_RESERVE_SECONDS`, 120s). A marcação passou a receber **o que sobrou**
da janela (`window - decorrido`), não 600s novos — senão a rodada estouraria o tempo total
e o aviso das 6h09 leria log incompleto. E `recovery_window_seconds` do lote saiu de **0**
(uma tentativa única) para 60s (env `SCHEDULED_RECOVERY_WINDOW_SECONDS`).
Simulado com o relógio real daquela quinta: antes morria em 81s; agora entra em 258s
(3s após o site voltar) com **342s sobrando para marcar**. Site fora o tempo todo →
ainda falha, mas só perto do fim da janela, nunca passando dela.

### Rodada de 12/11 — 2 titular marcadas, 2 perdidas no "Ação não permitida"
Marcou **MOTO PATRULHA 19/11 13h (6h00:01)** e **RAS SÃO FIDÉLIS 21/11 22h (6h00:08)**,
ambas com `[auditoria] OK`. A insistência no login (correção de 05/11) rodou de verdade:
sessão inválida às 5h58, login às 5h59, 518s de 600s sobrando. Site instável: 106 telas
vazias, 35 erros de rede, 0 Gemini.
**Perdas:** MOTO PATRULHA 20/11 e 18/11 (1 posto cada). O site respondeu `alert('Ação não
permitida')` ao clique (resposta em ~30ms, contra 300–900ms nos aceitos); **a página
devolvida AINDA trazia a vaga**, mas o robô voltava ao menu e refazia o filtro (~1s) e
nesse segundo outro voluntário levou. A RAS 21/11 (2 postos) foi recusada 2x e aceita na 3ª.
Não é mudança do site (o alerta já aparecia em semanas anteriores). **Causa da recusa não
provada:** 3 das 5 recusas tinham captcha com confiança 0,54–0,61 (no filtro, conf <0,70
só foi aceito 24% das vezes; ≥0,99 = 100%), mas 2 tinham 0,97–0,98.
O diagnóstico dizia "vaga sumiu" por bug meu: comparava o rótulo com o HTML cru.

**Mudanças de 12/11 (`choose_target_event`):**
1. **Repete o clique na mesma tela** (`CLICK_SAME_PAGE_ATTEMPTS`, 4): se a página da
   recusa ainda traz a vaga (mesmo nome/hora/tipo e mesma data), clica de novo ali, sem
   menu nem filtro. Log: `Site recusou o clique, mas a vaga CONTINUA na tela`.
2. **Troca captcha inseguro antes de clicar** (`_prepare_click`): conf do OCR <
   `CLICK_CAPTCHA_MIN_CONF` (0.90) → "Gerar Nova Imagem", até `CLICK_CAPTCHA_MAX_REFRESH`
   (2). Se a troca fizer a vaga sumir da tela, desliga-se sozinho na rodada
   (`_captcha_refresh_broken`). No dry-run, `[teste-captcha]` loga se a troca preserva a lista.
3. **Captcha do clique vai pro dataset** com `context` = `clique-recusado`/`clique-aceito`
   e `conf` (campos novos em `captcha_dataset`). Diagnóstico corrigido (compara com o texto).
Testes: `tests/test_clique_recusado.py`. Os testes de data morta ganharam
`BATCH_DEAD_ANCHOR_6H=0` (falhavam quando rodados antes das 6h de Brasília).

### Rodada de 19/11 — 4 titular marcadas; descoberta: UMA marcação por login
Marcou MOTO PATRULHA **24/11 (6h00:01), 25/11 (6h00:07), 28/11 (6h00:19)** e RAS
**26/11 22h (6h00:12)**, todas `[auditoria] OK`. 23/11 sem vaga titular; 29/11 apareceu às
6h00:20, levou 8 recusas e depois só tela vazia (277 telas vazias, 57 erros de rede no total).

**Conferência do captcha (pedido do dono): NÃO é o captcha.** 32 cliques recusados, 27 com
conf 0,99–1,00; olhei 7 das 9 imagens distintas (CCDDB5 claramente certo, 5 batem, só a de
0,58 duvidosa).
**Causa real: o site aceita UMA marcação por login.** Em 12/11 + 19/11: 6 aceitos, todos o
1º clique após um login; 37 recusados (`Ação não permitida`), todos em sessão que já tinha
marcado. O robô gastava ~5s em 8 recusas até a tentativa 3 (Regra 2 = relogin), aí entrava.
Repetir o clique na mesma tela (mudança de 12/11) não ajuda nesse caso — além disso a
página da recusa devolve o MESMO captcha (as 4 repetições usaram a mesma resposta).

**Correção (19/11):** `ProeisHTTP.needs_fresh_login` vira True ao confirmar uma marcação
e ao receber `Ação não permitida`; `run_one_batch_event` refaz o login ANTES da tentativa
seguinte (~0,5s). `Ação não permitida` não repete mais na mesma tela nem consulta a lista
de marcados; outras recusas seguem repetindo. Teste: `tests/test_uma_marcacao_por_login.py`
(4 vagas = 4 cliques, 0 recusas, 3 logins). **Conferir na quinta 26/11** se as recusas
sumiram e em quantos segundos saíram as marcações.

### Rodada de 03/12 — regra nova do site: 15 SEGUNDOS entre inscrições
Robô das 6h: marcou **MOTO PATRULHA 09/12 titular (6h00:08)**; 10/12 e 11/12 apareceram e
levaram 5 recusas em 7s (com relogin antes de cada clique); depois o site travou (login de
60s), a rodada passou de window+120s e **o log não foi gravado** (reconstruído pelo Cloud
Logging). Rodada manual do dono às 7h18 (reserva): 12/12 e 13/12, a segunda só 25s depois.
**O site passou a responder `Aguarde 15 segundos para realizar nova inscrição.`** (junto do
`Ação não permitida`; a mensagem não existia em 12/11 nem 19/11). **A conclusão de 19/11
("uma marcação por login") estava errada/ficou obsoleta: o que conta é o tempo.** Recusas
não reiniciam o prazo (aceito 13,6s após a última recusa).
**Correção (03/12):** `ProeisHTTP.cooldown_until` armado ao confirmar (env
`MARK_COOLDOWN_SECONDS`, 15.5); `run_one_batch_event` espera quase tudo antes de abrir a
tela (`MARK_COOLDOWN_PREP_SECONDS`, 1.2) e `choose_target_event` espera o resto colado no
clique; mensagem "Aguarde..." sem prazo conhecido → espaça 3s (`MARK_COOLDOWN_RETRY_SECONDS`).
O relogin após marcar foi mantido (custa 0,3s dentro da espera). Handler do robô agendado
segura a requisição por `window+420s`. Teste: `tests/test_espera_15s.py`.
**Teste real autorizado pelo dono (03/12 10h36):** 2 reservas marcadas, 0 recusas —
MOTO PATRULHA 05/12 às 10h36:17,7 e RAS SÃO FIDÉLIS 08/12 às 10h36:33,6 (15,9s depois).
**Teste "mesma sessão" pedido pelo dono (03/12 11h14):** sem login novo e sem espera
(`run-batch-fast` com `relogin_apos_marcar=false`, `cooldown_segundos=0`): MOTO PATRULHA
06/12 marcada às 11h14:52,7; a 2ª (RAS VOLUNTÁRIO 8 BPM RR 10/12 14h) levou **16 recusas**
(0,7s … 19,5s, inclusive 15,1/15,7/16,8/18,7/19,5s) e só entrou aos **20,5s**. Manter a
sessão NÃO dribla o intervalo e saiu pior que esperar 15,5s com login novo (15,9s, 0
recusas). Uma amostra de cada; o padrão do robô (espera + relogin) foi mantido.
**Varredura na espera (pedido do dono, 03/12; testar na quinta 10/12):**
`scan_pending_during_cooldown()` usa os 15s para consultar (só leitura) as datas dos
eventos pendentes e loga `[varredura] ... TEM VAGA (N posto(s))` / `sem vaga agora`;
`run_batch_events` leva o próximo clique para uma data onde a vaga foi vista (com vaga →
não conferidas → sem vaga), mantendo a ordem de data dentro de cada grupo. Para com 3s de
folga (`MARK_COOLDOWN_SCAN_MARGIN`); desliga com `MARK_COOLDOWN_SCAN=0`. **Não** ordena por
escassez de postos (o dono pediu só a varredura). Teste: `tests/test_varredura_na_espera.py`.
**Na quinta 10/12 conferir:** linhas `[varredura]` e `[intervalo]`, recusas, e em quantos
segundos saiu cada marcação.
📌 **DECISÃO DO DONO (03/12, depois dos testes): RETIRAR a espera de 15s — "quero que
seja igual antigamente".** Padrão agora: `MARK_COOLDOWN_SECONDS=0` e
`MARK_COOLDOWN_RETRY_SECONDS=0` → o robô clica direto na próxima vaga e insiste até o site
aceitar; sem espera, a varredura não roda. O login novo após cada marcação foi mantido.
A espera + varredura continuam no código como opção (`MARK_COOLDOWN_SECONDS=15.5`), mas
**não religar sem o dono pedir**. Teste: `tests/test_sem_espera.py`. Eu avisei que nos
testes de hoje o modo sem espera saiu pior (20,5s e 16 recusas vs 15,9s e 0); ele manteve.
Consequência: só a 1ª vaga sai no 1º segundo; a ordem dos eventos passou a importar
(hoje é ordem de data). **Pendente:** dono decidir critério de prioridade.

### Site travado (03/12) — "não perder a vez com o site travado" (implementado 03/12)
Depois de marcar 09/12 às 6h00:08, o site parou de responder às 6h00:23 e só respondeu
~15s (6h03:45–6h04:02) até as 6h10. Nesse tempo o robô trabalhou **só 4 eventos**: cada um
custava menu×4 (26s) + menu×4 de novo (26s) + uma "recuperação de 60s" que durava ~145s
(menu×4 + 3 logins × 4 tentativas). **O site estava mudo de verdade — nada garante que
teria marcado mais naquele dia**; o que mudou foi o desperdício do nosso lado:
1. Pausa entre tentativas HTTP 2s → 0,5s (`PROEIS_HTTP_RETRY_PAUSE`). Timeouts mantidos
   (connect 5s, leitura 12s): respostas boas às 6h chegam a levar 9s.
2. O menu não é mais aberto 3× seguidas (login → `reset_navigation_state` → navegação):
   o menu recém-carregado é reaproveitado. Menu mudo na limpeza de estado sobe o erro na
   hora em vez de "continuar mesmo assim" e repetir as 4 tentativas.
3. `recover_until_ready` virou **sondagem**: 1 tentativa curta no menu por vez
   (`request(..., _attempts=1)`, pausa `RECOVER_PROBE_PAUSE` 0,5s), **sem refazer login
   enquanto o site não responde** (`site_nao_respondeu()`: timeout/queda ≠ sessão expirada)
   e respeitando a janela. Quando o site volta: sessão válida → segue direto; tela de
   senha → 1 login. Erro HTTP (500) segue o caminho antigo (tenta login).
Log: linhas `[site-travado] PROEIS nao responde` / `voltou a responder apos Ns` (linhas-chave).
Teste: `tests/test_site_travado.py`. **Na quinta 10/12 conferir** essas linhas e quantos
eventos o robô conseguiu trabalhar se o site travar de novo.

### Rodada de 10/12 — 0 marcadas (site sem conexão 5h55–6h06) e rodada até as 7h (16/12)
10/12: site saudável às 5h52, **connect timeout das 5h55 até o robô desistir às 6h06** (86
sondagens). Não se sabe quando voltou (ninguém tentou entre 6h06 e 8h12). 3ª quinta com a
conexão morrendo ~5h55 — sobrecarga geral ou bloqueio do IP do Cloud Run, **não provado**.
Testes de 11/12 (reservas, autorizados): com relogin, 11 recusas e aceite aos 15,6s — a regra
dos 15s é do SITE. **Marcar numa data faz o site esconder as outras vagas daquela data**
(lista volta vazia): reserva de teste bloqueia titular do mesmo dia.
📌 **Pedido do dono (16/12): robô insistindo até as 7h.** Implementado:
- `SCHEDULED_BATCH_WINDOW` padrão 600 → **3720s** (5h58 → 7h00). Início segue 5h58 (precisa
  estar logado às 6h00:00).
- `run_batch_events(..., persist_until_deadline=True)` no robô agendado: datas cortadas
  voltam SEMPRE (sem teto de 3), com pausa `BATCH_PERSIST_PAUSE_SECONDS` (5s) entre as voltas.
  Sem isso a fila esvaziava ~6h05 e a rodada acabava.
- Cloud Run corta requisição em 1800s e só dá CPU com requisição aberta: cada chamada segura
  no máx. `SCHEDULED_HOLD_SECONDS` (1500) e devolve `em-andamento`; jobs novos do Scheduler
  **`proeis-robo-quinta-attach-6h20` e `-6h42`** chamam `/api/run-scheduled?attach=1`, que só
  se pendura na rodada em andamento (nunca inicia outra; sem rodada → `nada-rodando`).
Teste: `tests/test_rodada_ate_7h.py`. **Conferir na 1ª quinta:** se o log foi gravado às ~7h
e se as chamadas attach responderam (Cloud Logging).

### Rodada de 17/12 — 2 titular (1ª rodada de 1h) e correção da volta das datas (23/12)
Marcou **MOTO PATRULHA 21/12 13h (6h00:09)** e **RAS SÃO FIDÉLIS 25/12 6h (6h04:39)**, esta
logo após o site voltar de 46s fora. Rodou até 7h00:19, log gravado, attach 6h20/6h42 OK.
Site caiu e voltou 12 vezes; 6 recusas "Aguarde 15 segundos" após a 1ª vaga.
**Falha:** 22, 26 e 27/12 foram cortadas ~6h05 e nunca voltaram (0 `Re-admitindo`): a volta
só disparava com fila vazia/travada em tela vazia, e a fila ficou ocupada com 23 e 24/12
(297 tentativas cada). **Correção (23/12):** na rodada longa as datas cortadas voltam por
tempo, a cada `BATCH_PERSIST_READMIT_SECONDS` (90s), com a fila ocupada ou não.
Em 23/12 a lista oficial de marcados estava VAZIA (a 25/12 titular sumiu) — causa não
apurada (dono apagou? lista só mostra o que o site quer?). Mesmo padrão de 04–06/12.

### ⚠️ 30/12 — `/api/run-batch-fast` NÃO tem modo ensaio; como CANCELAR inscrição
- **`/api/run-batch-fast` ignora `dry_run`** (chama `run_batch_events(dry_run=False)`). Em 30/12
  um "ensaio" por ali marcou de verdade uma RESERVA (MOTO PATRULHA 30/12 13h). **Ensaio só
  existe em `/api/run-scheduled?dry=1`.** Nunca usar run-batch-fast para testar sem autorização
  de marcar.
- **Cancelar inscrição (mapeado e usado em 30/12, a pedido do dono):** menu → postback
  `btnEscala` (`FrmVoluntarioInscricoesConsultar.aspx`) → `btnConsultar` com `ddlConvenio=54`
  + `txtDtEvento=dd/mm/aaaa` (carrega `ddlEvento`) → `btnConsultar` de novo com `ddlEvento=<id>`
  → grade `grdInscricoes`, postback `Delete$<linha>` → `FrmVoluntarioInscricaoDetalhes.aspx`
  (confere convênio/evento/data) → enviar `txtJustificativa` + `btnExcluir.x/.y` →
  `alert('Exclusão de inscrição realizada com sucesso !')`. Sem captcha.
- `/api/diag-nav` (POST, header `X-Scheduler-Secret`): executa passos get/postback/submit numa
  sessão e devolve resumo das páginas. Ferramenta de mapeamento; **só apagar/alterar algo no
  site com pedido explícito do dono.**
- Senha do PROEIS trocada pelo dono em 30/12 → env `PROEIS_PASSWORD` do Cloud Run atualizada.
- Evento com `hora_evento` em branco casa a vaga só pelo nome (qualquer horário).

### Tela "Cancelar" no app (30/12, pedido do dono)
Menu **Cancelar** (`renderCancelarPage` em `web/app.js`): lista as inscrições marcadas, botão
"Cancelar inscrição" em cada uma, justificativa pré-preenchida `Inscricao realizada por engano.`
(editável), com confirmação. Backend: `POST /api/cancelar-inscricao` →
`ProeisHTTP.cancel_inscricao(convenio, evento, data_hora, justificativa)`. Só apaga se achar
**exatamente 1** linha com mesmo evento + data/hora e a tela de confirmação conferir; recusa
se o robô estiver rodando; grava log `kind=cancelar`. Teste: `tests/test_cancelar_inscricao.py`.

### Rodada de 31/12 — 1 titular; dono RELIGOU a espera+varredura (01/01)
Marcou **RAS SÃO FIDÉLIS 07/01 14h (6h00:07)**. Logo depois achou DUAS titular em 08/01
(MOTO 13h e RAS 14h) ainda na tela e **perdeu as duas**: com `MARK_COOLDOWN_SECONDS=0` o robô
clicou 6x em 5s, tomou "Aguarde 15 segundos" em todas e **saiu às 6h00:15 — 7s antes de a trava
liberar** (6h00:22); quando voltou (6h01:48) já tinham levado. A vaga estava na tela nas 6
recusas (`[diagnostico] a vaga alvo AINDA aparece`). As datas 04–06/01 só foram alcançadas
~6h02 (fila começou em 07/01 às 6h00); 09–10/01 sem titular; resto da hora: 643 telas vazias.
📌 **DECISÃO DO DONO (01/01): RELIGAR a espera de 15s + varredura** — o dono quer pegar as vagas
seguintes que hoje se perdem na trava (apontou que uma automação concorrente marca várias).
Reverte a decisão de 03/12. Feito **só por env no Cloud Run** (sem deploy; código já existia):
`MARK_COOLDOWN_SECONDS=15.5`, `MARK_COOLDOWN_RETRY_SECONDS=3`, `MARK_COOLDOWN_SCAN=1` (rev 00185).
Efeito: a 1ª vaga continua saindo no 1º segundo; a 2ª+ passa a sair ~15–16s depois, SEM recusas,
e a espera vira varredura (`[varredura]`) que leva o próximo clique a uma data com vaga.
Nos testes reais de 03/12 a espera deu 15,9s e 0 recusas vs 20,5s e 16 recusas sem espera.
**Conferir na 1ª quinta:** linhas `[varredura]`/`[intervalo]`, nº de recusas e o intervalo entre
marcações. **Não logar em sistema concorrente (conta de terceiros) — recusado; sem navegador na
sessão de nuvem de qualquer forma.**

### Melhorias de 01/01 (pedido do dono, após análise do concorrente) — 3 implementadas
Baseadas no documento de comparação com o sistema concorrente (ele NÃO prova vantagem:
marcou 2/4; os horários "6h00:03/6h00:12" eram da listagem, não da confirmação). As 3:
1. **Tolerância de horário** (`HORA_TOLERANCIA_MIN`, código default 0, **produção=15**):
   `event_matches`/`event_match_score` casam a hora pedida com uma vaga de horário próximo
   quando não há a exata (igual ao ±10 min do concorrente). SEMPRE prefere a exata; pontua
   menos quanto mais longe; fora da folga não casa. Teste: `tests/test_tolerancia_horario.py`.
2. **Virada das 6h reinicia a fila na ordem cadastrada** (`run_batch_events`, env `BATCH_RESCAN_6H`):
   antes só limpava o cache; agora, no 1º instante após 6h00, reconstrói `fila` como
   `enumerate(events,1)` dos não-confirmados (04/01, 05/01, …) e limpa `dropped`/`dead_rounds`.
   Em 31/12 a fila estava no evento 12 às 6h00 e 04–06/01 só foram tentadas às 6h02.
   Teste: `tests/test_virada_6h_ordem.py`.
3. **Relogin após cada marcação REMOVIDO** (`RELOGIN_AFTER_MARK`, produção=0): a conclusão
   "uma marcação por login" era obsoleta (o que conta é o tempo/15s). O relogin virou resíduo;
   desligado. A sessão segue válida após marcar (auditoria/menu funcionam na mesma sessão).
Tudo em produção **por env no Cloud Run** (rev 00186+): `HORA_TOLERANCIA_MIN=15`,
`RELOGIN_AFTER_MARK=0` (cooldown 15.5 + varredura de 00185 mantidos).
**Conferir na 1ª quinta:** 04/01 tentada às 6h00 (não 6h02); vagas casadas por horário próximo;
sem logins extras entre marcações; intervalo entre vagas ~15s sem recusas.
📌 Recusado logar em sistema concorrente (conta de terceiros). Branch de deploy =
`claude/cloud-logs-access-12zrvi` (o `main` está velho — por isso uma análise externa viu
"GitHub não bate com produção").

## ⚠️ Robô agendado IGNORA evento sem data — agora com AVISO (corrigido 03/11)
`_scheduled_run_requests()` (api/index.py) expande `data_evento` por vírgula; **evento
com data em branco gera ZERO sub-eventos e some da rodada**. No botão **Executar** do
app é diferente: lá em branco funciona (varre e acha a primeira data). O dono decidiu
**não** fazer o robô agendado varrer — só avisar.

Em 03/11 os **7 eventos estavam sem data** (limpos em 31/10 19h17): a rodada de 05/11
ia marcar ZERO devolvendo `ok: true` com status `sem-eventos`, **sem nem fazer login**.
E pior: aquele caminho saía **sem gravar log**, então o aviso das 6h09 lia o
`operation_logs` e achava o log da **semana anterior** — podia reportar o sucesso
passado como se fosse o de hoje.

Agora `_scheduled_run_requests()` devolve `(reqs, ignorados)` e o robô:
- loga `[AVISO] - '<nome>' hora=<h>: SEM DATA cadastrada ...` para cada evento fora;
- loga também quando **todas as datas do evento já passaram**;
- grava log próprio no caminho `sem-eventos` (status `sem-eventos`), para o aviso das
  6h09 nunca mais ler a semana anterior;
- carrega os avisos para `result["message"]`, que é o que a notificação lê;
- `[AVISO]` entrou no `_LOG_KEY_PATTERN` (nunca é cortado do log).

**Mesmo assim: sempre conferir se todo evento tem data antes da quinta.**

## 🔁 Rotina semanal (o lote vira toda quinta às 6h)
Cada quinta abre **segunda a domingo da semana seguinte**. Histórico: 29/10 → 02–08/11;
05/11 → 09–15/11. **Antes de cada quinta, trocar as datas dos eventos para o lote novo** —
datas do lote velho fazem o robô rodar 28 sub-eventos em dias que não têm mais nada.

## 💰 Custo: a ABA ABERTA era o maior gasto (corrigido 03/11)
`startSessionKeepAlive()` (web/app.js) pingava o servidor **de 45 em 45 segundos para
sempre**. Com o app esquecido aberto numa aba, isso dava **~1.500 requisições/dia** em
`/api/session-status` (medido: 293 de 300 entradas do log de requisições vinham de um
único PC Windows), mantendo a instância do Cloud Run acordada 24h/dia — **~R$29/mês**,
num projeto cujo robô sozinho custa **~R$2,40/mês**. Era o mesmo efeito do "sempre
ligado" que cortamos em 15/10, recriado pelo navegador.
Agora o tique é ignorado quando `document.hidden`, e ao voltar para a aba atualiza na
hora. Os listeners passaram a ser registrados uma única vez (antes cada chamada da
função empilhava um novo). A sessão do PROEIS antes das 6h continua garantida pelos
aquecimentos do Scheduler (5h47/52/55) — **não** por esta aba.

### Como medir custo sem API de fatura
O Google **não expõe fatura/custo em API** (todos os endpoints de `invoices`/`costs` dão
404; não há métrica de custo no Monitoring). O único caminho programático é o export pro
BigQuery (dataset `billing_export` já criado; falta o dono ligar no painel). Enquanto
isso, medir assim:
- consumo: Monitoring `run.googleapis.com/container/cpu/allocation_time` e
  `.../memory/allocation_time` (somar com `ALIGN_SUM` + `REDUCE_SUM`);
- preços em BRL: `cloudbilling.googleapis.com/v1/services/<id>/skus?currencyCode=BRL`
  (Cloud Run = `152E-C115-5142`; SKUs *Services CPU/Memory Tier 2 (Request-based)*:
  **R$0,000199279/vCPU-s** e **R$0,000020758/GiB-s** em southamerica-east1);
- quem está chamando: Cloud Logging, `httpRequest.requestUrl` + `userAgent` + `remoteIp`.
Fatura em aberto/atraso: não há API. Sinal confiável de atraso é o Google **desligar** o
faturamento (foi o que houve em 08/10: APIs 403, app 503, rodada da quinta perdida).

## Testes (rodar antes de qualquer deploy)
- `python3 tests/test_vaga_viva.py` — vaga comprovada não vira "data morta" e insiste mais.
- `python3 tests/test_diagnostico_recusa.py` — os 3 cenários de recusa ficam distinguíveis no log.
- `python3 tests/test_tela_vazia.py` — tela vazia do site não vira "data morta".
- `python3 tests/test_log_recorte.py` — log de 24k linhas mantém as marcações das 6h.
- `python3 tests/test_data_errada.py` — não clica em tela de data errada; auditoria pega a divergência.
- `python3 tests/test_readmissao_datas.py` — data cortada volta pra fila e pega vaga publicada atrasado.
- `python3 tests/test_evento_sem_data.py` — evento sem data (ou com datas vencidas) gera AVISO, não silêncio.
- `node tests/test_aba_escondida.js` — aba em segundo plano para de pingar o servidor (Playwright, já instalado).
- `python3 tests/test_login_insiste.py` — login insiste até o site voltar em vez de matar a rodada.
- `python3 tests/test_clique_recusado.py` — clique recusado repete na mesma tela; captcha inseguro é trocado; imagem fica guardada.
- `python3 tests/test_uma_marcacao_por_login.py` — reloga após cada marcação; "Ação não permitida" não vira 8 cliques perdidos.
- `python3 tests/test_espera_15s.py` — espera os 15s do site entre inscrições, sem cliques recusados.
- `python3 tests/test_varredura_na_espera.py` — a espera de 15s vira varredura; o próximo clique vai para data com vaga.
- `python3 tests/test_sem_espera.py` — padrão atual: sem esperar 15s entre marcações (decisão do dono).
- `python3 tests/test_site_travado.py` — site mudo vira sondagem curta, sem login à toa e sem estourar a janela.
- `python3 tests/test_rodada_ate_7h.py` — rodada de 1h não encerra cedo e pega vaga publicada 40 min depois.
- `python3 tests/test_cancelar_inscricao.py` — cancelamento só apaga exatamente a inscrição pedida.
- `python3 tests/test_tolerancia_horario.py` — tolerância de horário casa vaga próxima; prefere a exata.
- `python3 tests/test_virada_6h_ordem.py` — às 6h00 a fila reinicia na ordem cadastrada.
- Dependências não vêm no container:
  `python3 -m pip install -q --break-system-packages beautifulsoup4 requests fastapi pydantic google-cloud-firestore`
  (os 3 primeiros testes só precisam de `beautifulsoup4 requests`; `test_log_recorte` importa `api.index`).

## Como o usuário volta a este projeto
Este repo + ambiente é o "projeto CPROEIS". Basta abrir uma sessão nova neste
repositório no Claude Code — este CLAUDE.md carrega sozinho e eu já sei tudo.
