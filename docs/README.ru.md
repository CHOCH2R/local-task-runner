# Local Task Runner (`ltr`)

[English](https://github.com/CHOCH2R/ltr/blob/main/README.md) · [简体中文](https://github.com/CHOCH2R/ltr/blob/main/docs/README.zh-CN.md) · [हिन्दी](https://github.com/CHOCH2R/ltr/blob/main/docs/README.hi.md) · [Español](https://github.com/CHOCH2R/ltr/blob/main/docs/README.es.md) · [العربية](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ar.md) · [Français](https://github.com/CHOCH2R/ltr/blob/main/docs/README.fr.md) · [বাংলা](https://github.com/CHOCH2R/ltr/blob/main/docs/README.bn.md) · [Português (Brasil)](https://github.com/CHOCH2R/ltr/blob/main/docs/README.pt-BR.md) · [Bahasa Indonesia](https://github.com/CHOCH2R/ltr/blob/main/docs/README.id.md) · [اردو](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ur.md) · **Русский** · [Deutsch](https://github.com/CHOCH2R/ltr/blob/main/docs/README.de.md) · [日本語](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ja.md) · [한국어](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ko.md)

**Локальный запуск задач в Windows и восстановление после отключения**

LTR управляет сборкой, тестированием, обработкой данных и моделированием. Независимые задачи выполняются параллельно. Зависимые этапы начинаются после успешных проверок. Командная строка и навык Codex используют общий локальный журнал.

**[Скачать для Windows · v1.4.2](https://github.com/CHOCH2R/ltr/releases/download/v1.4.2/ltr-1.4.2-windows.zip)** · [Заметки о выпуске](https://github.com/CHOCH2R/ltr/releases/latest) · [Тесты и проверка](https://github.com/CHOCH2R/ltr/blob/main/VALIDATION.md) · [Лицензия MIT](https://github.com/CHOCH2R/ltr/blob/main/LICENSE)

![Обе задачи стартуют вместе. quick завершается примерно через секунду, slow — через пять.](https://raw.githubusercontent.com/CHOCH2R/ltr/main/docs/wait-any.svg)

## Выполнение и восстановление

Супервизор сохраняет состояние в SQLite и уведомляет ожидающий клиент. Пока вызов инструмента открыт, модели не нужно регулярно запрашивать статус. LTR не может возобновить завершённый диалог Codex.

[Windows · Codex · CSV · 2 × 12,000,000](../VALIDATION.md) · [pytest · 626](../bench/README.md)

## Установка

Нужны **Windows 10/11 (x64)**, **64-разрядный CPython 3.11+** (`py -3` или `python.exe`) и локальная папка NTFS.

1. Распакуйте ZIP и запустите `.\install.cmd` в PowerShell.
2. Полностью перезапустите терминал и Codex, затем проверьте в новом окне PowerShell:
   ```powershell
   ltr --version
   ltr --home
   ```
3. В доверенном проекте вызовите `$local-task-runner` в Codex (или позвольте Codex выбрать навык автоматически).

Предпочитаете Git? Одна команда в PowerShell:

```powershell
git clone --depth 1 --branch v1.4.2 https://github.com/CHOCH2R/ltr.git; if ($LASTEXITCODE -eq 0) { python -I -S -B .\ltr\install.py install }
```

При первой установке из исходного кода по умолчанию выбран Codex. Укажите другую среду с помощью [`.\install.cmd --host`](../README.md#global-codex-instructions)

По умолчанию ставится в `%LOCALAPPDATA%\local-task-runner`, добавляет `bin` в пользовательский `PATH` и создаёт NTFS-junction в [каталоге навыков Codex](https://developers.openai.com/codex/skills/), не трогая системный `PATH`, `AGENTS.md` репозитория и `config.toml`. Нужен другой диск (`D:` или `E:`)? Запустите вместо этого (выберите новую личную папку вне проектов, без `;` и `%`, и передавайте тот же `--root` дальше):

```powershell
python -I -S -B install.py install --root "D:\MyTools\local-task-runner-user"
python -I -S -B install.py check   --root "D:\MyTools\local-task-runner-user"
```

## Две параллельные задачи

**Краткое руководство** · [v1.4.2](../README.md#command-reference) · [`inspect` / `--param` / `--matrix` / `compare`](../README.md#repeated-experiments)

Получайте промежуточные результаты только в постоянном сеансе. Если есть сомнения, дождитесь завершения `ltr run demo-1 example.json --brief`.

[`ltr exec BATCH -- PROGRAM`](../README.md#run-without-a-plan-file) · `--stages "a,b c"` · `wait_any BATCH --brief --limit 16` · `more:true` → `collect BATCH ID...` → `wait_any BATCH --brief` · `recover BATCH ID --results`

`ltr query` читает по одному массиву JSON в каждой строке. После смены каталога проверьте проект с помощью `ltr summary BATCH --brief`, прежде чем указывать `--expect-plan PLAN_ID`.

`ltr host` · `host_job` · `LTR_HOME` · `fresh_artifacts: true` · `--match-file` · `checks_required` · `checks_passed`

`timed_out: true` → `3` · `active` / `batch_active` · `ltr cancel BATCH ID --wait --timeout 30`

**Скажите прямо в Codex:**

> Запусти через `$local-task-runner` план `example.json` как батч `demo-2`. Проверяй и подтверждай результаты по мере готовности, оставляя ожидание внутри инструмента.

**Или вручную в PowerShell** (копия `example.json` есть и в `app/` каталога установки):

```powershell
ltr submit demo-1 example.json --wait --brief --collect
ltr wait_any demo-1 --brief --collect
ltr summary demo-1 --brief
```

Если обе задачи уже завершились, первый вызов вернёт обе сразу. Повторная отправка с тем же ID и планом идемпотентна (`duplicate:true`, те же PID); для нового прогона выберите новый ID с префиксом проекта.

## Справочник команд

В терминале выводится текст, при перенаправлении — одна строка JSON. Формат можно выбрать с помощью `--format text` или `--format json`. Ошибки поступают в `stderr`. Запускаете прямо из исходников? Замените `ltr` на `python -I -S -B -X utf8 runner.py` (состояние по умолчанию пишется в `.ltr`).

[Справочник команд и полей на английском · 1.4.2](../README.md#command-reference)

```powershell
ltr run demo-3 example.json --brief
ltr summary demo-3 --brief
ltr run demo-3 --brief
```

Первая команда запускает пакет. После отключения вторая показывает его состояние, а третья продолжает ожидание без повторного запуска задач.

`--brief` сохраняет `receipt.json` до подтверждения получения. `verified` учитывает лишь задачи, прошедшие обязательные проверки. В примере такие проверки не заданы. Подробности сбоя можно получить через `ltr recover demo-3 ID`.

`ltr gain` оценивает разницу между объёмом вывода и ответов. При неполных данных `complete_subset` охватывает только пакеты со всеми измерениями. Полосы в таблицах показывают долю байтов. `ltr usage` сравнивает экспортированные счётчики модели.

При `source_truncated:true` часть исходного журнала утрачена. Отсутствие совпадений не исключает ошибку.

[`ltr audit` · `export` · `handoff` · `reconcile`](../README.md#verify-and-transfer-evidence) · [`gain`](../README.md#estimated-token-savings) · [`logs`](../README.md#read-a-log-excerpt) · [`usage`](../README.md#compare-observed-model-usage) · [Benchmark](../bench/README.md)

| Команда | Что делает |
|---|---|
| `ltr run BATCH [FILE] [--timeout SEC] [--brief \| --results]` | Отправляет или переподключается, ждёт всё и подтверждает. Код `0` — всё успешно, `1` — провал/ошибка, `3` — батч ещё активен после `--timeout` или супервизор не подтверждён. |
| `ltr summary BATCH [--brief \| --results]` | Компактный снимок состояния без подтверждения результатов (с проверкой падения супервизора). |
| `ltr submit BATCH FILE [--wait]` | Запускает батч. `--wait` ждёт первую группу результатов. ID жёстко связан с планом. |
| `ltr wait_any BATCH [ID ...]` | Ждёт завершения любой выбранной задачи (или любой в батче). |
| `ltr collect BATCH ID [ID ...]` | Атомарно подтверждает завершённые задачи (`new:true` только при первом подтверждении). |
| `ltr cancel BATCH (ID ... \| --all)` | Запрашивает отмену ожидающих или запущенных задач; затем дождитесь финального статуса. |
| `ltr recover BATCH [ID ...]` | Читает полное состояние и историю без подтверждения (завершённые идут первыми). |
| `ltr validate PLAN` | Проверить план и входные файлы (`inputs`) |
| `ltr list --active`, `ltr stats` | Показать активные пакеты и время выполнения |
| `ltr gain --batch BATCH` | Оценить экономию токенов |
| `ltr logs BATCH ID --tail 20` | Показать конец журнала |
| `ltr prune --older-than 30d --dry-run` | Предпросмотр очистки |
| `ltr audit BATCH`, `ltr export BATCH --output FILE` | Проверить и экспортировать данные |
| `ltr handoff --project NAME --output FILE`, `ltr reconcile FILE` | Передать проект и сверить изменения |
| `ltr cancel BATCH ID --grace 15 --wait` | Запросить отмену и дождаться завершения * |

\* v1.4.2 · `.\install.cmd --host codex` / `antigravity` / `claude` / `all` / `cli` · `audit --strict` · `cancel --wait`

`limits.json` · Ограничивает общие ресурсы (`cpu_slots`, `memory_mb`, `resources`).

- Для всех команд кроме `run` и `exec` код `0` означает только обработку запроса — проверяйте `state` каждой задачи.
- `submit --wait` и `wait_any` поддерживают `--merge-ms` (по умолчанию `200`); все ожидания принимают `--timeout` в секундах (`timed_out:true` завершает только ожидание клиента).
- ID: 1–64 символа (`a-z`, `0-9`, `_`, `-`), начинается со строчной буквы или цифры.

### Опциональные структурированные отчёты (`result`)

Если задача пишет собственный UTF-8 JSON-отчёт, укажите `"result": "result.json", "artifacts": {"out/report.json": null}`:

```json
{"status":"success","metrics":{"rows":304},"checks":{"complete":true},"artifacts":["out/report.json"]}
```

Обязательно только поле `status` (`"success"`). Путь должен быть относительным, уникальным, без ссылок внутри `cwd` и отсутствовать до старта. Лимит 64 КиБ, до 128 конечных числовых `metrics` и 128 булевых `checks` (все `true`). Невалидный отчёт даёт `invalid_result` и блокирует зависимые задачи. `run --results` · `summary --results` · `recover BATCH ID --results`

## Свой план запуска

Сохраните JSON в UTF-8 или используйте `-` для stdin. Порядок выполнения задаёт `after`.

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

- **Запуск (`argv`, `cwd`, `env`):** `argv` запускает бинарник напрямую массивом без shell (для скриптов указывайте интерпретатор). `stdin` закрыт. `env` принимает строковые значения; `TEMP`, `TMP`, `TMPDIR` изолируются в `t-ID/tmp` и удаляются после выхода (`temp_retained:true` отмечает остаток).
- **Зависимости и точки решения:** Только `succeeded` разблокирует `after` (иначе `blocked`). Ненулевой `decision_exit` (например `42`) даёт `needs_input`.
- **Ресурсы, таймауты, логи и диск:** 1–256 задач, `parallel` 2 по умолчанию (макс. 32), бюджет 4096 МиБ (до 2048 МиБ на задачу). Job Object ограничивает выделяемую память всего дерева (`memory_limit_hit:true` — диагностический сигнал). `timeout` по умолчанию 86 400 с; при выходе/отмене/таймауте Windows прибивает всех потомков. `artifacts` проверяет относительные пути (`null` или SHA-256 в нижнем регистре). Лимит логов — 16 МиБ на поток: `truncate` (по умолчанию) сохраняет начало и последние 64 КиБ (`stdout_log`, `stdout_bytes`, `stdout_truncated` и `stderr_*`), а `terminate` завершает задачу с `log_limit`. При падении свободного места ниже `reserve_mb` (256 МиБ) затронутые задачи останавливаются.

## Восстановление и безопасность

Супервизор фиксирует состояние в SQLite **до** отправки Win32-события, а клиент дополнительно перепроверяет локально раз в 2 секунды. `ltr --home` показывает каталог состояния (`LTR_HOME` переопределяет); логи лежат в `b-BATCH/t-ID/`.

1. Закрыли терминал? Запустите `ltr recover BATCH`, а затем `ltr wait_any BATCH` или `ltr run BATCH`.
2. Упал супервизор? Windows зачищает дерево процессов, а незавершённые задачи получают `interrupted`. При `cleanup_error` или `owner_unverified` проверьте процессы и побочные эффекты до перезапуска.
3. Удаление базы SQLite снимает защиту от дублей.

> **Безопасность:** Задачи наследуют ваши права и окружение. Job Objects управляют ресурсами и жизненным циклом, но **не** являются песочницей для враждебного кода. Не кладите секреты в планы и считайте логи недоверенными данными.

## Проверка, обновление и удаление

Сначала завершите активные батчи, затем выполните **одну** из команд в папке исходников (с тем же `--root`, если задавался):

```powershell
python -I -S -B install.py check
python -I -S -B install.py install
python -I -S -B install.py uninstall
```

Удаление убирает управляемые файлы, запись `PATH` и junction навыка, сохраняя историю состояния. Перезапустите терминал и Codex. Реальные интеграционные тесты на Windows:

```powershell
python -B -m unittest -v test_runner test_install
```

[Сообщить о баге или поделиться сценарием](https://github.com/CHOCH2R/ltr/issues/new) · [SKILL.md](https://github.com/CHOCH2R/ltr/blob/main/.agents/skills/local-task-runner/SKILL.md) · [example.json](https://github.com/CHOCH2R/ltr/blob/main/example.json)
