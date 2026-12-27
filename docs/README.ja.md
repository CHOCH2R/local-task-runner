# Local Task Runner (`ltr`)

[English](https://github.com/CHOCH2R/local-task-runner/blob/main/README.md) · [简体中文](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.zh-CN.md) · [हिन्दी](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.hi.md) · [Español](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.es.md) · [العربية](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ar.md) · [Français](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.fr.md) · [বাংলা](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.bn.md) · [Português (Brasil)](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.pt-BR.md) · [Bahasa Indonesia](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.id.md) · [اردو](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ur.md) · [Русский](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ru.md) · [Deutsch](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.de.md) · **日本語** · [한국어](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ko.md)

**Windows の長時間コマンドを AI エージェントに何度もポーリングさせてトークンを溶かすのは、もう終わりにしましょう。**  
ビルド・テスト・シミュレーションをバッチで一気に投げ、先に終わったものから即ハンドリング。途中でターミナルを閉じても状態も結果も失いません。単体の `ltr` CLI としても、OpenAI Codex 用スキルとしても使えます。

**[Windows 版をダウンロード · v1.3.0](https://github.com/CHOCH2R/local-task-runner/releases/download/v1.3.0/local-task-runner-1.3.0-windows.zip)** · [リリースノート](https://github.com/CHOCH2R/local-task-runner/releases/latest) · [検証とベンチマーク](https://github.com/CHOCH2R/local-task-runner/blob/main/VALIDATION.md) · [MIT ライセンス](https://github.com/CHOCH2R/local-task-runner/blob/main/LICENSE)

![2 件のタスクが同時に始まり、quick は約 1 秒後、slow は約 5 秒後に終了します。](https://raw.githubusercontent.com/CHOCH2R/local-task-runner/main/docs/wait-any.svg)

## なぜ作ったのか

AI コーディングエージェント経由で重いローカル処理（コンパイル、FPGA 合成、大規模テスト、シミュレーション）を回していると、すぐに 2 つの壁にぶつかります。

1. **ポーリング税が高すぎる。** シェルの短いタイムアウトのたびにモデルへ制御が戻り、「もう終わった？」と聞くためだけに会話コンテキスト全体が何度も再送されます。
2. **ターミナルが落ちるとブラックボックス化する。** ウィンドウを閉じたりセッションが切れたりすると、何が終わって何がゾンビプロセスとして残っているのか、再実行して安全なのか分からなくなります。

`ltr` は地味で堅牢な部品だけでこれを解決します。**バッチごとに完了後すぐ終了する軽量 Python 監視プロセス、プロセスツリーを逃さない Windows Job Object、そして永続化のための SQLite。** 常駐デーモンなし、ポート開放なし、サードパーティパッケージなし、管理者権限も API キーも不要です。

> **正直な前提：** 単一プロセスの終了を待つだけなら素の PowerShell でも可能です（[ローカル比較](https://github.com/CHOCH2R/local-task-runner/blob/main/VALIDATION.md)でも、どちらも同じ 14 テストを待機中 0 課金レスポンスで完走しました）。`ltr` の真価は **依存 DAG、`wait_any`、別ターミナルからの復旧、重複送信の防止、確実なプロセスツリー回収**にあります。また、ホストが許せば 1 回のツール呼び出し内で待機し続けますが、ターン終了後にアイドル状態の Codex スレッドを自動で起こすことはできません。

## 30 秒でインストール

必要環境：**Windows 10/11 (x64)**、**64 ビット版 CPython 3.11+**（`py -3` または `python.exe`）、ローカル NTFS フォルダー。

1. ZIP を展開し、通常ユーザー権限で **`install.cmd`** をダブルクリック。
2. ターミナルと Codex を完全に再起動し、新しい PowerShell で確認：
   ```powershell
   ltr --version
   ltr --home
   ```
3. 信頼できるプロジェクトで `$local-task-runner` を呼び出すだけ（Codex が自動選択することもあります）。

Git 派なら PowerShell 1 行で完了：

```powershell
git clone --depth 1 --branch v1.3.0 https://github.com/CHOCH2R/local-task-runner.git; if ($LASTEXITCODE -eq 0) { python -I -S -B .\local-task-runner\install.py install }
```

現行ソースのインストーラーはユーザーの Codex グローバル指示を自動更新します。 [LTR](../README.md#global-codex-instructions)

既定のインストール先は `%LOCALAPPDATA%\local-task-runner`。**ユーザー PATH** に `bin` を追加し、[Codex ユーザースキルディレクトリ](https://developers.openai.com/codex/skills/)に NTFS ジャンクションを張ります（システム PATH、リポジトリの `AGENTS.md`、`config.toml` は一切変更しません）。別ドライブ（`D:` や `E:`）に置く場合は代わりに以下を実行してください（リポジトリ外の `;`・`%` を含まない新規フォルダーを指定し、今後も同じ `--root` を渡します）：

```powershell
python -I -S -B install.py install --root "D:\MyTools\local-task-runner-user"
python -I -S -B install.py check   --root "D:\MyTools\local-task-runner-user"
```

## 5 秒テストドライブ

[同梱サンプル](https://github.com/CHOCH2R/local-task-runner/blob/main/example.json)では `quick`（約 1 秒）と `slow`（約 5 秒）が同時スタート。`quick` が終わった瞬間に `submit --wait` が返り、裏で `slow` が走り続けます。シェルを閉じても `ltr recover demo-1` でそのまま復旧できます。

**Codex にそのまま頼む：**

> `$local-task-runner` で `example.json` をバッチ `demo-2` として実行して。終わったものから結果を確認・受領して、待機はツール内に収めて。

**PowerShell で手動実行する**（インストール先の `app/` にも `example.json` があります）：

```powershell
ltr submit demo-1 example.json --wait
ltr collect demo-1 quick
ltr wait_any demo-1
ltr collect demo-1 slow
ltr recover demo-1
```

両方すでに終わっていれば最初の待機でまとめて返ります。同じ ID と計画の再送は冪等（`duplicate:true`、PID 不変）なので、やり直したいときはプロジェクト名プレフィックス付きの新しい ID を使ってください。

## コマンドリファレンス

端末には読みやすいテキストを、リダイレクト時には 1 行の JSON を出力します。`--format text` または `--format json` で形式を指定できます。エラーは `stderr` に出力されます。ソースから直接動かす場合は `ltr` を `python -B runner.py` に置き換えてください（既定の状態先は `.ltr`）。

[コマンドとフィールドのリファレンス（英語） · 1.3](../README.md#command-reference)

一番シンプルな一気通貫フローは `ltr run demo-3 example.json`。投入・全ブランチ完了待ち・アトミックな受領・サマリー出力までまとめて行います。途中で切断されたら `ltr summary demo-3` で確認し、計画ファイルなしの `ltr run demo-3` で合流できます（新しい処理は起動しません）。1 バッチにつきコンシューマーは 1 つにしてください。

| コマンド | 動作 |
|---|---|
| `ltr run BATCH [FILE] [--timeout SEC] [--results]` | 投入または再合流し、完了まで待って受領。全成功なら `0`、失敗や入力エラーは `1`、`--timeout` 後も稼働中または監視プロセス未確認なら `3`。 |
| `ltr summary BATCH [--results]` | 受領せずにバッチ全体のコンパクトなスナップショットを取得（監視異常終了の検出込み）。 |
| `ltr submit BATCH FILE [--wait]` | バッチを開始。`--wait` で最初の完了グループまで待機。ID は 1 つの計画に固定されます。 |
| `ltr wait_any BATCH [ID ...]` | 指定タスク（省略時はバッチ全体）のいずれかが終わるまで待機。 |
| `ltr collect BATCH ID [ID ...]` | 完了済みタスクをアトミックに受領（初回のみ `new:true`）。 |
| `ltr cancel BATCH (ID ... \| --all)` | 待機中・実行中タスクのキャンセルを要求。最終状態は待機で確認してください。 |
| `ltr recover BATCH [ID ...]` | 受領せずに全状態と履歴を表示（完了済みが先頭）。 |

- `run` 以外の終了コード `0` はリクエスト受理のみを意味します。必ず各タスクの `state` を確認してください。
- `submit --wait` と `wait_any` は `--merge-ms`（既定 `200`）で近接完了をまとめられます。全待機コマンドで `--timeout`（秒）を指定可能（`timed_out:true` はクライアントの待機終了のみ）。
- ID は `a-z`、`0-9`、`_`、`-` の 1〜64 文字（先頭は英小文字か数字）。

### オプションの構造化結果（`result`）

タスクが UTF-8 JSON レポートを出力する場合、`"result": "result.json"` を指定すると完了時に厳格検証してスナップショットを保存します。

```json
{"status":"success","metrics":{"rows":304},"checks":{"complete":true},"artifacts":["out/report.json"]}
```

必須は `status`（`"success"`）のみ。`cwd` 内の新規・相対・リンクなしパスに限ります。上限 64 KiB、有限数値の `metrics` 最大 128 件、真偽値 `checks`（すべて `true`）最大 128 件。不正時は `invalid_result` となり後続をブロックします。スナップショットは `run --results` / `summary --results` 指定時のみ返却されます。

## 実行計画を書く

UTF-8 JSON で保存（または `-` で stdin から渡す）し、依存先を先に記述します。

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

[不具合を報告・事例を共有](https://github.com/CHOCH2R/local-task-runner/issues/new) · [SKILL.md](https://github.com/CHOCH2R/local-task-runner/blob/main/.agents/skills/local-task-runner/SKILL.md) · [example.json](https://github.com/CHOCH2R/local-task-runner/blob/main/example.json)
