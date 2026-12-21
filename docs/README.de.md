# Local Task Runner for Codex

[English](https://github.com/CHOCH2R/local-task-runner/blob/main/README.md) · [简体中文](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.zh-CN.md) · [Русский](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ru.md) · [한국어](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ko.md) · [Français](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.fr.md) · **Deutsch** · [日本語](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ja.md) · [Português (Brasil)](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.pt-BR.md)

Starte Builds, Tests und Simulationen parallel unter Windows. **Prüfe das erste Ergebnis sofort und rufe die übrigen später in einem anderen Terminal ab.** `ltr` funktioniert als eigenständige CLI und als Skill für Codex.

**[Windows-Download · v1.1.0](https://github.com/CHOCH2R/local-task-runner/releases/download/v1.1.0/local-task-runner-1.1.0-windows.zip)** · [Versionshinweise](https://github.com/CHOCH2R/local-task-runner/releases/latest) · [Testergebnisse](https://github.com/CHOCH2R/local-task-runner/blob/main/VALIDATION.md) · [MIT](https://github.com/CHOCH2R/local-task-runner/blob/main/LICENSE)

![Beide Aufgaben starten gleichzeitig. quick endet nach etwa einer Sekunde, slow nach fünf.](https://raw.githubusercontent.com/CHOCH2R/local-task-runner/main/docs/wait-any.svg)

Im Beispiel gibt `submit --wait` die Kontrolle zurück, sobald `quick` fertig ist. Während du das Ergebnis prüfst, läuft `slow` weiter. Mit `ltr recover demo-1` findest du den gesamten Auftrag wieder.

Auch PowerShell kann auf Prozesse warten. Bei einem lokalen Vergleich mit denselben 14 Tests wurden in beiden Durchläufen während der Ausführung keine Modellantworten erfasst. Mit `ltr` konnte ein zweites Terminal den Auftrag abrufen. Eine erneute Übermittlung behielt beide Prozess-IDs bei. Die maximale Wartezeit hängt vom Client ab. Eine beendete Codex-Unterhaltung wird nicht automatisch reaktiviert.

## Für das eigene Windows-Konto installieren

Voraussetzungen sind Windows 10 oder 11, 64-Bit-CPython ab 3.11 (`py -3` oder `python.exe`) und ein lokales NTFS-Verzeichnis. Keine zusätzlichen Python-Pakete oder Administratorrechte erforderlich.

1. Entpacke das ZIP-Archiv und öffne **install.cmd** per Doppelklick.
2. Starte Terminal und Codex vollständig neu. Prüfe in PowerShell `ltr --version` und `ltr --home`.
3. Rufe in einem vertrauenswürdigen Projekt `$local-task-runner` auf. Codex kann den Skill auch selbst auswählen.

Alternativ kannst du mit Git und Python im PATH diesen PowerShell-Befehl ausführen.

```powershell
git clone --depth 1 --branch v1.1.0 https://github.com/CHOCH2R/local-task-runner.git; if ($LASTEXITCODE -eq 0) { python -I -S -B .\local-task-runner\install.py install }
```

Standardmäßig wird `%LOCALAPPDATA%\local-task-runner` verwendet. Das Installationsprogramm ergänzt `bin` im Benutzer-PATH und verknüpft den Skill. System-PATH, `AGENTS.md` und `config.toml` bleiben unverändert. Für ein anderes Laufwerk nutze stattdessen die folgenden Befehle im entpackten Ordner. Wähle ein neues privates Verzeichnis außerhalb des Projekts ohne `;` oder `%`. Gib später denselben `--root` an.

```powershell
python -I -S -B install.py install --root "D:\MyTools\local-task-runner-user"
python -I -S -B install.py check   --root "D:\MyTools\local-task-runner-user"
```

## In fünf Sekunden ausprobieren

> Starte mit `$local-task-runner` den Plan `example.json` als `demo-2`. Prüfe und bestätige jedes Ergebnis, sobald es vorliegt. Warte innerhalb des Tools.

Öffne PowerShell im entpackten Verzeichnis. Die Beispieldatei liegt auch im Ordner `app` der Installation.

```powershell
ltr submit demo-1 example.json --wait
ltr collect demo-1 quick
ltr wait_any demo-1
ltr collect demo-1 slow
ltr recover demo-1
```

Wenn beide Aufgaben bereits fertig sind, erhältst du beide Ergebnisse zusammen. Bei derselben ID und demselben Plan erscheint `duplicate:true`. Verwende für einen neuen Durchlauf eine neue ID. Ein Projektpräfix verhindert Namenskonflikte.

## Befehle

Eine bearbeitete Anfrage liefert eine JSON-Zeile. Exitcode 0 von `ltr` bestätigt die Bearbeitung. Prüfe für jede Aufgabe `state`. Beim Start aus dem Quellverzeichnis ersetzt `python -B runner.py` den Befehl `ltr`.

| Befehl | Funktion |
|---|---|
| `ltr submit BATCH FILE [--wait]` | Startet den Auftrag. `--wait` wartet auf die ersten Ergebnisse. Die ID ist an den Plan gebunden. |
| `ltr wait_any BATCH [ID ...]` | Wartet, bis eine ausgewählte Aufgabe fertig ist. Ohne IDs zählen alle Aufgaben des Auftrags. |
| `ltr collect BATCH ID [ID ...]` | Bestätigt abgeschlossene Ergebnisse. Nur die erste Bestätigung pro Aufgabe liefert `new:true`. |
| `ltr cancel BATCH ID [ID ...]` | Fordert den Abbruch an. Warte zur Bestätigung auf den Endzustand. |
| `ltr recover BATCH [ID ...]` | Zeigt zuerst abgeschlossene, dann aktive Aufgaben an, ohne Ergebnisse zu bestätigen. |

Beide Wartebefehle akzeptieren `--timeout` in Sekunden und `--merge-ms` zum Bündeln von Ergebnissen (Standard 200 ms). `timed_out:true` beendet nur das Warten. Bis `collect` bleiben Ergebnisse abrufbar. `drained:true` bedeutet, dass nichts mehr aussteht. IDs bestehen aus 1 bis 64 Zeichen aus `a-z`, `0-9`, `_` und `-` und beginnen mit einem Buchstaben oder einer Ziffer.

## Einen eigenen Plan erstellen

Speichere den Plan als UTF-8-JSON oder nutze `-` für die Standardeingabe. Hier müssen `build.py` und `verify.py` vorhanden sein. Deklariere Voraussetzungen zuerst.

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

- `argv` enthält Programm und Argumente. Gib für Skripte den Interpreter an. `cwd` ist relativ zum Verzeichnis der Übermittlung. Relative Programmpfade beziehen sich auf `cwd`. Einfache Programmnamen werden im PATH gesucht. Die Standardeingabe ist geschlossen.
- Nur `succeeded` gibt abhängige Aufgaben frei. Der konfigurierte Exitcode `decision_exit` führt zu `needs_input`. Abhängige Aufgaben bleiben `blocked`. Starte nach der Entscheidung nur die freigegebenen Schritte unter einer neuen ID.
- 1–256 Aufgaben pro Auftrag. Standardmäßig laufen zwei gleichzeitig, höchstens 32. Von 4096 MiB Gesamtbudget reserviert jede Aufgabe standardmäßig bis zu 2048 MiB. Windows Job Objects begrenzen den zugesicherten Speicher pro Prozessbaum. Auch ohne `memory_limit_hit:true` kann Speichermangel vorliegen.
- Die Laufzeit ist standardmäßig auf 86 400 Sekunden begrenzt. Sobald der Hauptprozess endet, die Zeit abläuft oder ein Abbruch erfolgt, werden verbliebene Kindprozesse zwangsweise beendet. Nutze bei wichtigen Zwischenständen zuerst die Stoppfunktion der Anwendung.
- `artifacts` enthält relative Pfade innerhalb von `cwd`. `null` verlangt eine nicht leere Datei. Ein SHA-256-Wert in Kleinbuchstaben prüft auch absichtlich leere Dateien. Bei Abweichungen erscheint `invalid_artifact`. Nutze frische Ausgabepfade.
- Pro Ausgabestrom werden standardmäßig 16 MiB gespeichert. `truncate` behält den Anfang und die letzten 64 KiB. Prüfe `stdout_log`, `stdout_bytes`, `stdout_truncated` und die entsprechenden stderr-Felder. Sichere vollständige Protokolle separat. `terminate` beendet die Aufgabe mit `log_limit`.
- Unterhalb von `reserve_mb` freiem Speicherplatz (Standard 256 MiB) werden betroffene Aufgaben gestoppt. `env` nimmt Zeichenketten auf. `TEMP`, `TMP` und `TMPDIR` sind für das temporäre Aufgabenverzeichnis reserviert. `temp_retained:true` weist auf verbliebene Dateien hin.

## Nach einer Unterbrechung fortfahren

Der lokale Prozess schreibt Ergebnisse vor der Benachrichtigung in SQLite. Alle zwei Sekunden prüft das Tool zusätzlich den lokalen Zustand. `ltr --home` zeigt das Datenverzeichnis (`state` bei Installation, `.ltr` im Quellverzeichnis). Mit `LTR_HOME` lässt sich ein absoluter privater Pfad festlegen. Protokolle liegen in `b-BATCH/t-ID/`.

1. Beginne mit `ltr recover BATCH`. Warte bei Bedarf mit `ltr wait_any BATCH` weiter. Aufgaben laufen nach Schließen des Clients weiter, sofern der Überwachungsprozess aktiv bleibt.
2. Nach dessen Ausfall erhalten offene Aufgaben den Status `interrupted`. Prüfe vor einem erneuten Start Prozesse, Dateien und externe Auswirkungen, besonders bei `cleanup_error` oder `owner_unverified`.
3. `received` dokumentiert den ersten Abruf und `consumed` die Bestätigung per `collect`. Das Löschen der Datenbank entfernt den Schutz vor Doppelstarts.

Führe nur geprüfte, autorisierte Pläne aus. Aufgaben erben deine Rechte und Umgebung. Halte Zugangsdaten aus Plänen heraus und behandle Protokolle als nicht vertrauenswürdige Daten.

## Prüfen, aktualisieren oder deinstallieren

Beende zuerst aktive Aufgaben. Wähle im Quellverzeichnis einen Befehl und ergänze bei Bedarf das ursprüngliche `--root`. Nutze zum Aktualisieren den neuen Quellcode.

```powershell
python -I -S -B install.py check
python -I -S -B install.py install
python -I -S -B install.py uninstall
```

Die Deinstallation behält die Zustandsdaten und die Installationsmarkierung. Starte Terminal und Codex neu. Falls `ltr` fehlt, prüfe `Get-Command ltr -All` oder starte `bin\ltr.cmd` direkt.

Tests unter Windows mit `python -B -m unittest -v test_runner test_install`. Nenne bei Fehlern die Versionen von Windows, Python und `ltr`, einen Minimalplan und den beobachteten Zustand. Entferne private Angaben.

[Fehler melden oder Anwendungsfall teilen](https://github.com/CHOCH2R/local-task-runner/issues/new) · [SKILL.md](https://github.com/CHOCH2R/local-task-runner/blob/main/.agents/skills/local-task-runner/SKILL.md) · [example.json](https://github.com/CHOCH2R/local-task-runner/blob/main/example.json)
