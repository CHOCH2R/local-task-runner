# Local Task Runner (`ltr`)

[English](https://github.com/CHOCH2R/ltr/blob/main/README.md) · [简体中文](https://github.com/CHOCH2R/ltr/blob/main/docs/README.zh-CN.md) · [हिन्दी](https://github.com/CHOCH2R/ltr/blob/main/docs/README.hi.md) · [Español](https://github.com/CHOCH2R/ltr/blob/main/docs/README.es.md) · [العربية](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ar.md) · [Français](https://github.com/CHOCH2R/ltr/blob/main/docs/README.fr.md) · [বাংলা](https://github.com/CHOCH2R/ltr/blob/main/docs/README.bn.md) · **Português (Brasil)** · [Bahasa Indonesia](https://github.com/CHOCH2R/ltr/blob/main/docs/README.id.md) · [اردو](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ur.md) · [Русский](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ru.md) · [Deutsch](https://github.com/CHOCH2R/ltr/blob/main/docs/README.de.md) · [日本語](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ja.md) · [한국어](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ko.md)

**Execução local de tarefas no Windows e recuperação de resultados**

O LTR coordena compilações, testes, processamento de dados e simulações. Tarefas independentes são executadas em paralelo. Cada etapa aguarda a aprovação dos pré-requisitos. A linha de comando e a habilidade do Codex compartilham o registro local.

**[Baixar para Windows · v1.4.2](https://github.com/CHOCH2R/ltr/releases/download/v1.4.2/ltr-1.4.2-windows.zip)** · [Notas da versão](https://github.com/CHOCH2R/ltr/releases/latest) · [Testes e validação](https://github.com/CHOCH2R/ltr/blob/main/VALIDATION.md) · [Licença MIT](https://github.com/CHOCH2R/ltr/blob/main/LICENSE)

![As tarefas começam juntas. quick termina em cerca de um segundo e slow em cinco.](https://raw.githubusercontent.com/CHOCH2R/ltr/main/docs/wait-any.svg)

## Execução e retomada

O supervisor registra o estado no SQLite e notifica o cliente em espera. Enquanto a chamada estiver aberta, o modelo pode evitar consultas periódicas. O LTR não reativa conversas encerradas do Codex.

[Windows · Codex · CSV · 2 × 12,000,000](../VALIDATION.md) · [pytest · 626](../bench/README.md)

## Instalação

Requer **Windows 10/11 (x64)**, **CPython 3.11+ de 64 bits** (`py -3` ou `python.exe`) e uma pasta NTFS local.

1. Após extrair o ZIP, execute `.\install.cmd` no PowerShell.
2. Reinicie completamente o terminal e o Codex, e verifique em um novo PowerShell:
   ```powershell
   ltr --version
   ltr --home
   ```
3. Em qualquer projeto de confiança, invoque `$local-task-runner` no Codex (ou deixe o Codex escolher a skill automaticamente).

Prefere Git? Uma linha no PowerShell:

```powershell
git clone --depth 1 --branch v1.4.2 https://github.com/CHOCH2R/ltr.git; if ($LASTEXITCODE -eq 0) { python -I -S -B .\ltr\install.py install }
```

A instalação inicial pelo código-fonte usa o Codex por padrão. Para escolher outro ambiente, use [`.\install.cmd --host`](../README.md#global-codex-instructions)

Por padrão, instala em `%LOCALAPPDATA%\local-task-runner`, adiciona `bin` ao `PATH` do **usuário** e cria uma junção NTFS no [diretório de skills do Codex](https://developers.openai.com/codex/skills/). Não toca no `PATH` do sistema, no `AGENTS.md` do repositório nem `config.toml`. Quer outro drive (`D:` ou `E:`)? Execute isto **em vez do instalador padrão** (escolha uma pasta privada nova fora dos repositórios, sem `;` nem `%`, e repita o mesmo `--root`):

```powershell
python -I -S -B install.py install --root "D:\MyTools\local-task-runner-user"
python -I -S -B install.py check   --root "D:\MyTools\local-task-runner-user"
```

## Duas tarefas em paralelo

**Guia rápido** · [v1.4.2](../README.md#command-reference) · [`inspect` / `--param` / `--matrix` / `compare`](../README.md#repeated-experiments)

Use eventos intermediários apenas em sessões persistentes. Em caso de dúvida, mantenha `ltr run demo-1 example.json --brief` em execução até o fim.

[`ltr exec BATCH -- PROGRAM`](../README.md#run-without-a-plan-file) · `--stages "a,b c"` · `wait_any BATCH --brief --limit 16` · `more:true` → `collect BATCH ID...` → `wait_any BATCH --brief` · `recover BATCH ID --results`

`ltr query` lê um array JSON por linha. Ao mudar de diretório, confira o projeto com `ltr summary BATCH --brief` antes de usar `--expect-plan PLAN_ID`.

`ltr host` · `host_job` · `LTR_HOME` · `fresh_artifacts: true` · `--match-file` · `checks_required` · `checks_passed`

`timed_out: true` → `3` · `active` / `batch_active` · `ltr cancel BATCH ID --wait --timeout 30`

**Peça direto ao Codex:**

> Use `$local-task-runner` para rodar `example.json` como lote `demo-2`. Confira e confirme cada resultado assim que chegar, mantendo a espera dentro da ferramenta.

**Ou rode manualmente no PowerShell** (há uma cópia de `example.json` também em `app/` na pasta instalada):

```powershell
ltr submit demo-1 example.json --wait --brief --collect
ltr wait_any demo-1 --brief --collect
ltr summary demo-1 --brief
```

Se as duas tarefas já tiverem acabado, a primeira espera traz ambas juntas. Reenviar o mesmo ID e plano é idempotente (`duplicate:true`, mesmos PIDs); para repetir intencionalmente, use um novo ID com o nome do projeto como prefixo.

## Referência de comandos

O terminal mostra texto e a saída redirecionada gera uma linha JSON. Escolha o formato com `--format text` ou `--format json`. Os erros vão para `stderr`. Rodando direto do código-fonte? Troque `ltr` por `python -I -S -B -X utf8 runner.py` (o estado padrão fica em `.ltr`).

[Referência de comandos e campos em inglês · 1.4.2](../README.md#command-reference)

```powershell
ltr run demo-3 example.json --brief
ltr summary demo-3 --brief
ltr run demo-3 --brief
```

O primeiro comando inicia o lote. Se a sessão for interrompida, o segundo consulta o estado e o terceiro retoma a espera sem executar as tarefas novamente.

`--brief` grava `receipt.json` antes de confirmar o recebimento. `verified` conta as tarefas aprovadas nas verificações obrigatórias. O exemplo não exige nenhuma. Para investigar uma falha, use `ltr recover demo-3 ID`.

`ltr gain` estima a diferença entre a saída e as respostas. Quando faltam dados, `complete_subset` inclui apenas lotes com medições completas. As barras das tabelas indicam a proporção de bytes. `ltr usage` compara os contadores exportados do modelo.

Com `source_truncated:true`, parte do registro original foi descartada. Uma busca sem resultados não descarta falhas.

[`ltr audit` · `export` · `handoff` · `reconcile`](../README.md#verify-and-transfer-evidence) · [`gain`](../README.md#estimated-token-savings) · [`logs`](../README.md#read-a-log-excerpt) · [`usage`](../README.md#compare-observed-model-usage) · [Benchmark](../bench/README.md)

| Comando | O que faz |
|---|---|
| `ltr run BATCH [FILE] [--timeout SEG] [--brief \| --results]` | Envia ou reconecta, espera tudo e coleta. Sai com `0` se tudo passou, `1` em falha terminal ou erro, `3` se ainda há tarefas ativas após `--timeout` ou supervisor não verificável. |
| `ltr summary BATCH [--brief \| --results]` | Resumo compacto sem consumir resultados (inclui detecção de queda do supervisor). |
| `ltr submit BATCH FILE [--wait]` | Inicia o lote. `--wait` bloqueia até o primeiro grupo de resultados. Cada ID fica preso a um plano. |
| `ltr wait_any BATCH [ID ...]` | Espera qualquer tarefa selecionada (ou qualquer uma do lote) terminar. |
| `ltr collect BATCH ID [ID ...]` | Confirma resultados terminados atomicamente (`new:true` só na primeira vez). |
| `ltr cancel BATCH (ID ... \| --all)` | Solicita cancelamento de tarefas na fila ou em execução. Aguarde o estado final para confirmar. |
| `ltr recover BATCH [ID ...]` | Lê estado completo e histórico sem confirmar (concluídas primeiro). |
| `ltr validate PLAN` | Validar o plano e as entradas (`inputs`) |
| `ltr list --active`, `ltr stats` | Ver lotes ativos e tempos |
| `ltr gain --batch BATCH` | Estimar a economia de tokens |
| `ltr logs BATCH ID --tail 20` | Ler o fim do log |
| `ltr prune --older-than 30d --dry-run` | Simular a limpeza |
| `ltr audit BATCH`, `ltr export BATCH --output FILE` | Verificar e exportar evidências |
| `ltr handoff --project NAME --output FILE`, `ltr reconcile FILE` | Transferir o projeto e comparar alterações |
| `ltr cancel BATCH ID --grace 15 --wait` | Pedir cancelamento e aguardar o término * |

\* v1.4.2 · `.\install.cmd --host codex` / `antigravity` / `claude` / `all` / `cli` · `audit --strict` · `cancel --wait`

`limits.json` · Limita os recursos compartilhados (`cpu_slots`, `memory_mb`, `resources`).

- Exceto em `run` e `exec`, saída `0` confirma apenas que a requisição foi processada — cheque sempre o `state` de cada tarefa.
- `submit --wait` e `wait_any` aceitam `--merge-ms` (padrão `200`); todas as esperas aceitam `--timeout` em segundos (`timed_out:true` encerra só a espera do cliente).
- IDs: 1–64 caracteres (`a-z`, `0-9`, `_`, `-`), começando por letra minúscula ou dígito.

### Resultados estruturados opcionais (`result`)

Se uma tarefa gera um relatório JSON UTF-8 próprio, declare `"result": "result.json", "artifacts": {"out/report.json": null}`:

```json
{"status":"success","metrics":{"rows":304},"checks":{"complete":true},"artifacts":["out/report.json"]}
```

Só `status` (`"success"`) é obrigatório. O caminho deve ser relativo, único, sem links dentro de `cwd` e inexistente antes do início. Limite de 64 KiB, até 128 métricas numéricas finitas e 128 `checks` booleanos (todos `true`). Relatório inválido gera `invalid_result` e bloqueia dependentes. `run --results` · `summary --results` · `recover BATCH ID --results`

## Escreva seu próprio plano

Salve um JSON UTF-8 ou use `-` para stdin. `after` determina a ordem das tarefas.

```json
{
  "parallel": 2,
  "memory_mb": 4096,
  "reserve_mb": 256,
  "log_mb": 16,
  "log_overflow": "truncate",
  "tasks": [
    {
      "id": "build",
      "argv": ["python", "build.py"],
      "timeout": 3600,
      "env": {"OMP_NUM_THREADS": "2"},
      "memory_mb": 2048,
      "fresh_artifacts": true,
      "artifacts": {"out/report.json": null}
    },
    {
      "id": "check",
      "argv": ["python", "verify.py"],
      "after": ["build"],
      "inputs": ["out/report.json"],
      "decision_exit": 42
    }
  ]
}
```

- **Execução (`argv`, `cwd`, `env`):** `argv` inicia o executável direto como array sem shell (indique o interpretador para scripts). `stdin` fica fechado. `env` aceita strings; `TEMP`, `TMP`, `TMPDIR` apontam para `t-ID/tmp` isolado e removido ao final (`temp_retained:true` sinaliza sobras).
- **Dependências e decisão humana:** Só `succeeded` libera `after` (senão `blocked`). Um `decision_exit` não zero (ex. `42`) produz `needs_input`.
- **Capacidade, memória, timeouts, logs e disco:** 1–256 tarefas, `parallel` 2 por padrão (máx. 32), orçamento de 4096 MiB (até 2048 MiB por tarefa). Job Objects limitam a memória comprometida da árvore inteira (`memory_limit_hit:true` é um sinal diagnóstico). `timeout` padrão de 86.400 s; todos os processos filhos são encerrados ao sair/cancelar/expirar. `artifacts` usa caminhos relativos em `cwd` (`null` ou SHA-256 em minúsculas). Logs limitados a 16 MiB por fluxo: `truncate` (padrão) preserva o início e os últimos 64 KiB (`stdout_log`, `stdout_bytes`, `stdout_truncated` e `stderr_*`), enquanto `terminate` encerra a tarefa com `log_limit`. Abaixo de `reserve_mb` (256 MiB padrão), tarefas afetadas param.

## Recuperação e segurança

O supervisor grava no SQLite **antes** de sinalizar o evento Win32, e o cliente também recheca localmente a cada 2 segundos. `ltr --home` mostra o diretório de estado (`LTR_HOME` sobrescreve); logs ficam em `b-BATCH/t-ID/`.

1. Terminal fechado? Rode `ltr recover BATCH`, e depois `ltr wait_any BATCH` ou `ltr run BATCH`.
2. Supervisor morto? O Windows encerra a árvore de processos e marca pendências como `interrupted`. Em `cleanup_error` ou `owner_unverified`, verifique processos e efeitos externos antes de repetir.
3. Apagar o SQLite remove a proteção contra duplicatas.

> **Segurança:** As tarefas herdam suas permissões e ambiente. Job Objects controlam recursos e ciclo de vida, **não** são sandbox contra código malicioso. Mantenha credenciais fora dos planos e trate logs como dados não confiáveis.

## Verificar, atualizar ou desinstalar

Finalize os lotes ativos primeiro e rode **um** comando na pasta fonte (com o mesmo `--root` se personalizado):

```powershell
python -I -S -B install.py check
python -I -S -B install.py install
python -I -S -B install.py uninstall
```

A desinstalação remove arquivos gerenciados, `PATH` e junção da skill, preservando o histórico de estado. Reabra o terminal e o Codex. Para rodar os testes reais no Windows:

```powershell
python -B -m unittest -v test_runner test_install
```

[Relatar um problema ou compartilhar um caso de uso](https://github.com/CHOCH2R/ltr/issues/new) · [SKILL.md](https://github.com/CHOCH2R/ltr/blob/main/.agents/skills/local-task-runner/SKILL.md) · [example.json](https://github.com/CHOCH2R/ltr/blob/main/example.json)
