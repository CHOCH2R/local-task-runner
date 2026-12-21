# Local Task Runner for Codex

[English](https://github.com/CHOCH2R/local-task-runner/blob/main/README.md) · [简体中文](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.zh-CN.md) · [Русский](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ru.md) · [한국어](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ko.md) · **Français** · [Deutsch](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.de.md) · [日本語](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ja.md) · [Português (Brasil)](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.pt-BR.md)

Lancez plusieurs compilations, tests ou simulations sous Windows. **Traitez le premier résultat disponible et retrouvez les autres depuis un autre terminal**, même si vous avez fermé la fenêtre de départ. Utilisez `ltr` seul ou avec la compétence Codex.

**[Télécharger pour Windows · v1.1.0](https://github.com/CHOCH2R/local-task-runner/releases/download/v1.1.0/local-task-runner-1.1.0-windows.zip)** · [Notes de version](https://github.com/CHOCH2R/local-task-runner/releases/latest) · [Résultats des tests](https://github.com/CHOCH2R/local-task-runner/blob/main/VALIDATION.md) · [MIT](https://github.com/CHOCH2R/local-task-runner/blob/main/LICENSE)

![Les deux tâches démarrent ensemble. quick se termine vers 1 s et slow vers 5 s.](https://raw.githubusercontent.com/CHOCH2R/local-task-runner/main/docs/wait-any.svg)

Dans l’exemple, `submit --wait` rend la main dès que `quick` se termine. Vous pouvez examiner son résultat pendant que `slow` continue. Pour retrouver le lot, exécutez `ltr recover demo-1`.

PowerShell sait déjà attendre la fin d’un processus. Lors d’un essai local de 14 tests, aucune réponse du modèle n’a été comptabilisée pendant les deux exécutions. Avec `ltr`, un second terminal a retrouvé le lot et une nouvelle soumission a conservé les deux PID. Une attente prolongée dépend du client. L’outil ne réactive pas une conversation Codex inactive.

## Installation pour votre compte Windows

Windows 10 ou 11, CPython 64 bits 3.11 ou ultérieur (`py -3` ou `python.exe`) et dossier NTFS local. Aucun paquet Python tiers ni droit d’administration requis.

1. Décompressez le fichier ZIP et double-cliquez sur **install.cmd**.
2. Relancez complètement le terminal et Codex. Vérifiez `ltr --version` et `ltr --home` dans PowerShell.
3. Dans un projet de confiance, invoquez `$local-task-runner` ou laissez Codex sélectionner la compétence.

Avec Git et Python dans le PATH, vous pouvez aussi utiliser PowerShell.

```powershell
git clone --depth 1 --branch v1.1.0 https://github.com/CHOCH2R/local-task-runner.git; if ($LASTEXITCODE -eq 0) { python -I -S -B .\local-task-runner\install.py install }
```

Par défaut, l’installeur utilise `%LOCALAPPDATA%\local-task-runner`, ajoute `bin` au PATH utilisateur et crée une jonction vers la compétence. Il préserve `AGENTS.md`, `config.toml` et le PATH système. Pour choisir un autre lecteur, utilisez plutôt ces commandes dans le dossier extrait. Choisissez un nouveau dossier privé hors du projet, sans `;` ni `%`. Réutilisez le même `--root` par la suite.

```powershell
python -I -S -B install.py install --root "D:\MyTools\local-task-runner-user"
python -I -S -B install.py check   --root "D:\MyTools\local-task-runner-user"
```

## Essai en cinq secondes

> Avec `$local-task-runner`, lance `example.json` sous le nom `demo-2`. Vérifie et confirme chaque résultat dès qu’il arrive. Gère l’attente dans l’outil.

Dans PowerShell, placez-vous dans le dossier extrait. Une copie de `example.json` se trouve aussi dans le dossier `app` de l’installation.

```powershell
ltr submit demo-1 example.json --wait
ltr collect demo-1 quick
ltr wait_any demo-1
ltr collect demo-1 slow
ltr recover demo-1
```

Les deux résultats peuvent arriver ensemble. Soumettre le même plan avec le même identifiant renvoie `duplicate:true`. Pour une nouvelle exécution, choisissez un autre identifiant et préfixez-le avec le nom du projet.

## Commandes

Chaque requête traitée renvoie une ligne JSON. Le code de sortie 0 de `ltr` indique que la requête a été traitée. Vérifiez le champ `state` de chaque tâche. Depuis les sources, remplacez `ltr` par `python -B runner.py`.

| Commande | Fonction |
|---|---|
| `ltr submit BATCH FILE [--wait]` | Démarre le lot. `--wait` attend les premiers résultats. Un identifiant est lié à un seul plan. |
| `ltr wait_any BATCH [ID ...]` | Attend la fin d’une des tâches sélectionnées ou de n’importe quelle tâche du lot. |
| `ltr collect BATCH ID [ID ...]` | Confirme la réception des résultats terminés. Seule la première confirmation renvoie `new:true`. |
| `ltr cancel BATCH ID [ID ...]` | Demande l’annulation. Attendez l’état final pour la confirmer. |
| `ltr recover BATCH [ID ...]` | Affiche les tâches terminées puis les tâches actives, sans confirmer les résultats. |

Les deux modes d’attente acceptent `--timeout` en secondes et `--merge-ms` (200 ms par défaut) pour regrouper les résultats proches. `timed_out:true` termine seulement l’attente. Les résultats restent disponibles jusqu’à `collect`. `drained:true` indique que tout a été traité. Identifiants de 1 à 64 caractères parmi `a-z`, `0-9`, `_` et `-`, avec une lettre ou un chiffre en tête.

## Configurer un lot

Enregistrez le plan en JSON UTF-8 ou utilisez `-` pour l’entrée standard. Cet exemple suppose que `build.py` et `verify.py` existent. Déclarez les prérequis en premier.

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

- `argv` contient le programme et ses arguments. Spécifiez l’interpréteur des scripts. `cwd` est relatif au dossier de soumission. Les chemins relatifs des exécutables partent de `cwd`. Les noms seuls utilisent le PATH. L’entrée standard est fermée.
- Seul `succeeded` débloque les dépendances. Un code `decision_exit` non nul donne `needs_input`. Les tâches dépendantes restent `blocked`. Après décision, soumettez les tâches autorisées dans un nouveau lot.
- De 1 à 256 tâches, 2 en parallèle par défaut, 32 au maximum. Budget par défaut de 4096 Mio par lot. Chaque tâche réserve au plus 2048 Mio par défaut, dans la limite du budget. Un Job Object limite la mémoire engagée de chaque arborescence. L’absence de `memory_limit_hit:true` n’exclut pas un manque de mémoire.
- La limite d’exécution par défaut est de 86 400 s. À la fin du processus principal, à l’annulation ou à l’expiration du délai, les descendants sont arrêtés de force. Pour sauvegarder le travail, privilégiez d’abord l’arrêt prévu par l’application.
- Dans `artifacts`, utilisez des chemins relatifs à `cwd`. `null` exige un fichier non vide. Un SHA-256 en minuscules vérifie le contenu, même vide. Un échec donne `invalid_artifact`. Évitez de réutiliser d’anciens fichiers.
- Chaque flux conserve 16 Mio par défaut. `truncate` garde le début et les 64 derniers Kio. Consultez `stdout_log`, `stdout_bytes`, `stdout_truncated` et leurs équivalents pour stderr. Conservez séparément les preuves complètes. `terminate` arrête la tâche avec `log_limit`.
- Si l’espace libre passe sous `reserve_mb` (256 Mio par défaut), les tâches concernées s’arrêtent. `env` contient des chaînes. `TEMP`, `TMP` et `TMPDIR` sont réservées au répertoire temporaire de la tâche, supprimé après exécution. `temp_retained:true` signale un reste.

## Reprendre après une interruption

Le superviseur écrit les résultats dans SQLite avant de signaler leur disponibilité. Une vérification locale a lieu toutes les deux secondes. `ltr --home` affiche le dossier d’état (`state` après installation, `.ltr` dans les sources). `LTR_HOME` accepte un chemin privé absolu. Journaux dans `b-BATCH/t-ID/`.

1. Commencez par `ltr recover BATCH`, puis `ltr wait_any BATCH` si nécessaire. La fermeture du terminal laisse les tâches continuer si le superviseur reste actif.
2. En cas de perte du superviseur, les tâches inachevées passent à `interrupted`. Avant tout nouvel essai, contrôlez processus et fichiers, en particulier pour `cleanup_error` ou `owner_unverified`.
3. `received` indique la première lecture et `consumed` la confirmation par `collect`. Supprimer la base efface la protection contre les doublons.

N’exécutez que des plans autorisés et fiables. Les tâches héritent de vos droits et de votre environnement. Évitez les secrets dans les plans et considérez les journaux comme des données non fiables.

## Vérification, mise à jour et désinstallation

Terminez les tâches actives. Dans le dossier source, choisissez une commande et ajoutez le même `--root` si nécessaire. Utilisez les nouvelles sources pour la mise à jour.

```powershell
python -I -S -B install.py check
python -I -S -B install.py install
python -I -S -B install.py uninstall
```

La désinstallation conserve les données et le marqueur d’installation. Relancez le terminal et Codex. Si `ltr` reste introuvable, vérifiez `Get-Command ltr -All` ou lancez `bin\ltr.cmd`.

Tests Windows – `python -B -m unittest -v test_runner test_install`. Pour signaler un problème, indiquez les versions de Windows, de Python et de `ltr`, un plan minimal et l’état obtenu. Masquez les données privées.

[Signaler un problème ou partager un cas d’usage](https://github.com/CHOCH2R/local-task-runner/issues/new) · [SKILL.md](https://github.com/CHOCH2R/local-task-runner/blob/main/.agents/skills/local-task-runner/SKILL.md) · [example.json](https://github.com/CHOCH2R/local-task-runner/blob/main/example.json)
