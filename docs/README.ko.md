# Local Task Runner (`ltr`)

[English](https://github.com/CHOCH2R/local-task-runner/blob/main/README.md) · [简体中文](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.zh-CN.md) · [हिन्दी](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.hi.md) · [Español](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.es.md) · [العربية](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ar.md) · [Français](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.fr.md) · [বাংলা](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.bn.md) · [Português (Brasil)](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.pt-BR.md) · [Bahasa Indonesia](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.id.md) · [اردو](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ur.md) · [Русский](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ru.md) · [Deutsch](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.de.md) · [日本語](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ja.md) · **한국어**

**Windows에서 오래 걸리는 명령을 AI 에이전트가 몇 초마다 폴링하며 토큰을 태우는 일은 이제 그만.**  
빌드, 테스트, 시뮬레이션 배치를 한 번에 던지고 먼저 끝난 작업부터 바로 처리하세요. 터미널을 닫아도 결과는 하나도 사라지지 않습니다. 단독 CLI(`ltr`)로도, OpenAI Codex 스킬로도 깔끔하게 동작합니다.

**[Windows용 다운로드 · v1.3.0](https://github.com/CHOCH2R/local-task-runner/releases/download/v1.3.0/local-task-runner-1.3.0-windows.zip)** · [릴리스 노트](https://github.com/CHOCH2R/local-task-runner/releases/latest) · [검증 및 비교 기록](https://github.com/CHOCH2R/local-task-runner/blob/main/VALIDATION.md) · [MIT 라이선스](https://github.com/CHOCH2R/local-task-runner/blob/main/LICENSE)

![동시에 시작한 quick과 slow가 각각 약 1초와 5초 후에 끝납니다.](https://raw.githubusercontent.com/CHOCH2R/local-task-runner/main/docs/wait-any.svg)

## 왜 만들었을까?

AI 코딩 에이전트로 Windows의 무거운 로컬 작업(컴파일, FPGA 합성, 대규모 테스트, 시뮬레이션)을 돌리다 보면 두 가지가 금방 거슬립니다.

1. **폴링 세금.** 짧은 셸 타임아웃 때문에 몇 초마다 제어권이 모델로 돌아오고, *"끝났어?"* 한 마디 묻자고 전체 컨텍스트를 매번 다시 전송합니다.
2. **연약한 터미널 상태.** 창을 닫거나 세션이 끊기면 뭐가 끝났는지, 백그라운드에 좀비 프로세스가 남았는지, 다시 돌려도 안전한지 알 길이 없습니다.

`ltr`은 담백하고 단단한 기본기로 이를 해결합니다. **배치마다 끝나면 스스로 종료되는 경량 Python 감독 프로세스, 프로세스 트리 전체를 묶는 Windows Job Object, 영구 저장을 위한 SQLite.** 상주 데몬, 열린 포트, 외부 패키지, 관리자 권한, API 키 모두 필요 없습니다.

> **솔직한 한계:** 프로세스 하나만 기다릴 거라면 일반 PowerShell도 할 수 있습니다([로컬 비교](https://github.com/CHOCH2R/local-task-runner/blob/main/VALIDATION.md)에서 둘 다 동일한 14개 테스트를 대기 중 과금 응답 0건으로 마쳤습니다). `ltr`의 진짜 가치는 **의존성 DAG, `wait_any`, 다른 터미널에서의 복구, 중복 제출 방지, 확실한 프로세스 트리 정리**에 있습니다. 호스트가 허용하면 스킬이 하나의 긴 도구 호출 안에서 계속 기다리지만, 턴이 끝난 뒤 유휴 Codex 대화를 자동으로 깨울 수는 없습니다.

## 30초 설치

필수 환경: **Windows 10/11 (x64)**, **64비트 CPython 3.11+**(`py -3` 또는 `python.exe`), 로컬 NTFS 폴더.

1. ZIP을 풀고 일반 사용자 계정에서 **`install.cmd`**를 더블클릭합니다.
2. 터미널과 Codex를 완전히 재시작한 뒤 새 PowerShell에서 확인하세요.
   ```powershell
   ltr --version
   ltr --home
   ```
3. 신뢰하는 프로젝트에서 `$local-task-runner`를 호출하세요(Codex가 자동 선택할 수도 있습니다).

Git이 편하다면 PowerShell 한 줄로 끝:

```powershell
git clone --depth 1 --branch v1.3.0 https://github.com/CHOCH2R/local-task-runner.git; if ($LASTEXITCODE -eq 0) { python -I -S -B .\local-task-runner\install.py install }
```

현재 소스의 설치 프로그램은 사용자 전역 Codex 지침을 자동으로 업데이트합니다. [LTR](../README.md#global-codex-instructions)

기본 경로는 `%LOCALAPPDATA%\local-task-runner`이며 **사용자 PATH**에만 `bin`을 추가하고 [Codex 사용자 스킬 폴더](https://developers.openai.com/codex/skills/)에 NTFS 정션을 만듭니다(시스템 PATH, 저장소의 `AGENTS.md`, `config.toml`은 건드리지 않습니다). 다른 드라이브(`D:`/`E:`)에 설치하려면 압축을 푼 폴더에서 아래 명령을 대신 실행하세요(프로젝트 밖의 `;`·`%` 없는 새 개인 폴더를 지정하고 이후에도 같은 `--root` 사용):

```powershell
python -I -S -B install.py install --root "D:\MyTools\local-task-runner-user"
python -I -S -B install.py check   --root "D:\MyTools\local-task-runner-user"
```

## 5초 맛보기

[동봉된 예제](https://github.com/CHOCH2R/local-task-runner/blob/main/example.json)에서는 `quick`(약 1초)과 `slow`(약 5초)가 동시에 출발합니다. `quick`이 끝나자마자 `submit --wait`가 결과를 돌려주고, 그사이 `slow`는 뒤에서 계속 돕니다. 창을 닫아도 `ltr recover demo-1`로 그대로 복구됩니다.

**Codex에게 바로 시키기:**

> `$local-task-runner`로 `example.json`을 `demo-2` 배치로 돌려줘. 먼저 끝난 결과부터 확인하고 수령 처리하되, 대기는 도구 안에서 처리해 줘.

**PowerShell에서 직접 실행하기**(`example.json` 사본은 설치 폴더의 `app/`에도 있습니다):

```powershell
ltr submit demo-1 example.json --wait
ltr collect demo-1 quick
ltr wait_any demo-1
ltr collect demo-1 slow
ltr recover demo-1
```

둘 다 이미 끝났다면 첫 대기에서 함께 반환됩니다. 같은 ID와 계획을 다시 제출하면 멱등하게 `duplicate:true`(동일 PID)를 돌려주므로, 새로 돌리려면 프로젝트 이름을 붙인 새 ID를 쓰세요.

## 명령어 레퍼런스

터미널에는 읽기 쉬운 텍스트가, 출력을 리디렉션하면 한 줄의 JSON이 표시됩니다. `--format text` 또는 `--format json`으로 형식을 지정하세요. 오류는 `stderr`로 출력됩니다. 설치 없이 소스에서 바로 돌릴 때는 `ltr` 대신 `python -B runner.py`를 사용하세요(기본 상태 폴더는 `.ltr`).

[명령 및 필드 참조 문서(영문) · 1.3](../README.md#command-reference)

가장 단순한 원스톱 실행은 `ltr run demo-3 example.json`입니다. 제출부터 모든 분기 완료 대기, 원자적 수령, 요약까지 한 번에 끝냅니다. 연결이 끊겼다면 `ltr summary demo-3`로 현황을 보고 계획 파일 없이 `ltr run demo-3`으로 다시 합류하세요(새 작업은 절대 시작하지 않습니다). 배치당 컨슈머는 하나만 두세요.

| 명령어 | 하는 일 |
|---|---|
| `ltr run BATCH [FILE] [--timeout SEC] [--results]` | 제출 또는 재합류 후 끝까지 기다려 수령. 모두 성공 `0`, 실패/오류 `1`, `--timeout` 후에도 진행 중이거나 감독 프로세스 미확인 시 `3`. |
| `ltr summary BATCH [--results]` | 결과를 소비하지 않고 전체 배치의 간결한 스냅샷 조회(감독 비정상 종료 감지 포함). |
| `ltr submit BATCH FILE [--wait]` | 배치 시작. `--wait`는 첫 완료 그룹까지 대기. ID는 하나의 계획에 고정됩니다. |
| `ltr wait_any BATCH [ID ...]` | 지정 작업(생략 시 배치 전체) 중 아무거나 하나 끝날 때까지 대기. |
| `ltr collect BATCH ID [ID ...]` | 완료된 작업을 원자적으로 수령 확인(최초 1회만 `new:true`). |
| `ltr cancel BATCH (ID ... \| --all)` | 대기/실행 중인 작업 취소 요청. 최종 상태는 대기로 확인하세요. |
| `ltr recover BATCH [ID ...]` | 수령 없이 전체 상태와 이력 조회(완료된 작업이 먼저 표시됨). |

- `run`을 제외한 종료 코드 `0`은 요청 처리 완료만 의미하므로 각 작업의 `state`를 꼭 확인하세요.
- `submit --wait`과 `wait_any`는 `--merge-ms`(기본 `200`)로 근접 완료를 묶어 줍니다. 모든 대기는 `--timeout`(초)을 지원합니다(`timed_out:true`는 클라이언트 대기만 종료).
- ID: `a-z`, `0-9`, `_`, `-` 조합 1~64자(영문 소문자 또는 숫자 시작).

### 선택적 구조화 결과 (`result`)

작업이 UTF-8 JSON 리포트를 직접 남긴다면 `"result": "result.json"`을 선언하세요.

```json
{"status":"success","metrics":{"rows":304},"checks":{"complete":true},"artifacts":["out/report.json"]}
```

필수는 `status`(`"success"`)뿐입니다. `cwd` 내부의 새 상대 경로(링크 불가)여야 하며 최대 64 KiB, 유한 수치 `metrics` 128개, 불리언 `checks`(전부 `true`) 128개까지 허용됩니다. 검증 실패 시 `invalid_result`가 되어 후속 작업을 막습니다. 저장된 스냅샷은 `run --results` / `summary --results`를 명시할 때만 포함됩니다.

## 나만의 계획 작성하기

UTF-8 JSON으로 저장(또는 `-`로 stdin 입력)하고 선행 작업을 먼저 선언하세요.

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

[이슈 제보 또는 활용 사례 공유](https://github.com/CHOCH2R/local-task-runner/issues/new) · [SKILL.md](https://github.com/CHOCH2R/local-task-runner/blob/main/.agents/skills/local-task-runner/SKILL.md) · [example.json](https://github.com/CHOCH2R/local-task-runner/blob/main/example.json)
