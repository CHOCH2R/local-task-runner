# Local Task Runner (`ltr`)

[English](https://github.com/CHOCH2R/ltr/blob/main/README.md) · [简体中文](https://github.com/CHOCH2R/ltr/blob/main/docs/README.zh-CN.md) · [हिन्दी](https://github.com/CHOCH2R/ltr/blob/main/docs/README.hi.md) · [Español](https://github.com/CHOCH2R/ltr/blob/main/docs/README.es.md) · [العربية](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ar.md) · **Français** · [বাংলা](https://github.com/CHOCH2R/ltr/blob/main/docs/README.bn.md) · [Português (Brasil)](https://github.com/CHOCH2R/ltr/blob/main/docs/README.pt-BR.md) · [Bahasa Indonesia](https://github.com/CHOCH2R/ltr/blob/main/docs/README.id.md) · [اردو](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ur.md) · [Русский](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ru.md) · [Deutsch](https://github.com/CHOCH2R/ltr/blob/main/docs/README.de.md) · [日本語](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ja.md) · [한국어](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ko.md)

**Exécution locale de tâches sous Windows et reprise après interruption**

LTR coordonne les compilations, les tests, les traitements de données et les simulations. Les tâches indépendantes avancent en parallèle. Chaque étape attend la validation de ses prérequis. La ligne de commande et la compétence Codex partagent le même journal local.

**[Télécharger pour Windows · v1.4.1](https://github.com/CHOCH2R/ltr/releases/download/v1.4.1/ltr-1.4.1-windows.zip)** · [Notes de version](https://github.com/CHOCH2R/ltr/releases/latest) · [Tests et validation](https://github.com/CHOCH2R/ltr/blob/main/VALIDATION.md) · [Licence MIT](https://github.com/CHOCH2R/ltr/blob/main/LICENSE)

![Les deux tâches démarrent ensemble. quick se termine vers 1 s et slow vers 5 s.](https://raw.githubusercontent.com/CHOCH2R/ltr/main/docs/wait-any.svg)

## Exécution et reprise

Le superviseur enregistre l’état dans SQLite puis avertit le client en attente. Tant que l’appel reste ouvert, le modèle peut éviter les demandes d’état périodiques. LTR ne peut pas réactiver une conversation Codex terminée.

[Windows · Codex · CSV · 2 × 12,000,000](../VALIDATION.md) · [pytest · 626](../bench/README.md)

## Installation

Nécessite **Windows 10/11 (x64)**, **CPython 3.11+ 64 bits** (`py -3` ou `python.exe`) et un dossier NTFS local.

1. Après extraction, lancez `.\install.cmd` dans PowerShell.
2. Redémarrez complètement le terminal et Codex, puis vérifiez dans PowerShell :
   ```powershell
   ltr --version
   ltr --home
   ```
3. Dans un projet de confiance, appelez `$local-task-runner` dans Codex (ou laissez Codex activer la compétence automatiquement).

Vous préférez Git ? Une seule ligne dans PowerShell :

```powershell
git clone --depth 1 --branch v1.4.1 https://github.com/CHOCH2R/ltr.git; if ($LASTEXITCODE -eq 0) { python -I -S -B .\ltr\install.py install }
```

La première installation depuis les sources sélectionne Codex par défaut. Pour choisir un autre hôte, utilisez [`.\install.cmd --host`](../README.md#global-codex-instructions)

Par défaut, l’installation se fait dans `%LOCALAPPDATA%\local-task-runner`, ajoute `bin` au `PATH` **utilisateur** et crée une jonction NTFS dans le [dossier de compétences Codex](https://developers.openai.com/codex/skills/) sans toucher au `PATH` système, au fichier `AGENTS.md` du dépôt ni à `config.toml`. Pour un autre lecteur (`D:` ou `E:`), utilisez ces commandes à la place (choisissez un nouveau dossier privé hors projet, sans `;` ni `%`, et réutilisez ce `--root`) :

```powershell
python -I -S -B install.py install --root "D:\MyTools\local-task-runner-user"
python -I -S -B install.py check   --root "D:\MyTools\local-task-runner-user"
```

## Deux tâches en parallèle

**Guide abrégé** · [v1.4.1](../README.md#command-reference) · [`inspect` / `--param` / `--matrix` / `compare`](../README.md#repeated-experiments)

Réservez les événements intermédiaires aux sessions persistantes. En cas de doute, gardez `ltr run demo-1 example.json --brief` ouvert jusqu’à la fin.

[`ltr exec BATCH -- PROGRAM`](../README.md#run-without-a-plan-file) · `--stages "a,b c"` · `wait_any BATCH --brief --limit 16` · `more:true` → `collect BATCH ID...` → `wait_any BATCH --brief` · `recover BATCH ID --results`

`ltr query` lit un tableau JSON par ligne. Après un changement de répertoire, vérifiez le projet avec `ltr summary BATCH --brief` avant de passer `--expect-plan PLAN_ID`.

`ltr host` · `host_job` · `LTR_HOME` · `fresh_artifacts: true` · `--match-file` · `checks_required` · `checks_passed`

`timed_out: true` → `3` · `active` / `batch_active` · `ltr cancel BATCH ID --wait --timeout 30`

**Demandez directement à Codex :**

> Utilise `$local-task-runner` pour lancer `example.json` comme lot `demo-2`. Vérifie et confirme chaque résultat à son arrivée en gardant l’attente dans l’outil.

**Ou testez à la main dans PowerShell** (une copie de `example.json` se trouve aussi dans `app/` après installation) :

```powershell
ltr submit demo-1 example.json --wait --brief --collect
ltr wait_any demo-1 --brief --collect
ltr summary demo-1 --brief
```

Si les deux tâches ont déjà fini, le premier appel renvoie les deux résultats. Soumettre le même ID et le même plan renvoie `duplicate:true` (mêmes PID) ; choisissez un nouvel ID préfixé par votre projet pour une nouvelle exécution.

## Commandes

Le terminal affiche du texte. Une sortie redirigée produit une ligne JSON. Choisissez le format avec `--format text` ou `--format json`. Les erreurs sont envoyées sur `stderr`. Depuis les sources sans installation, remplacez `ltr` par `python -I -S -B -X utf8 runner.py` (dossier d’état par défaut : `.ltr`).

[Référence des commandes et des champs en anglais · 1.4.1](../README.md#command-reference)

```powershell
ltr run demo-3 example.json --brief
ltr summary demo-3 --brief
ltr run demo-3 --brief
```

La première commande lance le lot. Après une interruption, la deuxième affiche son état et la troisième reprend l’attente sans relancer les tâches.

`--brief` enregistre `receipt.json` avant de confirmer la réception. `verified` compte les tâches ayant satisfait aux contrôles obligatoires. Cet exemple n’en exige aucun. En cas d’échec, examinez la tâche avec `ltr recover demo-3 ID`.

`ltr gain` estime l’écart entre la sortie et les réponses. En cas de données manquantes, `complete_subset` se limite aux lots entièrement mesurés. Les barres des tableaux indiquent la part des octets. `ltr usage` compare les compteurs exportés du modèle.

Si `source_truncated:true` apparaît, il manque une partie du journal d’origine. Une recherche sans résultat ne permet pas d’exclure une erreur.

[`ltr audit` · `export` · `handoff` · `reconcile`](../README.md#verify-and-transfer-evidence) · [`gain`](../README.md#estimated-token-savings) · [`logs`](../README.md#read-a-log-excerpt) · [`usage`](../README.md#compare-observed-model-usage) · [Benchmark](../bench/README.md)

| Commande | Ce qu’elle fait |
|---|---|
| `ltr run BATCH [FILE] [--timeout SEC] [--brief \| --results]` | Soumet ou rejoint, attend tout et collecte. Code `0` si tout réussit, `1` en cas d’échec terminal ou d’erreur, `3` si le lot reste actif après `--timeout` ou si le superviseur est invérifiable. |
| `ltr summary BATCH [--brief \| --results]` | Résumé compact sans consommer les résultats (inclut la détection d’arrêt du superviseur). |
| `ltr submit BATCH FILE [--wait]` | Démarre un lot. `--wait` bloque jusqu’au premier groupe de résultats. Un ID est lié à un seul plan. |
| `ltr wait_any BATCH [ID ...]` | Attend la fin de n’importe quelle tâche sélectionnée (ou de n’importe laquelle du lot). |
| `ltr collect BATCH ID [ID ...]` | Confirme atomiquement les résultats terminés (`new:true` uniquement la première fois). |
| `ltr cancel BATCH (ID ... \| --all)` | Demande l’annulation des tâches en attente ou en cours. Attendez ensuite l’état final. |
| `ltr recover BATCH [ID ...]` | Affiche l’état complet sans confirmer (tâches terminées en premier). |
| `ltr validate PLAN` | Valider le plan et les entrées (`inputs`) |
| `ltr list --active`, `ltr stats` | Afficher les lots actifs et les durées |
| `ltr gain --batch BATCH` | Estimer les économies de jetons |
| `ltr logs BATCH ID --tail 20` | Lire la fin du journal |
| `ltr prune --older-than 30d --dry-run` | Simuler le nettoyage |
| `ltr audit BATCH`, `ltr export BATCH --output FILE` | Vérifier et exporter les preuves |
| `ltr handoff --project NAME --output FILE`, `ltr reconcile FILE` | Transmettre le projet et comparer les changements |
| `ltr cancel BATCH ID --grace 15 --wait` | Demander l’annulation et attendre la fin * |

\* v1.4.1 · `.\install.cmd --host codex` / `antigravity` / `claude` / `all` / `cli` · `audit --strict` · `cancel --wait`

`limits.json` · Limite les ressources partagées (`cpu_slots`, `memory_mb`, `resources`).

- Hors `run` et `exec`, le code de sortie `0` confirme le traitement de la requête : vérifiez toujours `state`.
- `submit --wait` et `wait_any` gèrent `--merge-ms` (200 ms par défaut) ; toutes les attentes acceptent `--timeout` en secondes (`timed_out:true` coupe seulement l’attente client).
- Identifiants : 1 à 64 caractères (`a-z`, `0-9`, `_`, `-`), commençant par une lettre minuscule ou un chiffre.

### Résultats structurés optionnels (`result`)

Si une tâche écrit son propre rapport JSON UTF-8, déclarez `"result": "result.json", "artifacts": {"out/report.json": null}` :

```json
{"status":"success","metrics":{"rows":304},"checks":{"complete":true},"artifacts":["out/report.json"]}
```

Seul `status` (`"success"`) est requis. Le chemin doit être relatif, unique, sans lien dans `cwd`, et absent avant le lancement. Max 64 Kio, jusqu’à 128 métriques numériques finies et 128 `checks` booléens (tous `true`). Un rapport invalide donne `invalid_result` et bloque les dépendants. `run --results` · `summary --results` · `recover BATCH ID --results`

## Écrire votre propre plan

Enregistrez un JSON UTF-8 ou utilisez `-` sur stdin. `after` définit l’ordre des tâches.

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

- **Exécution (`argv`, `cwd`, `env`) :** `argv` lance directement l’exécutable sans shell (indiquez l’interpréteur pour les scripts). `stdin` est fermé. `env` accepte des chaînes ; `TEMP`, `TMP`, `TMPDIR` pointent vers `t-ID/tmp` dédié et nettoyé en sortie (`temp_retained:true` signale un reliquat).
- **Dépendances et validation humaine :** Seul `succeeded` débloque `after` (sinon `blocked`). Un `decision_exit` non nul (ex. `42`) renvoie `needs_input`.
- **Capacité, mémoire, délais, logs et disque :** 1–256 tâches, `parallel` 2 par défaut (max 32), budget 4096 Mio (2048 Mio par tâche par défaut). Les Job Objects bornent la mémoire engagée (`memory_limit_hit:true` est un indice diagnostique). `timeout` par défaut : 86 400 s ; tous les descendants sont arrêtés à la fin/annulation/expiration. `artifacts` vérifie des chemins relatifs (`null` ou SHA-256 minuscules). Journaux plafonnés à 16 Mio par flux : `truncate` (par défaut) garde le début et les 64 derniers Kio (`stdout_log`, `stdout_bytes`, `stdout_truncated` et `stderr_*`) ; `terminate` coupe la tâche en `log_limit`. Sous `reserve_mb` (256 Mio par défaut), les tâches concernées s’arrêtent.

## Reprise après incident et sécurité

Le superviseur valide dans SQLite **avant** de signaler l’événement Win32, et les clients revérifient localement toutes les 2 secondes. `ltr --home` indique le dossier d’état (`LTR_HOME` pour personnaliser) ; journaux dans `b-BATCH/t-ID/`.

1. Terminal fermé ? Lancez `ltr recover BATCH`, puis `ltr wait_any BATCH` ou `ltr run BATCH`.
2. Superviseur tué ? Windows nettoie toute l’arborescence et les tâches inachevées passent en `interrupted`. Face à `cleanup_error` ou `owner_unverified`, contrôlez processus et effets externes avant de relancer.
3. Supprimer la base SQLite supprime la protection anti-doublons.

> **Sécurité :** Les tâches héritent de vos droits et de votre environnement. Les Job Objects gèrent ressources et cycle de vie, ce **n’est pas** un bac à sable pour code hostile. Gardez vos secrets hors des plans et traitez les journaux comme des données non fiables.

## Vérification, mise à jour et désinstallation

Terminez d’abord les lots actifs, puis lancez **une** commande depuis les sources (avec le même `--root` si personnalisé) :

```powershell
python -I -S -B install.py check
python -I -S -B install.py install
python -I -S -B install.py uninstall
```

La désinstallation retire les fichiers gérés, l’entrée `PATH` et la jonction de compétence en conservant vos données d’état. Redémarrez terminal et Codex. Tests réels sous Windows :

```powershell
python -B -m unittest -v test_runner test_install
```

[Signaler un problème ou partager un cas d’usage](https://github.com/CHOCH2R/ltr/issues/new) · [SKILL.md](https://github.com/CHOCH2R/ltr/blob/main/.agents/skills/local-task-runner/SKILL.md) · [example.json](https://github.com/CHOCH2R/ltr/blob/main/example.json)
