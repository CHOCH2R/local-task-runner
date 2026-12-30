# Local Task Runner (`ltr`)

[English](https://github.com/CHOCH2R/ltr/blob/main/README.md) · [简体中文](https://github.com/CHOCH2R/ltr/blob/main/docs/README.zh-CN.md) · [हिन्दी](https://github.com/CHOCH2R/ltr/blob/main/docs/README.hi.md) · [Español](https://github.com/CHOCH2R/ltr/blob/main/docs/README.es.md) · [العربية](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ar.md) · [Français](https://github.com/CHOCH2R/ltr/blob/main/docs/README.fr.md) · [বাংলা](https://github.com/CHOCH2R/ltr/blob/main/docs/README.bn.md) · [Português (Brasil)](https://github.com/CHOCH2R/ltr/blob/main/docs/README.pt-BR.md) · [Bahasa Indonesia](https://github.com/CHOCH2R/ltr/blob/main/docs/README.id.md) · [اردو](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ur.md) · [Русский](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ru.md) · **Deutsch** · [日本語](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ja.md) · [한국어](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ko.md)

**Lokale Aufgaben unter Windows ausführen und nach einer Unterbrechung fortsetzen**

LTR koordiniert Builds, Tests, Datenverarbeitung und Simulationen. Unabhängige Aufgaben laufen parallel. Abhängige Schritte beginnen erst, wenn die vorausgesetzten Prüfungen bestanden sind. Die CLI und der Codex-Skill verwenden dasselbe lokale Protokoll.

**[Windows-Download · v1.4.1](https://github.com/CHOCH2R/ltr/releases/download/v1.4.1/ltr-1.4.1-windows.zip)** · [Versionshinweise](https://github.com/CHOCH2R/ltr/releases/latest) · [Tests & Validierung](https://github.com/CHOCH2R/ltr/blob/main/VALIDATION.md) · [MIT-Lizenz](https://github.com/CHOCH2R/ltr/blob/main/LICENSE)

![Beide Aufgaben starten gleichzeitig. quick endet nach etwa einer Sekunde, slow nach fünf.](https://raw.githubusercontent.com/CHOCH2R/ltr/main/docs/wait-any.svg)

## Ausführung und Wiederaufnahme

Der Supervisor speichert den Status in SQLite und benachrichtigt den wartenden Client. Während eines offenen Werkzeugaufrufs sind keine regelmäßigen Modellabfragen nötig. Eine beendete Codex-Sitzung kann LTR nicht aufwecken.

[Windows · Codex · CSV · 2 × 12,000,000](../VALIDATION.md) · [pytest · 626](../bench/README.md)

## Installation

Voraussetzungen: **Windows 10/11 (x64)**, **64-Bit-CPython 3.11+** (`py -3` oder `python.exe`) und ein lokales NTFS-Verzeichnis.

1. Starten Sie nach dem Entpacken `.\install.cmd` in PowerShell.
2. Terminal und Codex vollständig neu starten und in PowerShell prüfen:
   ```powershell
   ltr --version
   ltr --home
   ```
3. In einem vertrauenswürdigen Projekt `$local-task-runner` in Codex aufrufen (oder Codex den Skill automatisch wählen lassen).

Lieber mit Git? Einzeiler in PowerShell:

```powershell
git clone --depth 1 --branch v1.4.1 https://github.com/CHOCH2R/ltr.git; if ($LASTEXITCODE -eq 0) { python -I -S -B .\ltr\install.py install }
```

Erstinstallation aus dem Quellcode mit Codex als Standard. Wähle andere Clients mit [`.\install.cmd --host`](../README.md#global-codex-instructions)

Standardmäßig wird nach `%LOCALAPPDATA%\local-task-runner` installiert, `bin` im **Benutzer-PATH** ergänzt und eine NTFS-Junction im [Codex-Benutzer-Skill-Ordner](https://developers.openai.com/codex/skills/) angelegt — System-PATH, die `AGENTS.md` des Projekts und `config.toml` bleiben unberührt. Für ein anderes Laufwerk (`D:` oder `E:`) stattdessen Folgendes ausführen (neuen privaten Ordner außerhalb deiner Repos ohne `;` oder `%` wählen und später denselben `--root` angeben):

```powershell
python -I -S -B install.py install --root "D:\MyTools\local-task-runner-user"
python -I -S -B install.py check   --root "D:\MyTools\local-task-runner-user"
```

## Zwei parallele Aufgaben

**Kurzanleitung** · [v1.4.1](../README.md#command-reference) · [`inspect` / `--param` / `--matrix` / `compare`](../README.md#repeated-experiments)

Nur in einer dauerhaften Sitzung können Sie Zwischenergebnisse einzeln abrufen. Bei unbekannter Lebensdauer lassen Sie `ltr run demo-1 example.json --brief` bis zum Ende laufen.

[`ltr exec BATCH -- PROGRAM`](../README.md#run-without-a-plan-file) · `--stages "a,b c"` · `wait_any BATCH --brief --limit 16` · `more:true` → `collect BATCH ID...` → `wait_any BATCH --brief` · `recover BATCH ID --results`

`ltr query` liest pro Zeile ein JSON-Array. Prüfen Sie nach einem Verzeichniswechsel das Projekt mit `ltr summary BATCH --brief`, bevor Sie `--expect-plan PLAN_ID` verwenden.

`ltr host` · `host_job` · `LTR_HOME` · `fresh_artifacts: true` · `--match-file` · `checks_required` · `checks_passed`

`timed_out: true` → `3` · `active` / `batch_active` · `ltr cancel BATCH ID --wait --timeout 30`

**Direkt in Codex:**

> Starte mit `$local-task-runner` die Datei `example.json` als Batch `demo-2`. Prüfe und bestätige jedes Ergebnis bei Eintreffen und halte das Warten im Tool.

**Oder manuell in PowerShell** (eine Kopie von `example.json` liegt auch in `app/` der Installation):

```powershell
ltr submit demo-1 example.json --wait --brief --collect
ltr wait_any demo-1 --brief --collect
ltr summary demo-1 --brief
```

Sind beide Aufgaben schon fertig, kommen sie zusammen zurück. Identische ID + Plan sind idempotent (`duplicate:true`, gleiche PIDs); für einen bewussten Neustart einfach eine neue ID mit Projektpräfix wählen.

## Befehlsreferenz

Im Terminal erscheint lesbarer Text, bei Umleitung eine JSON-Zeile. Mit `--format text` oder `--format json` lässt sich das Format wählen. Fehler erscheinen auf `stderr`. Direkt aus dem Quellverzeichnis? Ersetze `ltr` durch `python -I -S -B -X utf8 runner.py` (Zustand liegt dort unter `.ltr`).

[Befehle und Felder auf Englisch · 1.4.1](../README.md#command-reference)

```powershell
ltr run demo-3 example.json --brief
ltr summary demo-3 --brief
ltr run demo-3 --brief
```

Der erste Befehl startet den Stapel. Nach einer Unterbrechung lässt sich der Status mit dem zweiten prüfen. Der dritte wartet auf den vorhandenen Stapel, ohne Aufgaben erneut zu starten.

`--brief` speichert `receipt.json` vor der Bestätigung. `verified` zählt nur Aufgaben mit bestandenen Pflichtprüfungen. Im Beispiel sind keine angegeben. Prüfen Sie bei Fehlern die betroffene Aufgabe mit `ltr recover demo-3 ID`.

`ltr gain` zeigt die geschätzte Differenz zwischen Ausgabe und Antworten. Bei Lücken gilt `complete_subset` nur für vollständig erfasste Stapel. Die Balken in den Tabellen zeigen Byteanteile. `ltr usage` vergleicht exportierte Modellzähler.

Bei `source_truncated:true` fehlt ein Teil des ursprünglichen Protokolls. Ein leerer Treffer schließt Fehler nicht aus.

[`ltr audit` · `export` · `handoff` · `reconcile`](../README.md#verify-and-transfer-evidence) · [`gain`](../README.md#estimated-token-savings) · [`logs`](../README.md#read-a-log-excerpt) · [`usage`](../README.md#compare-observed-model-usage) · [Benchmark](../bench/README.md)

| Befehl | Funktion |
|---|---|
| `ltr run BATCH [FILE] [--timeout SEC] [--brief \| --results]` | Startet oder klinkt sich wieder ein, wartet und bestätigt. Exit `0` wenn alles erfolgreich war, `1` bei Fehler/Abbruch, `3` wenn nach `--timeout` noch Jobs laufen oder der Supervisor nicht verifizierbar ist. |
| `ltr summary BATCH [--brief \| --results]` | Kompakte Momentaufnahme ohne Bestätigung (inkl. Prüfung auf Supervisor-Absturz). |
| `ltr submit BATCH FILE [--wait]` | Startet den Batch. `--wait` blockiert bis zur ersten Ergebnisgruppe. Jede ID ist fest an ihren Plan gebunden. |
| `ltr wait_any BATCH [ID ...]` | Wartet, bis eine gewählte Aufgabe (oder irgendeine im Batch) fertig ist. |
| `ltr collect BATCH ID [ID ...]` | Bestätigt beendete Ergebnisse atomar (`new:true` nur beim ersten Mal). |
| `ltr cancel BATCH (ID ... \| --all)` | Fordert den Abbruch wartender oder laufender Aufgaben an; danach Endzustand abwarten. |
| `ltr recover BATCH [ID ...]` | Zeigt vollen Zustand ohne Bestätigung (fertige Aufgaben zuerst). |
| `ltr validate PLAN` | Plan und Eingabedateien prüfen (`inputs`) |
| `ltr list --active`, `ltr stats` | Aktive Stapel und Laufzeiten anzeigen |
| `ltr gain --batch BATCH` | Geschätzte Token-Ersparnis |
| `ltr logs BATCH ID --tail 20` | Letzte Protokollzeilen lesen |
| `ltr prune --older-than 30d --dry-run` | Löschung vorab prüfen |
| `ltr audit BATCH`, `ltr export BATCH --output FILE` | Nachweise prüfen und exportieren |
| `ltr handoff --project NAME --output FILE`, `ltr reconcile FILE` | Projekt übergeben und Änderungen abgleichen |
| `ltr cancel BATCH ID --grace 15 --wait` | Abbruch anfordern und auf das Ende warten * |

\* v1.4.1 · `.\install.cmd --host codex` / `antigravity` / `claude` / `all` / `cli` · `audit --strict` · `cancel --wait`

`limits.json` · Begrenzt gemeinsam genutzte Ressourcen (`cpu_slots`, `memory_mb`, `resources`).

- Außer bei `run` und `exec` bestätigt Exit `0` nur die Bearbeitung der Anfrage — prüfe stets `state`.
- `submit --wait` und `wait_any` unterstützen `--merge-ms` (Standard `200`); alle Wartebefehle akzeptieren `--timeout` in Sekunden (`timed_out:true` beendet nur das Client-Warten).
- IDs: 1–64 Zeichen (`a-z`, `0-9`, `_`, `-`), beginnend mit Kleinbuchstabe oder Ziffer.

### Optionale strukturierte Ergebnisse (`result`)

Schreibt eine Aufgabe einen eigenen UTF-8-JSON-Bericht, gib `"result": "result.json", "artifacts": {"out/report.json": null}` an:

```json
{"status":"success","metrics":{"rows":304},"checks":{"complete":true},"artifacts":["out/report.json"]}
```

Nur `status` (`"success"`) ist Pflicht. Der Pfad muss relativ, eindeutig, ohne Links in `cwd` und vor Start nicht vorhanden sein. Maximal 64 KiB, bis zu 128 endliche numerische `metrics` und 128 boolesche `checks` (alle `true`). Ungültige Berichte ergeben `invalid_result` und blockieren Nachfolger. `run --results` · `summary --results` · `recover BATCH ID --results`

## Eigenen Plan schreiben

Speichere UTF-8-JSON oder verwende `-` für stdin. `after` legt die Reihenfolge fest.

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

- **Ausführung (`argv`, `cwd`, `env`):** `argv` startet Programme direkt als Array ohne Shell (bei Skripten Interpreter angeben). `stdin` ist geschlossen. `env` akzeptiert Strings; `TEMP`, `TMP`, `TMPDIR` werden pro Aufgabe in `t-ID/tmp` isoliert und danach entfernt (`temp_retained:true` meldet Reste).
- **Abhängigkeiten & Entscheidungen:** Nur `succeeded` gibt `after` frei (sonst `blocked`). Ein `decision_exit` ungleich 0 (z. B. `42`) liefert `needs_input`.
- **Kapazität, Speicher, Timeouts, Logs & Platte:** 1–256 Aufgaben, `parallel` standardmäßig 2 (max. 32), Budget 4096 MiB (2048 MiB je Aufgabe). Job Objects deckeln den zugesicherten Speicher des gesamten Prozessbaums (`memory_limit_hit:true` ist ein Diagnosesignal). Standard-`timeout` 86.400 s; alle Kindprozesse werden bei Ende/Abbruch/Timeout beendet. `artifacts` prüft relative Pfade (`null` oder SHA-256 in Kleinbuchstaben). Logs standardmäßig 16 MiB pro Stream: `truncate` (Standard) behält Anfang und die letzten 64 KiB (`stdout_log`, `stdout_bytes`, `stdout_truncated` und `stderr_*`); `terminate` stoppt mit `log_limit`. Unterhalb von `reserve_mb` (Standard 256 MiB) stoppen betroffene Jobs.

## Wiederherstellung & Sicherheitsmodell

Der Supervisor schreibt in SQLite, **bevor** das Win32-Event ausgelöst wird, und Clients prüfen zusätzlich alle 2 Sekunden lokal. `ltr --home` zeigt den Zustandsordner (`LTR_HOME` überschreibt ihn); Logs liegen in `b-BATCH/t-ID/`.

1. Terminal geschlossen? Erst `ltr recover BATCH`, dann `ltr wait_any BATCH` oder `ltr run BATCH`.
2. Supervisor abgestürzt? Windows räumt alle Prozessbäume ab und markiert offene Jobs als `interrupted`. Bei `cleanup_error` oder `owner_unverified` erst Prozesse und Seiteneffekte prüfen.
3. Das Löschen der SQLite-Datenbank entfernt auch den Duplikatschutz.

> **Sicherheit:** Aufgaben erben deine Rechte und Umgebung. Job Objects begrenzen Ressourcen und Lebensdauer — sie sind **keine** Sandbox für nicht vertrauenswürdigen Code. Keine Geheimnisse in Pläne schreiben und Logs stets als nicht vertrauenswürdige Daten behandeln.

## Prüfen, aktualisieren oder deinstallieren

Aktive Batches zuerst abschließen, dann **einen** Befehl aus dem Quellordner ausführen (bei benutzerdefiniertem Pfad denselben `--root` ergänzen):

```powershell
python -I -S -B install.py check
python -I -S -B install.py install
python -I -S -B install.py uninstall
```

Die Deinstallation entfernt verwaltete Dateien, `PATH`-Eintrag und Skill-Junction, behält aber Zustandsdaten und Marker. Terminal und Codex danach neu starten. Integrationstests unter Windows:

```powershell
python -B -m unittest -v test_runner test_install
```

[Problem melden oder Anwendungsfall teilen](https://github.com/CHOCH2R/ltr/issues/new) · [SKILL.md](https://github.com/CHOCH2R/ltr/blob/main/.agents/skills/local-task-runner/SKILL.md) · [example.json](https://github.com/CHOCH2R/ltr/blob/main/example.json)
