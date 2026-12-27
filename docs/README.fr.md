# Local Task Runner (`ltr`)

[English](https://github.com/CHOCH2R/local-task-runner/blob/main/README.md) · [简体中文](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.zh-CN.md) · [हिन्दी](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.hi.md) · [Español](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.es.md) · [العربية](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ar.md) · **Français** · [বাংলা](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.bn.md) · [Português (Brasil)](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.pt-BR.md) · [Bahasa Indonesia](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.id.md) · [اردو](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ur.md) · [Русский](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ru.md) · [Deutsch](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.de.md) · [日本語](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ja.md) · [한국어](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ko.md)

**Arrêtez de laisser vos agents IA brûler des tokens en interrogeant en boucle des commandes Windows longues.**  
Lancez d’un coup un lot de compilations, tests ou simulations, réagissez dès que la première tâche se termine et fermez le terminal sans rien perdre. Utilisable seul en CLI (`ltr`) ou directement comme compétence pour OpenAI Codex.

**[Télécharger pour Windows · v1.3.0](https://github.com/CHOCH2R/local-task-runner/releases/download/v1.3.0/local-task-runner-1.3.0-windows.zip)** · [Notes de version](https://github.com/CHOCH2R/local-task-runner/releases/latest) · [Tests et validation](https://github.com/CHOCH2R/local-task-runner/blob/main/VALIDATION.md) · [Licence MIT](https://github.com/CHOCH2R/local-task-runner/blob/main/LICENSE)

![Les deux tâches démarrent ensemble. quick se termine vers 1 s et slow vers 5 s.](https://raw.githubusercontent.com/CHOCH2R/local-task-runner/main/docs/wait-any.svg)

## Pourquoi cet outil existe

Si vous lancez des tâches locales lentes sous Windows — compilations, synthèse FPGA, batteries de tests, simulations — via un agent de code IA, deux irritants apparaissent vite :

1. **La taxe du polling.** Les délais courts renvoient la main au modèle toutes les quelques secondes, réexpédiant tout le contexte juste pour demander *« c’est fini ? »*.
2. **Un état fragile.** Fermez le terminal ou perdez la session en cours de route, et impossible de savoir ce qui a abouti, quels processus orphelins tournent encore ou si un nouvel essai est sûr.

`ltr` règle ça avec des briques sobres et robustes : **un superviseur Python léger par lot (qui se ferme dès que tout est fini), les Windows Job Objects pour verrouiller toute l’arborescence de processus, et SQLite pour un état durable.** Aucun démon permanent, aucun port ouvert, aucune dépendance tierce, aucun droit administrateur ni clé API.

> **Soyons francs :** Pour attendre un seul processus, PowerShell sait déjà le faire — dans notre [comparaison locale](https://github.com/CHOCH2R/local-task-runner/blob/main/VALIDATION.md), les deux ont exécuté les mêmes 14 tests avec zéro réponse facturée du modèle pendant l’attente. Là où `ltr` brille vraiment, c’est sur **les graphes de dépendances, `wait_any`, la reprise depuis un autre terminal, l’idempotence contre les doublons et le nettoyage garanti de l’arbre de processus**. La compétence garde l’attente dans un seul appel d’outil lorsque le client le permet, mais ne peut pas réveiller une conversation Codex inactive une fois le tour terminé.

## Installation en 30 secondes

Nécessite **Windows 10/11 (x64)**, **CPython 3.11+ 64 bits** (`py -3` ou `python.exe`) et un dossier NTFS local.

1. Décompressez le ZIP puis double-cliquez sur **`install.cmd`** (compte utilisateur normal).
2. Redémarrez complètement le terminal et Codex, puis vérifiez dans PowerShell :
   ```powershell
   ltr --version
   ltr --home
   ```
3. Dans un projet de confiance, appelez `$local-task-runner` dans Codex (ou laissez Codex activer la compétence automatiquement).

Vous préférez Git ? Une seule ligne dans PowerShell :

```powershell
git clone --depth 1 --branch v1.3.0 https://github.com/CHOCH2R/local-task-runner.git; if ($LASTEXITCODE -eq 0) { python -I -S -B .\local-task-runner\install.py install }
```

Le programme d’installation du code source actuel met à jour automatiquement les instructions globales de Codex pour votre compte. [LTR](../README.md#global-codex-instructions)

Par défaut, l’installation se fait dans `%LOCALAPPDATA%\local-task-runner`, ajoute `bin` au `PATH` **utilisateur** et crée une jonction NTFS dans le [dossier de compétences Codex](https://developers.openai.com/codex/skills/) sans toucher au `PATH` système, au fichier `AGENTS.md` du dépôt ni à `config.toml`. Pour un autre lecteur (`D:` ou `E:`), utilisez ces commandes à la place (choisissez un nouveau dossier privé hors projet, sans `;` ni `%`, et réutilisez ce `--root`) :

```powershell
python -I -S -B install.py install --root "D:\MyTools\local-task-runner-user"
python -I -S -B install.py check   --root "D:\MyTools\local-task-runner-user"
```

## Essai en 5 secondes

Dans [l’exemple fourni](https://github.com/CHOCH2R/local-task-runner/blob/main/example.json), `quick` (~1 s) et `slow` (~5 s) partent ensemble. `submit --wait` rend la main dès que `quick` finit pendant que `slow` continue. Même si vous fermez le shell, `ltr recover demo-1` retrouve tout.

**Demandez directement à Codex :**

> Utilise `$local-task-runner` pour lancer `example.json` comme lot `demo-2`. Vérifie et confirme chaque résultat à son arrivée en gardant l’attente dans l’outil.

**Ou testez à la main dans PowerShell** (une copie de `example.json` se trouve aussi dans `app/` après installation) :

```powershell
ltr submit demo-1 example.json --wait
ltr collect demo-1 quick
ltr wait_any demo-1
ltr collect demo-1 slow
ltr recover demo-1
```

Si les deux tâches ont déjà fini, le premier appel renvoie les deux résultats. Soumettre le même ID et le même plan renvoie `duplicate:true` (mêmes PID) ; choisissez un nouvel ID préfixé par votre projet pour une nouvelle exécution.

## Commandes

Le terminal affiche du texte. Une sortie redirigée produit une ligne JSON. Choisissez le format avec `--format text` ou `--format json`. Les erreurs sont envoyées sur `stderr`. Depuis les sources sans installation, remplacez `ltr` par `python -B runner.py` (dossier d’état par défaut : `.ltr`).

[Référence des commandes et des champs en anglais · 1.3](../README.md#command-reference)

Pour le parcours le plus direct, `ltr run demo-3 example.json` soumet le lot, attend toutes les branches, confirme atomiquement les résultats et affiche un seul résumé. Terminal perdu ? Consultez `ltr summary demo-3` puis rejoignez avec `ltr run demo-3` sans fichier de plan (ne relance jamais rien). Un seul consommateur par lot.

| Commande | Ce qu’elle fait |
|---|---|
| `ltr run BATCH [FILE] [--timeout SEC] [--results]` | Soumet ou rejoint, attend tout et collecte. Code `0` si tout réussit, `1` en cas d’échec terminal ou d’erreur, `3` si le lot reste actif après `--timeout` ou si le superviseur est invérifiable. |
| `ltr summary BATCH [--results]` | Résumé compact sans consommer les résultats (inclut la détection d’arrêt du superviseur). |
| `ltr submit BATCH FILE [--wait]` | Démarre un lot. `--wait` bloque jusqu’au premier groupe de résultats. Un ID est lié à un seul plan. |
| `ltr wait_any BATCH [ID ...]` | Attend la fin de n’importe quelle tâche sélectionnée (ou de n’importe laquelle du lot). |
| `ltr collect BATCH ID [ID ...]` | Confirme atomiquement les résultats terminés (`new:true` uniquement la première fois). |
| `ltr cancel BATCH (ID ... \| --all)` | Demande l’annulation des tâches en attente ou en cours. Attendez ensuite l’état final. |
| `ltr recover BATCH [ID ...]` | Affiche l’état complet sans confirmer (tâches terminées en premier). |

- Hors `run`, le code de sortie `0` confirme le traitement de la requête : vérifiez toujours `state`.
- `submit --wait` et `wait_any` gèrent `--merge-ms` (200 ms par défaut) ; toutes les attentes acceptent `--timeout` en secondes (`timed_out:true` coupe seulement l’attente client).
- Identifiants : 1 à 64 caractères (`a-z`, `0-9`, `_`, `-`), commençant par une lettre minuscule ou un chiffre.

### Résultats structurés optionnels (`result`)

Si une tâche écrit son propre rapport JSON UTF-8, déclarez `"result": "result.json"` :

```json
{"status":"success","metrics":{"rows":304},"checks":{"complete":true},"artifacts":["out/report.json"]}
```

Seul `status` (`"success"`) est requis. Le chemin doit être relatif, unique, sans lien dans `cwd`, et absent avant le lancement. Max 64 Kio, jusqu’à 128 métriques numériques finies et 128 `checks` booléens (tous `true`). Un rapport invalide donne `invalid_result` et bloque les dépendants. Le snapshot validé n’est renvoyé qu’avec `--results` sur `run` ou `summary`.

## Écrire votre propre plan

Enregistrez un JSON UTF-8 (ou passez `-` sur stdin) en déclarant les prérequis d’abord :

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

[Signaler un problème ou partager un cas d’usage](https://github.com/CHOCH2R/local-task-runner/issues/new) · [SKILL.md](https://github.com/CHOCH2R/local-task-runner/blob/main/.agents/skills/local-task-runner/SKILL.md) · [example.json](https://github.com/CHOCH2R/local-task-runner/blob/main/example.json)
