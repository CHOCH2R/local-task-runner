# Local Task Runner (`ltr`)

[English](https://github.com/CHOCH2R/local-task-runner/blob/main/README.md) · [简体中文](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.zh-CN.md) · [हिन्दी](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.hi.md) · [Español](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.es.md) · [العربية](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ar.md) · [Français](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.fr.md) · [বাংলা](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.bn.md) · [Português (Brasil)](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.pt-BR.md) · [Bahasa Indonesia](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.id.md) · [اردو](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ur.md) · **Русский** · [Deutsch](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.de.md) · [日本語](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ja.md) · [한국어](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ko.md)

**Хватит сжигать токены на бесконечный опрос долгих команд в Windows.**  
Запустите пачку сборок, тестов или симуляций за один заход, разбирайте первый готовый результат сразу и спокойно закрывайте терминал — ничего не потеряется. Работает как самостоятельная CLI `ltr` и как готовый навык для OpenAI Codex.

**[Скачать для Windows · v1.3.0](https://github.com/CHOCH2R/local-task-runner/releases/download/v1.3.0/local-task-runner-1.3.0-windows.zip)** · [Заметки о выпуске](https://github.com/CHOCH2R/local-task-runner/releases/latest) · [Тесты и проверка](https://github.com/CHOCH2R/local-task-runner/blob/main/VALIDATION.md) · [Лицензия MIT](https://github.com/CHOCH2R/local-task-runner/blob/main/LICENSE)

![Обе задачи стартуют вместе. quick завершается примерно через секунду, slow — через пять.](https://raw.githubusercontent.com/CHOCH2R/local-task-runner/main/docs/wait-any.svg)

## Зачем это нужно

Если вы гоняете долгие локальные задачи под Windows — компиляции, синтез FPGA, матрицы тестов или симуляции — через ИИ-агента, две проблемы достают моментально:

1. **Налог на поллинг.** Короткие таймауты оболочки каждые несколько секунд возвращают управление модели, и она заново отправляет весь контекст ради одного вопроса: *«ещё не готово?»*
2. **Хрупкое состояние терминала.** Закрыли вкладку или отвалилась сессия — и вы гадаете, что успело завершиться, какие дочерние процессы зависли в фоне и безопасно ли перезапускать.

`ltr` решает это скучными, но железобетонными средствами: **один лёгкий Python-супервизор на батч (сам завершается по окончании), Windows Job Objects для жёсткого контроля всего дерева процессов и SQLite для надёжного хранения состояния.** Никаких постоянных демонов, сетевых портов, сторонних библиотек, прав администратора и API-ключей.

> **Честно о границах:** Ждать один процесс умеет и обычный PowerShell — в нашем [локальном сравнении](https://github.com/CHOCH2R/local-task-runner/blob/main/VALIDATION.md) оба способа прогнали те же 14 тестов с нулём тарифицированных ответов модели во время ожидания. Настоящая ценность `ltr` — **DAG-зависимости, `wait_any`, восстановление из другого терминала, защита от повторного запуска и гарантированная зачистка дерева процессов**. Навык удерживает ожидание внутри одного долгого вызова инструмента, если клиент это поддерживает, но не умеет сам пробуждать завершённый тред Codex.

## Установка за 30 секунд

Нужны **Windows 10/11 (x64)**, **64-разрядный CPython 3.11+** (`py -3` или `python.exe`) и локальная папка NTFS.

1. Распакуйте ZIP и дважды кликните **`install.cmd`** под обычной учётной записью.
2. Полностью перезапустите терминал и Codex, затем проверьте в новом окне PowerShell:
   ```powershell
   ltr --version
   ltr --home
   ```
3. В доверенном проекте вызовите `$local-task-runner` в Codex (или позвольте Codex выбрать навык автоматически).

Предпочитаете Git? Одна команда в PowerShell:

```powershell
git clone --depth 1 --branch v1.3.0 https://github.com/CHOCH2R/local-task-runner.git; if ($LASTEXITCODE -eq 0) { python -I -S -B .\local-task-runner\install.py install }
```

Установщик из текущего исходного кода автоматически обновляет глобальные инструкции Codex для пользователя. [LTR](../README.md#global-codex-instructions)

По умолчанию ставится в `%LOCALAPPDATA%\local-task-runner`, добавляет `bin` в пользовательский `PATH` и создаёт NTFS-junction в [каталоге навыков Codex](https://developers.openai.com/codex/skills/), не трогая системный `PATH`, `AGENTS.md` репозитория и `config.toml`. Нужен другой диск (`D:` или `E:`)? Запустите вместо этого (выберите новую личную папку вне проектов, без `;` и `%`, и передавайте тот же `--root` дальше):

```powershell
python -I -S -B install.py install --root "D:\MyTools\local-task-runner-user"
python -I -S -B install.py check   --root "D:\MyTools\local-task-runner-user"
```

## Тест-драйв за 5 секунд

В [примере](https://github.com/CHOCH2R/local-task-runner/blob/main/example.json) `quick` (~1 с) и `slow` (~5 с) стартуют вместе. `submit --wait` возвращает управление сразу после `quick`, пока `slow` продолжает работать. Закроете консоль — `ltr recover demo-1` поднимет всё из базы.

**Скажите прямо в Codex:**

> Запусти через `$local-task-runner` план `example.json` как батч `demo-2`. Проверяй и подтверждай результаты по мере готовности, оставляя ожидание внутри инструмента.

**Или вручную в PowerShell** (копия `example.json` есть и в `app/` каталога установки):

```powershell
ltr submit demo-1 example.json --wait
ltr collect demo-1 quick
ltr wait_any demo-1
ltr collect demo-1 slow
ltr recover demo-1
```

Если обе задачи уже завершились, первый вызов вернёт обе сразу. Повторная отправка с тем же ID и планом идемпотентна (`duplicate:true`, те же PID); для нового прогона выберите новый ID с префиксом проекта.

## Справочник команд

В терминале выводится текст, при перенаправлении — одна строка JSON. Формат можно выбрать с помощью `--format text` или `--format json`. Ошибки поступают в `stderr`. Запускаете прямо из исходников? Замените `ltr` на `python -B runner.py` (состояние по умолчанию пишется в `.ltr`).

[Справочник команд и полей на английском · 1.3](../README.md#command-reference)

Самый прямой сценарий: `ltr run demo-3 example.json` отправляет батч, ждёт все ветки, атомарно подтверждает завершённые задачи и печатает единую сводку. Потеряли клиент? Проверьте `ltr summary demo-3` и переподключитесь через `ltr run demo-3` без файла плана (новые задачи при этом не запускаются). Используйте одного потребителя на батч.

| Команда | Что делает |
|---|---|
| `ltr run BATCH [FILE] [--timeout SEC] [--results]` | Отправляет или переподключается, ждёт всё и подтверждает. Код `0` — всё успешно, `1` — провал/ошибка, `3` — батч ещё активен после `--timeout` или супервизор не подтверждён. |
| `ltr summary BATCH [--results]` | Компактный снимок состояния без подтверждения результатов (с проверкой падения супервизора). |
| `ltr submit BATCH FILE [--wait]` | Запускает батч. `--wait` ждёт первую группу результатов. ID жёстко связан с планом. |
| `ltr wait_any BATCH [ID ...]` | Ждёт завершения любой выбранной задачи (или любой в батче). |
| `ltr collect BATCH ID [ID ...]` | Атомарно подтверждает завершённые задачи (`new:true` только при первом подтверждении). |
| `ltr cancel BATCH (ID ... \| --all)` | Запрашивает отмену ожидающих или запущенных задач; затем дождитесь финального статуса. |
| `ltr recover BATCH [ID ...]` | Читает полное состояние и историю без подтверждения (завершённые идут первыми). |

- Для всех команд кроме `run` код `0` означает только обработку запроса — проверяйте `state` каждой задачи.
- `submit --wait` и `wait_any` поддерживают `--merge-ms` (по умолчанию `200`); все ожидания принимают `--timeout` в секундах (`timed_out:true` завершает только ожидание клиента).
- ID: 1–64 символа (`a-z`, `0-9`, `_`, `-`), начинается со строчной буквы или цифры.

### Опциональные структурированные отчёты (`result`)

Если задача пишет собственный UTF-8 JSON-отчёт, укажите `"result": "result.json"`:

```json
{"status":"success","metrics":{"rows":304},"checks":{"complete":true},"artifacts":["out/report.json"]}
```

Обязательно только поле `status` (`"success"`). Путь должен быть относительным, уникальным, без ссылок внутри `cwd` и отсутствовать до старта. Лимит 64 КиБ, до 128 конечных числовых `metrics` и 128 булевых `checks` (все `true`). Невалидный отчёт даёт `invalid_result` и блокирует зависимые задачи. Снимок возвращается только по `--results` в `run` или `summary`.

## Свой план запуска

Сохраните UTF-8 JSON (или передайте `-` через stdin), указывая зависимости раньше зависимых задач:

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

[Сообщить о баге или поделиться сценарием](https://github.com/CHOCH2R/local-task-runner/issues/new) · [SKILL.md](https://github.com/CHOCH2R/local-task-runner/blob/main/.agents/skills/local-task-runner/SKILL.md) · [example.json](https://github.com/CHOCH2R/local-task-runner/blob/main/example.json)
