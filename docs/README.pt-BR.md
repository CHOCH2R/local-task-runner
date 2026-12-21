# Local Task Runner for Codex

[English](https://github.com/CHOCH2R/local-task-runner/blob/main/README.md) · [简体中文](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.zh-CN.md) · [Русский](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ru.md) · [한국어](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ko.md) · [Français](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.fr.md) · [Deutsch](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.de.md) · [日本語](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ja.md) · **Português (Brasil)**

Execute compilações, testes e simulações em paralelo no Windows. **Confira o primeiro resultado assim que chegar e recupere os demais em outro terminal.** Use a CLI `ltr` sozinha ou com a skill do Codex.

**[Baixar para Windows · v1.1.0](https://github.com/CHOCH2R/local-task-runner/releases/download/v1.1.0/local-task-runner-1.1.0-windows.zip)** · [Notas da versão](https://github.com/CHOCH2R/local-task-runner/releases/latest) · [Resultados dos testes](https://github.com/CHOCH2R/local-task-runner/blob/main/VALIDATION.md) · [MIT](https://github.com/CHOCH2R/local-task-runner/blob/main/LICENSE)

![As tarefas começam juntas. quick termina em cerca de um segundo e slow em cinco.](https://raw.githubusercontent.com/CHOCH2R/local-task-runner/main/docs/wait-any.svg)

No exemplo, `submit --wait` devolve o controle assim que `quick` termina. Enquanto você confere o resultado, `slow` continua em execução. Para recuperar o lote, use `ltr recover demo-1`.

O PowerShell também pode aguardar um processo. Em uma comparação local com os mesmos 14 testes, nenhuma das duas execuções registrou respostas do modelo durante a espera. Com `ltr`, outro terminal recuperou o lote e o reenvio preservou os dois PIDs. O tempo de espera depende do cliente. A ferramenta não reativa uma conversa inativa do Codex.

## Instale na sua conta do Windows

Requer Windows 10 ou 11, CPython 3.11 ou superior de 64 bits (`py -3` ou `python.exe`) e uma pasta NTFS local. Dispensa privilégios de administrador e pacotes Python de terceiros.

1. Extraia o ZIP e clique duas vezes em **install.cmd**.
2. Feche e reabra o terminal e o Codex. No PowerShell, execute `ltr --version` e `ltr --home`.
3. Em um projeto de confiança, invoque `$local-task-runner` ou deixe o Codex selecionar a skill.

Se tiver Git e Python no PATH, você também pode instalar pelo PowerShell.

```powershell
git clone --depth 1 --branch v1.1.0 https://github.com/CHOCH2R/local-task-runner.git; if ($LASTEXITCODE -eq 0) { python -I -S -B .\local-task-runner\install.py install }
```

A instalação padrão usa `%LOCALAPPDATA%\local-task-runner`, adiciona `bin` ao PATH do usuário e cria uma junção para a skill. O PATH do sistema, `AGENTS.md` e `config.toml` permanecem intactos. Para escolher outra unidade, use os comandos abaixo na pasta extraída em vez do instalador padrão. Escolha uma pasta privada nova fora do projeto, sem `;` ou `%`. Repita o mesmo `--root` nas próximas operações.

```powershell
python -I -S -B install.py install --root "D:\MyTools\local-task-runner-user"
python -I -S -B install.py check   --root "D:\MyTools\local-task-runner-user"
```

## Experimente em cinco segundos

> Use `$local-task-runner` para executar `example.json` como lote `demo-2`. Confira e confirme cada resultado quando chegar. Mantenha a espera dentro da ferramenta.

Abra o PowerShell na pasta extraída. Há outra cópia de `example.json` na pasta `app` da instalação.

```powershell
ltr submit demo-1 example.json --wait
ltr collect demo-1 quick
ltr wait_any demo-1
ltr collect demo-1 slow
ltr recover demo-1
```

Se as duas tarefas já tiverem terminado, os resultados podem chegar juntos. Reenviar o mesmo plano com o mesmo ID retorna `duplicate:true`. Use um ID novo para repetir a execução e inclua o nome do projeto para evitar conflitos.

## Comandos

Cada solicitação processada retorna uma linha JSON. O código de saída 0 de `ltr` confirma o processamento da solicitação. Verifique `state` em cada tarefa. Para usar o código-fonte diretamente, substitua `ltr` por `python -B runner.py`.

| Comando | Função |
|---|---|
| `ltr submit BATCH FILE [--wait]` | Inicia o lote. `--wait` aguarda os primeiros resultados. Cada ID fica vinculado a um plano. |
| `ltr wait_any BATCH [ID ...]` | Aguarda a primeira tarefa selecionada que terminar. Sem IDs, considera todas as tarefas do lote. |
| `ltr collect BATCH ID [ID ...]` | Confirma os resultados concluídos. Apenas a primeira confirmação de cada ID retorna `new:true`. |
| `ltr cancel BATCH ID [ID ...]` | Solicita o cancelamento. Aguarde o estado final para confirmar. |
| `ltr recover BATCH [ID ...]` | Mostra primeiro as tarefas concluídas e depois as ativas, sem confirmar resultados. |

Os dois modos de espera aceitam `--timeout` em segundos e `--merge-ms` para agrupar resultados próximos (padrão de 200 ms). `timed_out:true` encerra só a espera. Os resultados podem voltar até a confirmação com `collect`. `drained:true` indica que não há pendências. IDs aceitam de 1 a 64 caracteres entre `a-z`, `0-9`, `_` e `-`, com letra ou número no início.

## Monte seu plano

Salve o plano em JSON UTF-8 ou use `-` para a entrada padrão. Este exemplo pressupõe que `build.py` e `verify.py` existem. Declare os pré-requisitos primeiro.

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

- `argv` contém o programa e seus argumentos. Indique o interpretador dos scripts. `cwd` é relativo à pasta de envio. Caminhos relativos de executáveis partem de `cwd`. Nomes simples usam o PATH. A entrada padrão fica fechada.
- Só `succeeded` libera tarefas dependentes. O código configurado em `decision_exit` produz `needs_input`. As dependentes ficam em `blocked`. Após a decisão, envie as etapas autorizadas em um novo lote.
- De 1 a 256 tarefas por lote. Por padrão, duas em paralelo, com máximo de 32. O limite padrão do lote é 4096 MiB e cada tarefa reserva até 2048 MiB por padrão, respeitando o total. Os Job Objects limitam a memória comprometida por árvore de processos. A ausência de `memory_limit_hit:true` não descarta falta de memória.
- O limite de execução padrão é 86.400 segundos. Ao terminar o processo principal, cancelar ou atingir o limite, os descendentes restantes são encerrados à força. Use primeiro a parada normal do aplicativo se precisar salvar o progresso.
- Em `artifacts`, use caminhos relativos dentro de `cwd`. `null` exige um arquivo não vazio. Um SHA-256 em minúsculas permite validar inclusive arquivos vazios. Falhas produzem `invalid_artifact`. Evite reutilizar arquivos antigos.
- Cada fluxo guarda até 16 MiB por padrão. `truncate` mantém o início e os últimos 64 KiB. Confira `stdout_log`, `stdout_bytes`, `stdout_truncated` e os campos equivalentes de stderr. Salve registros completos separadamente. `terminate` interrompe a tarefa com `log_limit`.
- Se o espaço livre cair abaixo de `reserve_mb` (256 MiB por padrão), as tarefas afetadas param. `env` aceita valores de texto. `TEMP`, `TMP` e `TMPDIR` são reservadas para a pasta temporária de cada tarefa. `temp_retained:true` indica que sobraram arquivos.

## Retome após uma interrupção

O supervisor registra os resultados no SQLite antes de emitir um evento local. A ferramenta confere o estado local a cada dois segundos. `ltr --home` mostra a pasta de estado (`state` na instalação, `.ltr` no código-fonte). `LTR_HOME` aceita um caminho privado absoluto. Os registros ficam em `b-BATCH/t-ID/`.

1. Comece por `ltr recover BATCH`. Se necessário, continue com `ltr wait_any BATCH`. As tarefas podem continuar após fechar o cliente se o supervisor permanecer ativo.
2. Se o supervisor parar inesperadamente, as tarefas pendentes passam a `interrupted`. Verifique processos, arquivos e efeitos externos antes de repetir, sobretudo em `cleanup_error` ou `owner_unverified`.
3. `received` registra a primeira leitura e `consumed` a confirmação com `collect`. Apagar o banco remove a proteção contra execuções duplicadas.

Execute apenas planos confiáveis e autorizados. As tarefas herdam suas permissões e seu ambiente. Não inclua credenciais nos planos. Trate os registros como dados não confiáveis.

## Verifique, atualize ou desinstale

Termine as tarefas ativas. Na pasta do código-fonte, escolha um comando e repita o `--root` original, se aplicável. Use o código da nova versão para atualizar.

```powershell
python -I -S -B install.py check
python -I -S -B install.py install
python -I -S -B install.py uninstall
```

A desinstalação preserva o estado e o marcador de instalação. Reabra o terminal e o Codex. Se `ltr` não aparecer, confira `Get-Command ltr -All` ou execute `bin\ltr.cmd` diretamente.

Para testar no Windows, execute `python -B -m unittest -v test_runner test_install`. Ao relatar um problema, inclua as versões do Windows, Python e `ltr`, um plano mínimo e o estado observado. Remova dados privados.

[Relate um problema ou compartilhe um caso de uso](https://github.com/CHOCH2R/local-task-runner/issues/new) · [SKILL.md](https://github.com/CHOCH2R/local-task-runner/blob/main/.agents/skills/local-task-runner/SKILL.md) · [example.json](https://github.com/CHOCH2R/local-task-runner/blob/main/example.json)
