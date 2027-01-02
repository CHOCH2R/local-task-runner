# Local Task Runner (`ltr`)

[English](https://github.com/CHOCH2R/ltr/blob/main/README.md) · [简体中文](https://github.com/CHOCH2R/ltr/blob/main/docs/README.zh-CN.md) · [हिन्दी](https://github.com/CHOCH2R/ltr/blob/main/docs/README.hi.md) · [Español](https://github.com/CHOCH2R/ltr/blob/main/docs/README.es.md) · [العربية](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ar.md) · [Français](https://github.com/CHOCH2R/ltr/blob/main/docs/README.fr.md) · [বাংলা](https://github.com/CHOCH2R/ltr/blob/main/docs/README.bn.md) · [Português (Brasil)](https://github.com/CHOCH2R/ltr/blob/main/docs/README.pt-BR.md) · [Bahasa Indonesia](https://github.com/CHOCH2R/ltr/blob/main/docs/README.id.md) · [اردو](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ur.md) · [Русский](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ru.md) · [Deutsch](https://github.com/CHOCH2R/ltr/blob/main/docs/README.de.md) · **日本語** · [한국어](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ko.md)

**Windows でのローカルタスクの実行と中断後の再接続**

LTR はビルド、テスト、データ処理、シミュレーションを管理します。独立したタスクは並列に実行し、前提条件の検証が済んだ段階で後続の処理を開始します。CLI と Codex スキルは同じローカル記録を参照します。

**[Windows 版をダウンロード · v1.4.2](https://github.com/CHOCH2R/ltr/releases/download/v1.4.2/ltr-1.4.2-windows.zip)** · [リリースノート](https://github.com/CHOCH2R/ltr/releases/latest) · [検証とベンチマーク](https://github.com/CHOCH2R/ltr/blob/main/VALIDATION.md) · [MIT ライセンス](https://github.com/CHOCH2R/ltr/blob/main/LICENSE)

![2 件のタスクが同時に始まり、quick は約 1 秒後、slow は約 5 秒後に終了します。](https://raw.githubusercontent.com/CHOCH2R/ltr/main/docs/wait-any.svg)

## 実行と再接続

監視プロセスは状態を SQLite に記録してから待機中のクライアントに通知します。ツール呼び出しが有効な間は、モデルによる定期的な問い合わせを省けます。終了した Codex の会話を LTR から再開することはできません。

[Windows · Codex · CSV · 2 × 12,000,000](../VALIDATION.md) · [pytest · 626](../bench/README.md)

## インストール

必要環境：**Windows 10/11 (x64)**、**64 ビット版 CPython 3.11+**（`py -3` または `python.exe`）、ローカル NTFS フォルダー。

1. ZIP を展開し、PowerShell で `.\install.cmd` を実行します。
2. ターミナルと Codex を完全に再起動し、新しい PowerShell で確認：
   ```powershell
   ltr --version
   ltr --home
   ```
3. 信頼できるプロジェクトで `$local-task-runner` を呼び出すだけ（Codex が自動選択することもあります）。

Git 派なら PowerShell 1 行で完了：

```powershell
git clone --depth 1 --branch v1.4.2 https://github.com/CHOCH2R/ltr.git; if ($LASTEXITCODE -eq 0) { python -I -S -B .\ltr\install.py install }
```

ソースから初めてインストールする場合の既定は Codex です。ホストを選択するには [`.\install.cmd --host`](../README.md#global-codex-instructions)

既定のインストール先は `%LOCALAPPDATA%\local-task-runner`。**ユーザー PATH** に `bin` を追加し、[Codex ユーザースキルディレクトリ](https://developers.openai.com/codex/skills/)に NTFS ジャンクションを張ります（システム PATH、リポジトリの `AGENTS.md`、`config.toml` は一切変更しません）。別ドライブ（`D:` や `E:`）に置く場合は代わりに以下を実行してください（リポジトリ外の `;`・`%` を含まない新規フォルダーを指定し、今後も同じ `--root` を渡します）：

```powershell
python -I -S -B install.py install --root "D:\MyTools\local-task-runner-user"
python -I -S -B install.py check   --root "D:\MyTools\local-task-runner-user"
```

## 二つのタスクの並列実行

**クイックガイド** · [v1.4.2](../README.md#command-reference) · [`inspect` / `--param` / `--matrix` / `compare`](../README.md#repeated-experiments)

途中経過の受け取りは、プロセスが維持される環境でのみ使います。不明な場合は `ltr run demo-1 example.json --brief` を終了まで実行してください。

[`ltr exec BATCH -- PROGRAM`](../README.md#run-without-a-plan-file) · `--stages "a,b c"` · `wait_any BATCH --brief --limit 16` · `more:true` → `collect BATCH ID...` → `wait_any BATCH --brief` · `recover BATCH ID --results`

`ltr query` は各行から JSON 配列を 1 つずつ読み取ります。ディレクトリを移動した場合は、`ltr summary BATCH --brief` でプロジェクトを確認してから `--expect-plan PLAN_ID` を指定してください。

`ltr host` · `host_job` · `LTR_HOME` · `fresh_artifacts: true` · `--match-file` · `checks_required` · `checks_passed`

`timed_out: true` → `3` · `active` / `batch_active` · `ltr cancel BATCH ID --wait --timeout 30`

**Codex にそのまま頼む：**

> `$local-task-runner` で `example.json` をバッチ `demo-2` として実行して。終わったものから結果を確認・受領して、待機はツール内に収めて。

**PowerShell で手動実行する**（インストール先の `app/` にも `example.json` があります）：

```powershell
ltr submit demo-1 example.json --wait --brief --collect
ltr wait_any demo-1 --brief --collect
ltr summary demo-1 --brief
```

両方すでに終わっていれば最初の待機でまとめて返ります。同じ ID と計画の再送は冪等（`duplicate:true`、PID 不変）なので、やり直したいときはプロジェクト名プレフィックス付きの新しい ID を使ってください。

## コマンドリファレンス

端末には読みやすいテキストを、リダイレクト時には 1 行の JSON を出力します。`--format text` または `--format json` で形式を指定できます。エラーは `stderr` に出力されます。ソースから直接動かす場合は `ltr` を `python -I -S -B -X utf8 runner.py` に置き換えてください（既定の状態先は `.ltr`）。

[コマンドとフィールドのリファレンス（英語） · 1.4.2](../README.md#command-reference)

```powershell
ltr run demo-3 example.json --brief
ltr summary demo-3 --brief
ltr run demo-3 --brief
```

最初のコマンドでバッチを開始します。接続が切れた場合は、2 番目で状態を確認し、3 番目で既存のバッチの待機を再開します。タスクは再実行されません。

`--brief` は受領を確定する前に `receipt.json` を保存します。`verified` は必須の検査に合格したタスク数です。この例では必須検査を指定していません。失敗したタスクは `ltr recover demo-3 ID` で確認できます。

`ltr gain` は元の出力と応答の差を推定します。欠測がある場合、`complete_subset` は計測が完了したバッチのみを集計します。表の棒はバイト数の割合です。モデルの利用量を比較するには、エクスポートした集計値を `ltr usage` に渡します。

`source_truncated:true` は元のログの一部が失われたことを示します。検索結果が空でも障害の有無は判断できません。

[`ltr audit` · `export` · `handoff` · `reconcile`](../README.md#verify-and-transfer-evidence) · [`gain`](../README.md#estimated-token-savings) · [`logs`](../README.md#read-a-log-excerpt) · [`usage`](../README.md#compare-observed-model-usage) · [Benchmark](../bench/README.md)

| コマンド | 動作 |
|---|---|
| `ltr run BATCH [FILE] [--timeout SEC] [--brief \| --results]` | 投入または再合流し、完了まで待って受領。全成功なら `0`、失敗や入力エラーは `1`、`--timeout` 後も稼働中または監視プロセス未確認なら `3`。 |
| `ltr summary BATCH [--brief \| --results]` | 受領せずにバッチ全体のコンパクトなスナップショットを取得（監視異常終了の検出込み）。 |
| `ltr submit BATCH FILE [--wait]` | バッチを開始。`--wait` で最初の完了グループまで待機。ID は 1 つの計画に固定されます。 |
| `ltr wait_any BATCH [ID ...]` | 指定タスク（省略時はバッチ全体）のいずれかが終わるまで待機。 |
| `ltr collect BATCH ID [ID ...]` | 完了済みタスクをアトミックに受領（初回のみ `new:true`）。 |
| `ltr cancel BATCH (ID ... \| --all)` | 待機中・実行中タスクのキャンセルを要求。最終状態は待機で確認してください。 |
| `ltr recover BATCH [ID ...]` | 受領せずに全状態と履歴を表示（完了済みが先頭）。 |
| `ltr validate PLAN` | 計画と入力ファイルを検証 (`inputs`) |
| `ltr list --active`, `ltr stats` | 実行中のバッチと所要時間を表示 |
| `ltr gain --batch BATCH` | トークン削減量の推定 |
| `ltr logs BATCH ID --tail 20` | ログの末尾を表示 |
| `ltr prune --older-than 30d --dry-run` | 削除対象を事前確認 |
| `ltr audit BATCH`, `ltr export BATCH --output FILE` | 記録の検証と書き出し |
| `ltr handoff --project NAME --output FILE`, `ltr reconcile FILE` | プロジェクトの引き継ぎと差分確認 |
| `ltr cancel BATCH ID --grace 15 --wait` | キャンセルを要求し終了まで待機 * |

\* v1.4.2 · `.\install.cmd --host codex` / `antigravity` / `claude` / `all` / `cli` · `audit --strict` · `cancel --wait`

`limits.json` · 共有リソースの上限を設定 (`cpu_slots`, `memory_mb`, `resources`).

- `run` と `exec` 以外の終了コード `0` はリクエスト受理のみを意味します。必ず各タスクの `state` を確認してください。
- `submit --wait` と `wait_any` は `--merge-ms`（既定 `200`）で近接完了をまとめられます。全待機コマンドで `--timeout`（秒）を指定可能（`timed_out:true` はクライアントの待機終了のみ）。
- ID は `a-z`、`0-9`、`_`、`-` の 1〜64 文字（先頭は英小文字か数字）。

### オプションの構造化結果（`result`）

タスクが UTF-8 JSON レポートを出力する場合、`"result": "result.json", "artifacts": {"out/report.json": null}` を指定すると完了時に厳格検証してスナップショットを保存します。

```json
{"status":"success","metrics":{"rows":304},"checks":{"complete":true},"artifacts":["out/report.json"]}
```

必須は `status`（`"success"`）のみ。`cwd` 内の新規・相対・リンクなしパスに限ります。上限 64 KiB、有限数値の `metrics` 最大 128 件、真偽値 `checks`（すべて `true`）最大 128 件。不正時は `invalid_result` となり後続をブロックします。 `run --results` · `summary --results` · `recover BATCH ID --results`

## 実行計画を書く

UTF-8 JSON で保存するか、`-` で標準入力から渡します。実行順は `after` で指定できます。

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

- **実行（`argv` / `cwd` / `env`）：** `argv` はシェルを介さず配列で直接起動（スクリプトはインタープリターを明示）。`stdin` は閉じられます。`env` は文字列指定で、`TEMP` / `TMP` / `TMPDIR` はタスク専用の `t-ID/tmp` に隔離され終了後に自動削除されます（残存時は `temp_retained:true`）。
- **依存関係と人手ゲート：** `after` の前提がすべて `succeeded` の場合のみ実行（それ以外は `blocked`）。0 以外の `decision_exit`（例：`42`）で `needs_input` を返します。
- **並列・メモリ・タイムアウト・ログ・ディスク：** 1〜256 タスク、`parallel` 既定 2（最大 32）、予算 4096 MiB（タスク既定 2048 MiB）。Job Object がプロセスツリー全体のコミットメモリを制限します（`memory_limit_hit:true` は診断シグナル）。`timeout` 既定 86,400 秒。親終了・キャンセル・タイムアウト時に全子孫を回収。`artifacts` は `cwd` 内の相対パス（`null` または小文字 SHA-256）。ログは各ストリーム 16 MiB 上限で、既定の `truncate` は先頭と末尾 64 KiB を保持（`stdout_log` / `stdout_bytes` / `stdout_truncated` と `stderr_*`）、`terminate` は `log_limit` で停止。空き容量が `reserve_mb`（既定 256 MiB）を下回ると該当タスクを停止します。

## 復旧とセキュリティ境界

監視プロセスは Win32 イベント発火**前**に SQLite へコミットし、待機側も 2 秒ごとにローカル再確認します。`ltr --home` で状態ディレクトリを確認可能（`LTR_HOME` で上書き可）。ログは `b-BATCH/t-ID/` にあります。

1. ターミナルを閉じた？まず `ltr recover BATCH`、稼働中なら `ltr wait_any BATCH` または `ltr run BATCH`。
2. 監視プロセスが落ちたら Windows がプロセスツリーを回収し、未完了タスクは `interrupted` になります。`cleanup_error` や `owner_unverified` が出たら再実行前にプロセスと副作用を確認してください。
3. SQLite を削除すると重複防止記録も消えます。

> **セキュリティ：** タスクは現在のユーザー権限と環境を引き継ぎます。Job Object はリソースと終了管理のためのもので、悪意あるコードを隔離するサンドボックスでは**ありません**。認証情報を計画に含めず、ログは信頼できないデータとして扱ってください。

## 確認・更新・アンインストール

稼働中バッチを終えてから、ソースフォルダーで以下の**いずれか 1 つ**を実行します（カスタムパス時は同じ `--root` を付与）：

```powershell
python -I -S -B install.py check
python -I -S -B install.py install
python -I -S -B install.py uninstall
```

アンインストールは管理ファイル・`PATH`・スキルジャンクションを外しつつ、状態履歴とマーカーを保持します。実行後はターミナルと Codex を再起動してください。実プロセスによるテスト実行：

```powershell
python -B -m unittest -v test_runner test_install
```

[不具合を報告・事例を共有](https://github.com/CHOCH2R/ltr/issues/new) · [SKILL.md](https://github.com/CHOCH2R/ltr/blob/main/.agents/skills/local-task-runner/SKILL.md) · [example.json](https://github.com/CHOCH2R/ltr/blob/main/example.json)
