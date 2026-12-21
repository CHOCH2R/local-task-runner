# Local Task Runner for Codex

[English](https://github.com/CHOCH2R/local-task-runner/blob/main/README.md) · [简体中文](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.zh-CN.md) · [Русский](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ru.md) · [한국어](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ko.md) · [Français](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.fr.md) · [Deutsch](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.de.md) · **日本語** · [Português (Brasil)](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.pt-BR.md)

Windows でビルド、テスト、シミュレーションを並列に実行できます。**先に終わった処理の結果を確認し、残りは別のターミナルから引き継げます。** `ltr` コマンド単体でも、Codex のスキルとしても使えます。

**[Windows 版をダウンロード · v1.1.0](https://github.com/CHOCH2R/local-task-runner/releases/download/v1.1.0/local-task-runner-1.1.0-windows.zip)** · [リリースノート](https://github.com/CHOCH2R/local-task-runner/releases/latest) · [検証結果](https://github.com/CHOCH2R/local-task-runner/blob/main/VALIDATION.md) · [MIT](https://github.com/CHOCH2R/local-task-runner/blob/main/LICENSE)

![2 件のタスクが同時に始まり、quick は約 1 秒後、slow は約 5 秒後に終了します。](https://raw.githubusercontent.com/CHOCH2R/local-task-runner/main/docs/wait-any.svg)

サンプルでは `quick` が終わると `submit --wait` が結果を返します。結果を確認している間も `slow` は動き続けます。別のターミナルで `ltr recover demo-1` を実行すると、バッチ全体の状態を確認できます。

PowerShell でもプロセスの終了を待てます。同じ 14 件のテストを両方の方法で実行したところ、どちらも実行中に記録されたモデルの応答は 0 件でした。`ltr` では別のターミナルから状態を取得し、同じ計画を再送しても両タスクの PID は変わりませんでした。待機時間の上限はクライアントに依存します。ターン終了後に Codex の会話を自動で再開する機能はありません。

## 現在の Windows アカウントにインストール

Windows 10 または 11、64 ビット版 CPython 3.11 以降（`py -3` または `python.exe`）、ローカルの NTFS フォルダーが必要です。管理者権限や追加の Python パッケージは不要です。

1. ZIP を展開し、**install.cmd** をダブルクリックします。
2. ターミナルと Codex を完全に終了してから開き直します。新しい PowerShell で `ltr --version` と `ltr --home` を実行します。
3. 信頼できるプロジェクトで `$local-task-runner` を呼び出します。Codex が自動でスキルを選択することもあります。

Git と Python に PATH が通っていれば、PowerShell からもインストールできます。

```powershell
git clone --depth 1 --branch v1.1.0 https://github.com/CHOCH2R/local-task-runner.git; if ($LASTEXITCODE -eq 0) { python -I -S -B .\local-task-runner\install.py install }
```

既定のインストール先は `%LOCALAPPDATA%\local-task-runner` です。ユーザーの PATH に `bin` を追加し、スキル用のジャンクションを作成します。システムの PATH、`AGENTS.md`、`config.toml` は変更しません。別のドライブを使う場合は通常のインストールの代わりに、展開したフォルダーで以下を実行してください。プロジェクト外に `;` や `%` を含まない個人用の新しいフォルダーを指定し、以後も同じ `--root` を使います。

```powershell
python -I -S -B install.py install --root "D:\MyTools\local-task-runner-user"
python -I -S -B install.py check   --root "D:\MyTools\local-task-runner-user"
```

## 5 秒で試す

> `$local-task-runner` で `example.json` をバッチ `demo-2` として実行してください。終わったものから結果を確認し、受け取りを記録してください。待機はツール内で処理してください。

手動で試す場合は、展開したフォルダーで PowerShell を開きます。`example.json` はインストール先の `app` にもあります。

```powershell
ltr submit demo-1 example.json --wait
ltr collect demo-1 quick
ltr wait_any demo-1
ltr collect demo-1 slow
ltr recover demo-1
```

両方のタスクが終わっていれば、結果はまとめて返されます。同じ ID で同じ計画を再送すると `duplicate:true` が返ります。意図的に再実行する場合は新しい ID を使ってください。プロジェクト名を先頭に付けると衝突を防げます。

## コマンド

処理したリクエストごとに 1 行の JSON を返します。`ltr` の終了コード 0 はリクエストの処理が成功したことを示します。各タスクの成否は `state` で確認してください。ソースから実行する場合は `ltr` を `python -B runner.py` に置き換えます。

| コマンド | 動作 |
|---|---|
| `ltr submit BATCH FILE [--wait]` | バッチを開始します。`--wait` を付けると最初の結果を待ちます。ID は 1 つの計画に対応します。 |
| `ltr wait_any BATCH [ID ...]` | 指定したタスクのいずれかが終わるまで待ちます。ID を省略するとバッチ全体が対象です。 |
| `ltr collect BATCH ID [ID ...]` | 完了結果の受け取りを記録します。各 ID の初回のみ `new:true` を返します。 |
| `ltr cancel BATCH ID [ID ...]` | キャンセルを要求します。最終状態を確認するまで待ってください。 |
| `ltr recover BATCH [ID ...]` | 完了済み、実行中の順で表示します。受け取りは記録しません。 |

どちらの待機方法でも `--timeout` は秒単位、複数の結果をまとめる `--merge-ms` はミリ秒単位（既定 200）です。`timed_out:true` は待機だけが終了したことを示します。`collect` するまでは同じ結果が返ることがあります。`drained:true` は未完了の処理も未確認の結果も残っていない状態です。ID は `a-z`、`0-9`、`_`、`-` の 1～64 文字で、先頭には英小文字か数字を使います。

## 実行計画を作成する

計画を UTF-8 の JSON で保存します。標準入力から渡すには `-` を指定します。次の例では `build.py` と `verify.py` が必要です。依存先のタスクを先に記載します。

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

- `argv` はプログラムと引数の配列です。スクリプトではインタープリターを明示します。`cwd` の起点は送信時のフォルダーです。実行ファイルの相対パスはタスクの `cwd` が起点で、名前だけの場合は PATH を検索します。標準入力は閉じています。
- 依存先が `succeeded` の場合のみ後続を実行します。`decision_exit` に指定した 0 以外の終了コードでは `needs_input` となり、後続は `blocked` になります。判断後、許可された処理だけを新しいバッチで送信してください。
- 1 バッチに 1～256 件、並列数は既定 2 件、最大 32 件です。既定の予算は合計 4096 MiB、各タスクはその範囲内で既定 2048 MiB まで予約します。Windows の Job Object がプロセスツリーごとのコミットメモリを制限します。`memory_limit_hit:true` がなくてもメモリ不足の可能性があります。
- 実行時間の上限は既定で 86,400 秒です。親プロセスの終了、キャンセル、タイムアウトの際は残った子孫プロセスを強制終了します。途中経過を保存する場合はアプリ側の停止機能を先に使ってください。
- `artifacts` には `cwd` 内の相対パスを指定します。`null` では空でないファイルが必要です。小文字の SHA-256 を指定すれば空ファイルも検証できます。検証失敗は `invalid_artifact` です。過去の出力と混ざらないパスを使ってください。
- ログは各ストリームあたり既定 16 MiB です。`truncate` は上限内で先頭部分と末尾 64 KiB を残します。`stdout_log`、`stdout_bytes`、`stdout_truncated` と stderr の対応項目を確認してください。完全な記録が必要なら別途保存します。`terminate` は上限超過時に `log_limit` で停止します。
- ディスクの空き容量が `reserve_mb`（既定 256 MiB）を下回ると該当タスクを停止します。`env` の値は文字列です。`TEMP`、`TMP`、`TMPDIR` はタスク専用の一時フォルダーに予約されています。`temp_retained:true` は未削除のファイルがあることを示します。

## 中断後の復旧

監視プロセスは SQLite に結果を保存してからローカルイベントを送ります。ツールは 2 秒ごとにローカルの状態も確認します。保存先は `ltr --home` で表示できます。既定はインストール版で `state`、ソース版で `.ltr` です。`LTR_HOME` には個人用フォルダーの絶対パスを指定できます。ログは `b-BATCH/t-ID/` にあります。

1. まず `ltr recover BATCH` で状態を確認し、必要に応じて `ltr wait_any BATCH` で待機します。クライアントを閉じても監視プロセスが生きている限り処理は続きます。
2. 監視プロセスが異常終了すると未完了のタスクは `interrupted` になります。特に `cleanup_error` や `owner_unverified` の場合、再実行する前にプロセス、成果物、外部への変更を確認してください。
3. `received` は最初の読み取り、`consumed` は `collect` で受け取りを記録した時刻です。データベースを消すと重複実行を防ぐ記録も失われます。

信頼できる許可済みの計画のみ実行してください。タスクはユーザーの権限と環境を引き継ぎます。認証情報を計画に含めず、ログ内の指示を信用しないでください。

## 確認、更新、アンインストール

実行中の処理を終えてからソースフォルダーで必要なコマンドを 1 つ選びます。初回に指定した `--root` があれば今回も付けます。更新には新しいバージョンのソースを使ってください。

```powershell
python -I -S -B install.py check
python -I -S -B install.py install
python -I -S -B install.py uninstall
```

アンインストール後も状態データとインストール記録は残ります。ターミナルと Codex を開き直してください。`ltr` が見つからない場合は `Get-Command ltr -All` を確認するか、`bin\ltr.cmd` を直接実行します。

Windows のテストは `python -B -m unittest -v test_runner test_install` で実行します。不具合の報告には Windows、Python、`ltr` のバージョン、最小限の実行計画、実際の状態を記載し、個人情報を除いてください。

[不具合の報告・活用事例の共有](https://github.com/CHOCH2R/local-task-runner/issues/new) · [SKILL.md](https://github.com/CHOCH2R/local-task-runner/blob/main/.agents/skills/local-task-runner/SKILL.md) · [example.json](https://github.com/CHOCH2R/local-task-runner/blob/main/example.json)
