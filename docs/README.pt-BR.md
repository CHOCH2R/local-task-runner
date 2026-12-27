# Local Task Runner (`ltr`)

[English](https://github.com/CHOCH2R/local-task-runner/blob/main/README.md) · [简体中文](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.zh-CN.md) · [हिन्दी](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.hi.md) · [Español](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.es.md) · [العربية](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ar.md) · [Français](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.fr.md) · [বাংলা](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.bn.md) · **Português (Brasil)** · [Bahasa Indonesia](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.id.md) · [اردو](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ur.md) · [Русский](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ru.md) · [Deutsch](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.de.md) · [日本語](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ja.md) · [한국어](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ko.md)

**Pare de deixar agentes de IA queimando tokens fazendo polling a cada poucos segundos em comandos demorados no Windows.**  
Dispare de uma vez um lote de builds, testes ou simulações, reaja assim que a primeira tarefa terminar e feche o terminal sem perder nenhum resultado. Funciona sozinho como CLI `ltr` ou integrado como skill para o OpenAI Codex.

**[Baixar para Windows · v1.3.0](https://github.com/CHOCH2R/local-task-runner/releases/download/v1.3.0/local-task-runner-1.3.0-windows.zip)** · [Notas da versão](https://github.com/CHOCH2R/local-task-runner/releases/latest) · [Testes e validação](https://github.com/CHOCH2R/local-task-runner/blob/main/VALIDATION.md) · [Licença MIT](https://github.com/CHOCH2R/local-task-runner/blob/main/LICENSE)

![As tarefas começam juntas. quick termina em cerca de um segundo e slow em cinco.](https://raw.githubusercontent.com/CHOCH2R/local-task-runner/main/docs/wait-any.svg)

## Por que isso existe

Se você roda cargas pesadas locais no Windows — compilações, síntese FPGA, matrizes de testes ou simulações — via um agente de código, dois problemas cansam rápido:

1. **O imposto do polling.** Timeouts curtos devolvem o controle ao modelo a cada poucos segundos, reenviando todo o contexto só para perguntar *"já terminou?"*.
2. **Estado frágil no terminal.** Feche a janela ou perca a sessão no meio do caminho e você fica no escuro sobre o que terminou, quais processos órfãos sobraram e se é seguro rodar de novo.

O `ltr` resolve isso com peças simples e confiáveis: **um supervisor Python leve por lote (que encerra sozinho ao terminar), Windows Job Objects para conter toda a árvore de processos e SQLite para estado persistente.** Sem daemon permanente, sem portas abertas, sem pacotes de terceiros, sem privilégios de administrador e sem chave de API.

> **Sendo direto:** Se você só quer esperar um único processo, o PowerShell puro já faz isso — na nossa [comparação local](https://github.com/CHOCH2R/local-task-runner/blob/main/VALIDATION.md), ambos rodaram os mesmos 14 testes com zero respostas faturadas do modelo durante a espera. Onde o `ltr` realmente se paga é em **DAGs de dependência, `wait_any`, recuperação em outro terminal, proteção contra reenvio duplicado e limpeza garantida da árvore de processos**. A skill mantém a espera dentro de uma única chamada de ferramenta quando o host permite, mas não consegue acordar uma conversa inativa do Codex depois que o turno termina.

## Instale em 30 segundos

Requer **Windows 10/11 (x64)**, **CPython 3.11+ de 64 bits** (`py -3` ou `python.exe`) e uma pasta NTFS local.

1. Baixe e extraia o ZIP, depois clique duas vezes em **`install.cmd`** com sua conta normal.
2. Reinicie completamente o terminal e o Codex, e verifique em um novo PowerShell:
   ```powershell
   ltr --version
   ltr --home
   ```
3. Em qualquer projeto de confiança, invoque `$local-task-runner` no Codex (ou deixe o Codex escolher a skill automaticamente).

Prefere Git? Uma linha no PowerShell:

```powershell
git clone --depth 1 --branch v1.3.0 https://github.com/CHOCH2R/local-task-runner.git; if ($LASTEXITCODE -eq 0) { python -I -S -B .\local-task-runner\install.py install }
```

O instalador do código-fonte atual atualiza automaticamente as instruções globais do Codex para o usuário. [LTR](../README.md#global-codex-instructions)

Por padrão, instala em `%LOCALAPPDATA%\local-task-runner`, adiciona `bin` ao `PATH` do **usuário** e cria uma junção NTFS no [diretório de skills do Codex](https://developers.openai.com/codex/skills/). Não toca no `PATH` do sistema, no `AGENTS.md` do repositório nem `config.toml`. Quer outro drive (`D:` ou `E:`)? Execute isto **em vez do instalador padrão** (escolha uma pasta privada nova fora dos repositórios, sem `;` nem `%`, e repita o mesmo `--root`):

```powershell
python -I -S -B install.py install --root "D:\MyTools\local-task-runner-user"
python -I -S -B install.py check   --root "D:\MyTools\local-task-runner-user"
```

## Teste em 5 segundos

No [exemplo incluído](https://github.com/CHOCH2R/local-task-runner/blob/main/example.json), `quick` (~1 s) e `slow` (~5 s) arrancam juntos. `submit --wait` devolve o controle assim que `quick` acaba enquanto `slow` segue rodando. Mesmo fechando o terminal, `ltr recover demo-1` recupera tudo.

**Peça direto ao Codex:**

> Use `$local-task-runner` para rodar `example.json` como lote `demo-2`. Confira e confirme cada resultado assim que chegar, mantendo a espera dentro da ferramenta.

**Ou rode manualmente no PowerShell** (há uma cópia de `example.json` também em `app/` na pasta instalada):

```powershell
ltr submit demo-1 example.json --wait
ltr collect demo-1 quick
ltr wait_any demo-1
ltr collect demo-1 slow
ltr recover demo-1
```

Se as duas tarefas já tiverem acabado, a primeira espera traz ambas juntas. Reenviar o mesmo ID e plano é idempotente (`duplicate:true`, mesmos PIDs); para repetir intencionalmente, use um novo ID com o nome do projeto como prefixo.

## Referência de comandos

O terminal mostra texto e a saída redirecionada gera uma linha JSON. Escolha o formato com `--format text` ou `--format json`. Os erros vão para `stderr`. Rodando direto do código-fonte? Troque `ltr` por `python -B runner.py` (o estado padrão fica em `.ltr`).

[Referência de comandos e campos em inglês · 1.3](../README.md#command-reference)

Para o fluxo ponta a ponta mais direto, `ltr run demo-3 example.json` envia o lote, espera todas as ramificações, confirma as tarefas atomicamente e imprime um único resumo. Perdeu o cliente? Rode `ltr summary demo-3` e reconecte com `ltr run demo-3` sem arquivo de plano (nunca inicia trabalho novo). Use um consumidor por lote.

| Comando | O que faz |
|---|---|
| `ltr run BATCH [FILE] [--timeout SEG] [--results]` | Envia ou reconecta, espera tudo e coleta. Sai com `0` se tudo passou, `1` em falha terminal ou erro, `3` se ainda há tarefas ativas após `--timeout` ou supervisor não verificável. |
| `ltr summary BATCH [--results]` | Resumo compacto sem consumir resultados (inclui detecção de queda do supervisor). |
| `ltr submit BATCH FILE [--wait]` | Inicia o lote. `--wait` bloqueia até o primeiro grupo de resultados. Cada ID fica preso a um plano. |
| `ltr wait_any BATCH [ID ...]` | Espera qualquer tarefa selecionada (ou qualquer uma do lote) terminar. |
| `ltr collect BATCH ID [ID ...]` | Confirma resultados terminados atomicamente (`new:true` só na primeira vez). |
| `ltr cancel BATCH (ID ... \| --all)` | Solicita cancelamento de tarefas na fila ou em execução. Aguarde o estado final para confirmar. |
| `ltr recover BATCH [ID ...]` | Lê estado completo e histórico sem confirmar (concluídas primeiro). |

- Exceto em `run`, saída `0` confirma apenas que a requisição foi processada — cheque sempre o `state` de cada tarefa.
- `submit --wait` e `wait_any` aceitam `--merge-ms` (padrão `200`); todas as esperas aceitam `--timeout` em segundos (`timed_out:true` encerra só a espera do cliente).
- IDs: 1–64 caracteres (`a-z`, `0-9`, `_`, `-`), começando por letra minúscula ou dígito.

### Resultados estruturados opcionais (`result`)

Se uma tarefa gera um relatório JSON UTF-8 próprio, declare `"result": "result.json"`:

```json
{"status":"success","metrics":{"rows":304},"checks":{"complete":true},"artifacts":["out/report.json"]}
```

Só `status` (`"success"`) é obrigatório. O caminho deve ser relativo, único, sem links dentro de `cwd` e inexistente antes do início. Limite de 64 KiB, até 128 métricas numéricas finitas e 128 `checks` booleanos (todos `true`). Relatório inválido gera `invalid_result` e bloqueia dependentes. O snapshot validado só volta ao passar `--results` em `run` ou `summary`.

## Escreva seu próprio plano

Salve um JSON UTF-8 (ou `-` para stdin) declarando os pré-requisitos primeiro:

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
      "artifacts": {"out/report.json": null}
    },
    {
      "id": "check",
      "argv": ["python", "verify.py"],
      "after": ["build"],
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

[Relatar um problema ou compartilhar um caso de uso](https://github.com/CHOCH2R/local-task-runner/issues/new) · [SKILL.md](https://github.com/CHOCH2R/local-task-runner/blob/main/.agents/skills/local-task-runner/SKILL.md) · [example.json](https://github.com/CHOCH2R/local-task-runner/blob/main/example.json)
