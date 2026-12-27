# Local Task Runner (`ltr`)

[English](https://github.com/CHOCH2R/local-task-runner/blob/main/README.md) · [简体中文](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.zh-CN.md) · [हिन्दी](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.hi.md) · [Español](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.es.md) · [العربية](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ar.md) · [Français](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.fr.md) · [বাংলা](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.bn.md) · [Português (Brasil)](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.pt-BR.md) · [Bahasa Indonesia](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.id.md) · [اردو](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ur.md) · [Русский](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ru.md) · **Deutsch** · [日本語](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ja.md) · [한국어](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ko.md)

**Schluss damit, dass KI-Agenten bei langen Windows-Befehlen ständig pollen und Token verbrennen.**  
Starte einen ganzen Batch aus Builds, Tests oder Simulationen auf einmal, reagiere sofort auf das erste fertige Ergebnis und schließe das Terminal, ohne auch nur ein Resultat zu verlieren. Läuft eigenständig als CLI (`ltr`) oder direkt als Skill für OpenAI Codex.

**[Windows-Download · v1.3.0](https://github.com/CHOCH2R/local-task-runner/releases/download/v1.3.0/local-task-runner-1.3.0-windows.zip)** · [Versionshinweise](https://github.com/CHOCH2R/local-task-runner/releases/latest) · [Tests & Validierung](https://github.com/CHOCH2R/local-task-runner/blob/main/VALIDATION.md) · [MIT-Lizenz](https://github.com/CHOCH2R/local-task-runner/blob/main/LICENSE)

![Beide Aufgaben starten gleichzeitig. quick endet nach etwa einer Sekunde, slow nach fünf.](https://raw.githubusercontent.com/CHOCH2R/local-task-runner/main/docs/wait-any.svg)

## Warum dieses Tool existiert

Wer lang laufende lokale Jobs unter Windows — Compiler, FPGA-Synthese, Testmatrizen oder Simulationen — über einen KI-Agenten steuert, kennt zwei nervige Probleme:

1. **Die Polling-Steuer.** Kurze Shell-Timeouts geben die Kontrolle alle paar Sekunden ans Modell zurück und senden jedes Mal den gesamten Kontext erneut, nur um *„schon fertig?“* zu fragen.
2. **Fragiler Terminal-Zustand.** Ein geschlossenes Fenster oder eine abgebrochene Sitzung hinterlässt pure Raterei: Was lief durch, welche verwaisten Prozesse hängen noch im Hintergrund und ist ein Neustart sicher?

`ltr` löst das mit nüchternen, verlässlichen Bausteinen: **ein schlanker Python-Supervisor pro Batch (beendet sich danach selbst), Windows Job Objects für lückenlose Prozessbaum-Kontrolle und SQLite für persistenten Zustand.** Kein Hintergrund-Daemon, keine offenen Ports, keine Drittanbieter-Pakete, keine Admin-Rechte und keine API-Keys.

> **Ganz ehrlich:** Auf einen einzelnen Prozess kann auch PowerShell warten — in unserem [lokalen Vergleich](https://github.com/CHOCH2R/local-task-runner/blob/main/VALIDATION.md) führten beide dieselben 14 Tests ohne eine einzige berechnete Modellantwort während der Wartezeit aus. Seine Stärke spielt `ltr` bei **Abhängigkeits-DAGs, `wait_any`, Wiederaufnahme in einem anderen Terminal, Duplikatschutz und sauberem Prozessbaum-Abbau** aus. Der Skill hält das Warten innerhalb eines langen Tool-Aufrufs, sofern der Client das erlaubt, kann aber keinen beendeten Codex-Thread von außen wecken.

## In 30 Sekunden installiert

Voraussetzungen: **Windows 10/11 (x64)**, **64-Bit-CPython 3.11+** (`py -3` oder `python.exe`) und ein lokales NTFS-Verzeichnis.

1. ZIP entpacken und **`install.cmd`** mit normalem Benutzerkonto doppelt anklicken.
2. Terminal und Codex vollständig neu starten und in PowerShell prüfen:
   ```powershell
   ltr --version
   ltr --home
   ```
3. In einem vertrauenswürdigen Projekt `$local-task-runner` in Codex aufrufen (oder Codex den Skill automatisch wählen lassen).

Lieber mit Git? Einzeiler in PowerShell:

```powershell
git clone --depth 1 --branch v1.3.0 https://github.com/CHOCH2R/local-task-runner.git; if ($LASTEXITCODE -eq 0) { python -I -S -B .\local-task-runner\install.py install }
```

Das Installationsskript im aktuellen Quellcode aktualisiert automatisch die globalen Codex-Anweisungen des Benutzers. [LTR](../README.md#global-codex-instructions)

Standardmäßig wird nach `%LOCALAPPDATA%\local-task-runner` installiert, `bin` im **Benutzer-PATH** ergänzt und eine NTFS-Junction im [Codex-Benutzer-Skill-Ordner](https://developers.openai.com/codex/skills/) angelegt — System-PATH, die `AGENTS.md` des Projekts und `config.toml` bleiben unberührt. Für ein anderes Laufwerk (`D:` oder `E:`) stattdessen Folgendes ausführen (neuen privaten Ordner außerhalb deiner Repos ohne `;` oder `%` wählen und später denselben `--root` angeben):

```powershell
python -I -S -B install.py install --root "D:\MyTools\local-task-runner-user"
python -I -S -B install.py check   --root "D:\MyTools\local-task-runner-user"
```

## 5-Sekunden-Testfahrt

Im [mitgelieferten Beispiel](https://github.com/CHOCH2R/local-task-runner/blob/main/example.json) starten `quick` (~1 s) und `slow` (~5 s) parallel. Sobald `quick` fertig ist, liefert `submit --wait` zurück, während `slow` weiterläuft. Selbst nach dem Schließen der Shell holt `ltr recover demo-1` alles zurück.

**Direkt in Codex:**

> Starte mit `$local-task-runner` die Datei `example.json` als Batch `demo-2`. Prüfe und bestätige jedes Ergebnis bei Eintreffen und halte das Warten im Tool.

**Oder manuell in PowerShell** (eine Kopie von `example.json` liegt auch in `app/` der Installation):

```powershell
ltr submit demo-1 example.json --wait
ltr collect demo-1 quick
ltr wait_any demo-1
ltr collect demo-1 slow
ltr recover demo-1
```

Sind beide Aufgaben schon fertig, kommen sie zusammen zurück. Identische ID + Plan sind idempotent (`duplicate:true`, gleiche PIDs); für einen bewussten Neustart einfach eine neue ID mit Projektpräfix wählen.

## Befehlsreferenz

Im Terminal erscheint lesbarer Text, bei Umleitung eine JSON-Zeile. Mit `--format text` oder `--format json` lässt sich das Format wählen. Fehler erscheinen auf `stderr`. Direkt aus dem Quellverzeichnis? Ersetze `ltr` durch `python -B runner.py` (Zustand liegt dort unter `.ltr`).

[Befehle und Felder auf Englisch · 1.3](../README.md#command-reference)

Für den unkompliziertesten Komplettdurchlauf reicht `ltr run demo-3 example.json`: übermittelt den Batch, wartet alle Zweige ab, bestätigt abgeschlossene Aufgaben atomar und liefert eine kompakte Zusammenfassung. Client verloren? Mit `ltr summary demo-3` reinschauen und ohne Plandatei über `ltr run demo-3` wieder einklinken (startet niemals neue Jobs). Pro Batch nur einen Konsumenten nutzen.

| Befehl | Funktion |
|---|---|
| `ltr run BATCH [FILE] [--timeout SEC] [--results]` | Startet oder klinkt sich wieder ein, wartet und bestätigt. Exit `0` wenn alles erfolgreich war, `1` bei Fehler/Abbruch, `3` wenn nach `--timeout` noch Jobs laufen oder der Supervisor nicht verifizierbar ist. |
| `ltr summary BATCH [--results]` | Kompakte Momentaufnahme ohne Bestätigung (inkl. Prüfung auf Supervisor-Absturz). |
| `ltr submit BATCH FILE [--wait]` | Startet den Batch. `--wait` blockiert bis zur ersten Ergebnisgruppe. Jede ID ist fest an ihren Plan gebunden. |
| `ltr wait_any BATCH [ID ...]` | Wartet, bis eine gewählte Aufgabe (oder irgendeine im Batch) fertig ist. |
| `ltr collect BATCH ID [ID ...]` | Bestätigt beendete Ergebnisse atomar (`new:true` nur beim ersten Mal). |
| `ltr cancel BATCH (ID ... \| --all)` | Fordert den Abbruch wartender oder laufender Aufgaben an; danach Endzustand abwarten. |
| `ltr recover BATCH [ID ...]` | Zeigt vollen Zustand ohne Bestätigung (fertige Aufgaben zuerst). |

- Außer bei `run` bestätigt Exit `0` nur die Bearbeitung der Anfrage — prüfe stets `state`.
- `submit --wait` und `wait_any` unterstützen `--merge-ms` (Standard `200`); alle Wartebefehle akzeptieren `--timeout` in Sekunden (`timed_out:true` beendet nur das Client-Warten).
- IDs: 1–64 Zeichen (`a-z`, `0-9`, `_`, `-`), beginnend mit Kleinbuchstabe oder Ziffer.

### Optionale strukturierte Ergebnisse (`result`)

Schreibt eine Aufgabe einen eigenen UTF-8-JSON-Bericht, gib `"result": "result.json"` an:

```json
{"status":"success","metrics":{"rows":304},"checks":{"complete":true},"artifacts":["out/report.json"]}
```

Nur `status` (`"success"`) ist Pflicht. Der Pfad muss relativ, eindeutig, ohne Links in `cwd` und vor Start nicht vorhanden sein. Maximal 64 KiB, bis zu 128 endliche numerische `metrics` und 128 boolesche `checks` (alle `true`). Ungültige Berichte ergeben `invalid_result` und blockieren Nachfolger. Der Snapshot wird nur mit `--results` bei `run` oder `summary` ausgegeben.

## Eigenen Plan schreiben

Speichere UTF-8-JSON (oder `-` für stdin) und liste Voraussetzungen zuerst:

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

[Problem melden oder Anwendungsfall teilen](https://github.com/CHOCH2R/local-task-runner/issues/new) · [SKILL.md](https://github.com/CHOCH2R/local-task-runner/blob/main/.agents/skills/local-task-runner/SKILL.md) · [example.json](https://github.com/CHOCH2R/local-task-runner/blob/main/example.json)
