# Local Task Runner (`ltr`)

[English](https://github.com/CHOCH2R/ltr/blob/main/README.md) · [简体中文](https://github.com/CHOCH2R/ltr/blob/main/docs/README.zh-CN.md) · [हिन्दी](https://github.com/CHOCH2R/ltr/blob/main/docs/README.hi.md) · [Español](https://github.com/CHOCH2R/ltr/blob/main/docs/README.es.md) · [العربية](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ar.md) · [Français](https://github.com/CHOCH2R/ltr/blob/main/docs/README.fr.md) · [বাংলা](https://github.com/CHOCH2R/ltr/blob/main/docs/README.bn.md) · [Português (Brasil)](https://github.com/CHOCH2R/ltr/blob/main/docs/README.pt-BR.md) · [Bahasa Indonesia](https://github.com/CHOCH2R/ltr/blob/main/docs/README.id.md) · [اردو](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ur.md) · [Русский](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ru.md) · [Deutsch](https://github.com/CHOCH2R/ltr/blob/main/docs/README.de.md) · [日本語](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ja.md) · **한국어**

**Windows 로컬 작업 실행과 연결 복구**

LTR은 빌드, 테스트, 데이터 처리 및 시뮬레이션을 관리합니다. 독립적인 작업은 병렬로 실행하고 선행 검사를 통과한 뒤에만 후속 작업을 시작합니다. CLI와 Codex 스킬은 같은 로컬 기록을 사용합니다.

**[Windows용 다운로드 · v1.4.1](https://github.com/CHOCH2R/ltr/releases/download/v1.4.1/ltr-1.4.1-windows.zip)** · [릴리스 노트](https://github.com/CHOCH2R/ltr/releases/latest) · [검증 및 비교 기록](https://github.com/CHOCH2R/ltr/blob/main/VALIDATION.md) · [MIT 라이선스](https://github.com/CHOCH2R/ltr/blob/main/LICENSE)

![동시에 시작한 quick과 slow가 각각 약 1초와 5초 후에 끝납니다.](https://raw.githubusercontent.com/CHOCH2R/ltr/main/docs/wait-any.svg)

## 실행 및 재연결

감독 프로세스가 상태를 SQLite에 기록한 뒤 대기 중인 클라이언트에 알립니다. 도구 호출이 유지되는 동안 모델은 주기적으로 상태를 조회할 필요가 없습니다. 이미 종료된 Codex 대화는 LTR이 다시 시작할 수 없습니다.

[Windows · Codex · CSV · 2 × 12,000,000](../VALIDATION.md) · [pytest · 626](../bench/README.md)

## 설치

필수 환경: **Windows 10/11 (x64)**, **64비트 CPython 3.11+**(`py -3` 또는 `python.exe`), 로컬 NTFS 폴더.

1. ZIP 압축을 풀고 PowerShell에서 `.\install.cmd`를 실행하세요.
2. 터미널과 Codex를 완전히 재시작한 뒤 새 PowerShell에서 확인하세요.
   ```powershell
   ltr --version
   ltr --home
   ```
3. 신뢰하는 프로젝트에서 `$local-task-runner`를 호출하세요(Codex가 자동 선택할 수도 있습니다).

Git이 편하다면 PowerShell 한 줄로 끝:

```powershell
git clone --depth 1 --branch v1.4.1 https://github.com/CHOCH2R/ltr.git; if ($LASTEXITCODE -eq 0) { python -I -S -B .\ltr\install.py install }
```

소스에서 처음 설치할 때 기본값은 Codex입니다. 호스트 선택 옵션 [`.\install.cmd --host`](../README.md#global-codex-instructions)

기본 경로는 `%LOCALAPPDATA%\local-task-runner`이며 **사용자 PATH**에만 `bin`을 추가하고 [Codex 사용자 스킬 폴더](https://developers.openai.com/codex/skills/)에 NTFS 정션을 만듭니다(시스템 PATH, 저장소의 `AGENTS.md`, `config.toml`은 건드리지 않습니다). 다른 드라이브(`D:`/`E:`)에 설치하려면 압축을 푼 폴더에서 아래 명령을 대신 실행하세요(프로젝트 밖의 `;`·`%` 없는 새 개인 폴더를 지정하고 이후에도 같은 `--root` 사용):

```powershell
python -I -S -B install.py install --root "D:\MyTools\local-task-runner-user"
python -I -S -B install.py check   --root "D:\MyTools\local-task-runner-user"
```

## 두 작업의 병렬 실행

**빠른 안내** · [v1.4.1](../README.md#command-reference) · [`inspect` / `--param` / `--matrix` / `compare`](../README.md#repeated-experiments)

중간 결과는 세션이 유지될 때만 받으세요. 확실하지 않으면 `ltr run demo-1 example.json --brief`를 끝까지 실행하세요.

[`ltr exec BATCH -- PROGRAM`](../README.md#run-without-a-plan-file) · `--stages "a,b c"` · `wait_any BATCH --brief --limit 16` · `more:true` → `collect BATCH ID...` → `wait_any BATCH --brief` · `recover BATCH ID --results`

`ltr query`는 한 줄에 JSON 배열 하나를 읽습니다. 디렉터리를 바꿨다면 `ltr summary BATCH --brief`로 프로젝트를 확인한 뒤 `--expect-plan PLAN_ID`를 지정하세요.

`ltr host` · `host_job` · `LTR_HOME` · `fresh_artifacts: true` · `--match-file` · `checks_required` · `checks_passed`

`timed_out: true` → `3` · `active` / `batch_active` · `ltr cancel BATCH ID --wait --timeout 30`

**Codex에게 바로 시키기:**

> `$local-task-runner`로 `example.json`을 `demo-2` 배치로 돌려줘. 먼저 끝난 결과부터 확인하고 수령 처리하되, 대기는 도구 안에서 처리해 줘.

**PowerShell에서 직접 실행하기**(`example.json` 사본은 설치 폴더의 `app/`에도 있습니다):

```powershell
ltr submit demo-1 example.json --wait --brief --collect
ltr wait_any demo-1 --brief --collect
ltr summary demo-1 --brief
```

둘 다 이미 끝났다면 첫 대기에서 함께 반환됩니다. 같은 ID와 계획을 다시 제출하면 멱등하게 `duplicate:true`(동일 PID)를 돌려주므로, 새로 돌리려면 프로젝트 이름을 붙인 새 ID를 쓰세요.

## 명령어 레퍼런스

터미널에는 읽기 쉬운 텍스트가, 출력을 리디렉션하면 한 줄의 JSON이 표시됩니다. `--format text` 또는 `--format json`으로 형식을 지정하세요. 오류는 `stderr`로 출력됩니다. 설치 없이 소스에서 바로 돌릴 때는 `ltr` 대신 `python -I -S -B -X utf8 runner.py`를 사용하세요(기본 상태 폴더는 `.ltr`).

[명령 및 필드 참조 문서(영문) · 1.4.1](../README.md#command-reference)

```powershell
ltr run demo-3 example.json --brief
ltr summary demo-3 --brief
ltr run demo-3 --brief
```

첫 명령으로 배치를 시작합니다. 연결이 끊기면 두 번째 명령으로 상태를 확인하고 세 번째 명령으로 기존 배치를 다시 기다립니다. 작업은 재실행되지 않습니다.

`--brief`는 수신 확인 전에 `receipt.json`을 저장합니다. `verified`는 필수 검사를 통과한 작업 수입니다. 이 예제에는 필수 검사가 없습니다. 실패한 작업은 `ltr recover demo-3 ID`로 확인합니다.

`ltr gain`은 출력과 응답의 차이를 추정합니다. 측정값이 누락되면 `complete_subset`은 측정이 완료된 배치만 집계합니다. 표의 막대는 바이트 비율입니다. 모델 사용량은 내보낸 카운터를 `ltr usage`로 비교합니다.

`source_truncated:true`이면 원본 로그 일부가 보존되지 않았습니다. 검색 결과가 비어 있어도 오류 가능성은 남아 있습니다.

[`ltr audit` · `export` · `handoff` · `reconcile`](../README.md#verify-and-transfer-evidence) · [`gain`](../README.md#estimated-token-savings) · [`logs`](../README.md#read-a-log-excerpt) · [`usage`](../README.md#compare-observed-model-usage) · [Benchmark](../bench/README.md)

| 명령어 | 하는 일 |
|---|---|
| `ltr run BATCH [FILE] [--timeout SEC] [--brief \| --results]` | 제출 또는 재합류 후 끝까지 기다려 수령. 모두 성공 `0`, 실패/오류 `1`, `--timeout` 후에도 진행 중이거나 감독 프로세스 미확인 시 `3`. |
| `ltr summary BATCH [--brief \| --results]` | 결과를 소비하지 않고 전체 배치의 간결한 스냅샷 조회(감독 비정상 종료 감지 포함). |
| `ltr submit BATCH FILE [--wait]` | 배치 시작. `--wait`는 첫 완료 그룹까지 대기. ID는 하나의 계획에 고정됩니다. |
| `ltr wait_any BATCH [ID ...]` | 지정 작업(생략 시 배치 전체) 중 아무거나 하나 끝날 때까지 대기. |
| `ltr collect BATCH ID [ID ...]` | 완료된 작업을 원자적으로 수령 확인(최초 1회만 `new:true`). |
| `ltr cancel BATCH (ID ... \| --all)` | 대기/실행 중인 작업 취소 요청. 최종 상태는 대기로 확인하세요. |
| `ltr recover BATCH [ID ...]` | 수령 없이 전체 상태와 이력 조회(완료된 작업이 먼저 표시됨). |
| `ltr validate PLAN` | 계획 및 입력 파일 검증 (`inputs`) |
| `ltr list --active`, `ltr stats` | 실행 중인 배치와 소요 시간 확인 |
| `ltr gain --batch BATCH` | 토큰 절감량 추정 |
| `ltr logs BATCH ID --tail 20` | 로그 마지막 부분 확인 |
| `ltr prune --older-than 30d --dry-run` | 삭제 대상 미리 보기 |
| `ltr audit BATCH`, `ltr export BATCH --output FILE` | 증거 검증 및 내보내기 |
| `ltr handoff --project NAME --output FILE`, `ltr reconcile FILE` | 프로젝트 인계 및 변경 사항 확인 |
| `ltr cancel BATCH ID --grace 15 --wait` | 취소 요청 후 종료 대기 * |

\* v1.4.1 · `.\install.cmd --host codex` / `antigravity` / `claude` / `all` / `cli` · `audit --strict` · `cancel --wait`

`limits.json` · 공유 리소스 한도 설정 (`cpu_slots`, `memory_mb`, `resources`).

- `run`과 `exec`을 제외한 종료 코드 `0`은 요청 처리 완료만 의미하므로 각 작업의 `state`를 꼭 확인하세요.
- `submit --wait`과 `wait_any`는 `--merge-ms`(기본 `200`)로 근접 완료를 묶어 줍니다. 모든 대기는 `--timeout`(초)을 지원합니다(`timed_out:true`는 클라이언트 대기만 종료).
- ID: `a-z`, `0-9`, `_`, `-` 조합 1~64자(영문 소문자 또는 숫자 시작).

### 선택적 구조화 결과 (`result`)

작업이 UTF-8 JSON 리포트를 직접 남긴다면 `"result": "result.json", "artifacts": {"out/report.json": null}`을 선언하세요.

```json
{"status":"success","metrics":{"rows":304},"checks":{"complete":true},"artifacts":["out/report.json"]}
```

필수는 `status`(`"success"`)뿐입니다. `cwd` 내부의 새 상대 경로(링크 불가)여야 하며 최대 64 KiB, 유한 수치 `metrics` 128개, 불리언 `checks`(전부 `true`) 128개까지 허용됩니다. 검증 실패 시 `invalid_result`가 되어 후속 작업을 막습니다. `run --results` · `summary --results` · `recover BATCH ID --results`

## 나만의 계획 작성하기

UTF-8 JSON 파일을 저장하거나 `-`로 표준 입력을 사용하세요. 실행 순서는 `after`가 결정합니다.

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

- **실행(`argv`, `cwd`, `env`):** `argv`는 셸을 거치지 않고 배열로 직접 실행합니다(스크립트는 인터프리터 명시). `stdin`은 닫힙니다. `env`는 문자열 값만 허용하며, `TEMP`, `TMP`, `TMPDIR`는 작업별 `t-ID/tmp`로 격리되어 종료 후 삭제됩니다(`temp_retained:true`는 잔여 파일 표시).
- **의존성 및 사람 개입:** `after` 선행 작업이 모두 `succeeded`여야 실행됩니다(아니면 `blocked`). 0이 아닌 `decision_exit`(예: `42`)는 `needs_input`을 반환합니다.
- **병렬·메모리·타임아웃·로그·디스크:** 1~256개 작업, `parallel` 기본 2(최대 32), 예산 4096 MiB(작업당 기본 2048 MiB). Job Object가 전체 프로세스 트리의 커밋 메모리를 제한합니다(`memory_limit_hit:true`는 진단 신호). 기본 `timeout` 86,400초이며 종료/취소/시간 초과 시 하위 프로세스를 모두 회수합니다. `artifacts`는 `cwd` 내 상대 경로(`null` 또는 소문자 SHA-256). 로그는 스트림당 16 MiB 한도로, 기본 `truncate`는 앞부분과 마지막 64 KiB를 유지(`stdout_log`, `stdout_bytes`, `stdout_truncated` 및 `stderr_*`)하고, `terminate`는 `log_limit`으로 중단합니다. 여유 공간이 `reserve_mb`(기본 256 MiB) 미만이면 해당 작업을 멈춥니다.

## 복구와 보안 경계

감독 프로세스는 Win32 이벤트를 보내기 **전에** SQLite에 커밋하며, 대기 클라이언트도 2초마다 로컬 상태를 재확인합니다. `ltr --home`으로 상태 디렉터리를 확인(`LTR_HOME`으로 변경 가능)하고 로그는 `b-BATCH/t-ID/`에서 확인하세요.

1. 터미널을 닫았나요? `ltr recover BATCH` 후 진행 중이면 `ltr wait_any BATCH` 또는 `ltr run BATCH`.
2. 감독 프로세스가 죽으면 Windows가 프로세스 트리를 회수하고 미완료 작업은 `interrupted`가 됩니다. `cleanup_error`나 `owner_unverified`가 보이면 재시도 전에 프로세스와 부작용을 먼저 확인하세요.
3. SQLite를 삭제하면 중복 실행 방지 기록도 사라집니다.

> **보안 경계:** 작업은 사용자 권한과 환경을 그대로 물려받습니다. Job Object는 자원·수명 관리 도구일 뿐 악성 코드를 막는 샌드박스가 **아닙니다**. 계획에 비밀 키를 넣지 말고 로그는 신뢰할 수 없는 데이터로 취급하세요.

## 확인, 업데이트, 제거

진행 중인 배치를 마친 뒤 소스 폴더에서 아래 중 **하나**를 실행하세요(커스텀 경로였다면 동일한 `--root` 추가):

```powershell
python -I -S -B install.py check
python -I -S -B install.py install
python -I -S -B install.py uninstall
```

제거하면 관리 파일·`PATH`·스킬 정션만 지우고 상태 이력과 마커는 남겨 둡니다. 실행 후 터미널과 Codex를 다시 여세요. Windows 실제 프로세스 테스트 실행:

```powershell
python -B -m unittest -v test_runner test_install
```

[이슈 제보 또는 활용 사례 공유](https://github.com/CHOCH2R/ltr/issues/new) · [SKILL.md](https://github.com/CHOCH2R/ltr/blob/main/.agents/skills/local-task-runner/SKILL.md) · [example.json](https://github.com/CHOCH2R/ltr/blob/main/example.json)
