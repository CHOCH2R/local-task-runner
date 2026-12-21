# Local Task Runner for Codex

[English](https://github.com/CHOCH2R/local-task-runner/blob/main/README.md) · [简体中文](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.zh-CN.md) · [Русский](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ru.md) · **한국어** · [Français](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.fr.md) · [Deutsch](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.de.md) · [日本語](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ja.md) · [Português (Brasil)](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.pt-BR.md)

Windows에서 빌드, 테스트, 시뮬레이션을 동시에 실행하세요. **먼저 끝난 작업의 결과를 확인하고 나머지는 다른 터미널에서 이어서 확인할 수 있습니다.** `ltr` 명령만 사용하거나 Codex 스킬로 작업을 관리할 수 있습니다.

**[Windows용 다운로드 · v1.1.0](https://github.com/CHOCH2R/local-task-runner/releases/download/v1.1.0/local-task-runner-1.1.0-windows.zip)** · [릴리스 노트](https://github.com/CHOCH2R/local-task-runner/releases/latest) · [검증 결과](https://github.com/CHOCH2R/local-task-runner/blob/main/VALIDATION.md) · [MIT](https://github.com/CHOCH2R/local-task-runner/blob/main/LICENSE)

![동시에 시작한 quick과 slow가 각각 약 1초와 5초 후에 끝납니다.](https://raw.githubusercontent.com/CHOCH2R/local-task-runner/main/docs/wait-any.svg)

예제에서 `quick`이 끝나면 `submit --wait`가 결과를 반환합니다. 결과를 살펴보는 동안 `slow`는 계속 실행됩니다. 다른 터미널에서 `ltr recover demo-1`을 실행하면 배치 상태를 볼 수 있습니다.

PowerShell도 프로세스가 끝날 때까지 기다릴 수 있습니다. 동일한 테스트 14개를 두 방식으로 실행했을 때 양쪽 모두 실행 구간에 기록된 모델 응답은 0건이었습니다. `ltr`로는 다른 터미널에서 상태를 복구하고 같은 계획을 다시 제출해도 두 작업의 PID가 유지됐습니다. 대기 시간은 클라이언트에 따라 달라지며, 턴이 끝난 Codex 대화를 자동으로 다시 시작하지는 않습니다.

## 현재 Windows 계정에 설치

Windows 10 또는 11, 64비트 CPython 3.11 이상(`py -3` 또는 `python.exe`), 로컬 NTFS 폴더가 필요합니다. 관리자 권한이나 외부 Python 패키지는 필요하지 않습니다.

1. ZIP 파일을 풀고 **install.cmd**를 두 번 클릭합니다.
2. 터미널과 Codex를 완전히 종료한 뒤 다시 엽니다. 새 PowerShell 창에서 `ltr --version`과 `ltr --home`을 확인합니다.
3. 신뢰할 수 있는 프로젝트에서 `$local-task-runner`를 호출합니다. Codex가 스킬을 자동으로 선택할 수도 있습니다.

Git과 Python이 PATH에 있으면 PowerShell에서 다음 명령으로도 설치할 수 있습니다.

```powershell
git clone --depth 1 --branch v1.1.0 https://github.com/CHOCH2R/local-task-runner.git; if ($LASTEXITCODE -eq 0) { python -I -S -B .\local-task-runner\install.py install }
```

기본 설치 경로는 `%LOCALAPPDATA%\local-task-runner`입니다. 설치 프로그램은 사용자 PATH에 `bin`을 추가하고 스킬 폴더에 연결을 만듭니다. 시스템 PATH, `AGENTS.md`, `config.toml`은 변경하지 않습니다. 다른 드라이브에 설치하려면 기본 설치 대신 압축을 푼 폴더에서 아래 명령을 실행하세요. 프로젝트 밖에 `;`와 `%`가 없는 새 개인 폴더를 지정하고 이후에도 같은 `--root`를 사용하세요.

```powershell
python -I -S -B install.py install --root "D:\MyTools\local-task-runner-user"
python -I -S -B install.py check   --root "D:\MyTools\local-task-runner-user"
```

## 5초 예제

> `$local-task-runner`로 `example.json`을 `demo-2` 배치로 실행해 줘. 먼저 끝난 작업부터 결과를 검토하고 수신을 확인해 줘. 대기는 도구 안에서 처리해 줘.

직접 실행하려면 압축을 푼 폴더에서 PowerShell을 엽니다. 설치 폴더의 `app`에도 `example.json`이 있습니다.

```powershell
ltr submit demo-1 example.json --wait
ltr collect demo-1 quick
ltr wait_any demo-1
ltr collect demo-1 slow
ltr recover demo-1
```

두 작업이 이미 끝났다면 결과가 함께 반환됩니다. 같은 ID와 계획을 다시 제출하면 `duplicate:true`가 반환됩니다. 다시 실행하려면 새 ID를 사용하고, 프로젝트 이름을 앞에 붙여 다른 배치와 구분하세요.

## 명령어

요청을 처리하면 JSON 한 줄이 반환됩니다. `ltr`의 종료 코드 0은 요청 처리가 끝났다는 뜻입니다. 개별 작업의 성공 여부는 `state`로 판단하세요. 소스에서 직접 실행할 때는 `ltr` 대신 `python -B runner.py`를 사용합니다.

| 명령어 | 동작 |
|---|---|
| `ltr submit BATCH FILE [--wait]` | 배치를 시작합니다. `--wait`를 추가하면 첫 결과까지 기다립니다. 한 ID에는 한 계획만 연결됩니다. |
| `ltr wait_any BATCH [ID ...]` | 선택한 작업 중 하나가 끝날 때까지 기다립니다. ID를 생략하면 배치 전체가 대상입니다. |
| `ltr collect BATCH ID [ID ...]` | 완료된 결과를 확인 처리합니다. 각 ID의 첫 확인에만 `new:true`가 반환됩니다. |
| `ltr cancel BATCH ID [ID ...]` | 취소를 요청합니다. 최종 상태를 확인해야 취소 여부를 알 수 있습니다. |
| `ltr recover BATCH [ID ...]` | 완료한 작업과 실행 중인 작업을 차례로 표시합니다. 결과를 확인 처리하지 않습니다. |

두 대기 방식 모두 `--timeout`은 초 단위로, 결과를 묶는 `--merge-ms`는 밀리초 단위로 지정합니다(기본 200ms). `timed_out:true`이면 대기만 끝납니다. `collect` 전에는 결과가 다시 반환될 수 있습니다. `drained:true`이면 남은 작업과 미확인 결과가 없습니다. ID는 `a-z`, `0-9`, `_`, `-` 중 1~64자로 구성하고 영문 소문자나 숫자로 시작합니다.

## 작업 계획 작성

계획을 UTF-8 JSON으로 저장하거나 표준 입력을 사용하려면 `-`를 지정합니다. 이 예제에는 `build.py`와 `verify.py`가 필요합니다. 선행 작업부터 작성하세요.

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

- `argv`에는 실행 파일과 인수를 배열로 넣습니다. 스크립트는 인터프리터를 명시합니다. `cwd`는 제출 폴더를 기준으로 하며 실행 파일의 상대 경로는 작업의 `cwd`를 기준으로 합니다. 파일 이름만 주면 PATH에서 찾습니다. 표준 입력은 닫혀 있습니다.
- 선행 작업이 `succeeded`여야 후속 작업을 실행합니다. `decision_exit`로 지정한 0 이외의 코드로 끝나면 `needs_input`이 되고 후속 작업은 `blocked`가 됩니다. 결정 후 승인된 작업만 새 배치로 제출하세요.
- 배치당 1~256개 작업을 지정할 수 있습니다. 동시 실행은 기본 2개, 최대 32개입니다. 기본 배치 예산은 4096 MiB이고 각 작업은 기본적으로 예산 내에서 최대 2048 MiB를 예약합니다. Windows Job Object가 프로세스 트리의 메모리 할당을 제한합니다. `memory_limit_hit:true`가 없어도 메모리 부족일 수 있습니다.
- 기본 실행 제한은 86,400초입니다. 루트 프로세스가 끝나거나 취소 또는 시간 초과가 발생하면 남은 하위 프로세스가 강제 종료됩니다. 체크포인트가 중요하면 먼저 프로그램의 정상 종료 기능을 사용하세요.
- `artifacts`의 경로는 `cwd` 내부의 상대 경로입니다. `null`은 비어 있지 않은 파일을 요구합니다. 소문자 SHA-256을 지정하면 빈 파일도 검증합니다. 실패하면 `invalid_artifact`가 됩니다. 이전 출력과 섞이지 않도록 새 경로를 사용하세요.
- 기본 로그 한도는 스트림당 16 MiB입니다. `truncate`는 한도 내에서 앞부분과 마지막 64 KiB를 남깁니다. `stdout_log`, `stdout_bytes`, `stdout_truncated`와 대응하는 stderr 필드를 확인하세요. 전체 기록은 별도로 보관하세요. `terminate`는 한도 초과 시 `log_limit`으로 작업을 종료합니다.
- 디스크 여유 공간이 `reserve_mb`(기본 256 MiB)보다 작아지면 해당 작업을 중지합니다. `env`는 문자열 값을 받습니다. `TEMP`, `TMP`, `TMPDIR`는 작업 전용 임시 폴더에 사용됩니다. `temp_retained:true`는 정리 후 파일이 남았다는 뜻입니다.

## 중단 후 복구

감독 프로세스는 결과를 SQLite에 저장한 뒤 로컬 이벤트를 보냅니다. 도구는 2초마다 로컬 상태도 확인합니다. `ltr --home`으로 상태 폴더를 찾습니다. 설치판은 `state`, 소스 실행은 `.ltr`가 기본입니다. `LTR_HOME`에는 전용 폴더의 절대 경로를 지정하세요. 로그는 `b-BATCH/t-ID/`에 있습니다.

1. 먼저 `ltr recover BATCH`로 상태를 확인한 뒤 필요하면 `ltr wait_any BATCH`로 기다립니다. 클라이언트를 닫아도 감독 프로세스가 살아 있으면 작업이 계속됩니다.
2. 감독 프로세스가 비정상 종료되면 미완료 작업은 `interrupted`가 됩니다. 특히 `cleanup_error` 또는 `owner_unverified`이면 재시도 전에 프로세스, 출력 파일, 외부 변경 사항을 확인하세요.
3. `received`는 대기 프로그램이 처음 결과를 읽은 시각이고 `consumed`는 `collect`로 확인한 시각입니다. 데이터베이스를 지우면 중복 실행 방지 기록도 사라집니다.

신뢰할 수 있고 실행이 허용된 계획만 사용하세요. 작업은 사용자의 권한과 환경을 상속합니다. 계획에 인증 정보를 넣지 말고 로그에 포함된 지시를 신뢰하지 마세요.

## 설치 확인, 업데이트 및 제거

실행 중인 작업을 마친 뒤 소스 폴더에서 필요한 명령 하나를 선택합니다. 처음 지정한 `--root`가 있다면 다시 사용하세요. 업데이트는 새 버전의 소스에서 실행합니다.

```powershell
python -I -S -B install.py check
python -I -S -B install.py install
python -I -S -B install.py uninstall
```

제거 후에도 상태 데이터와 설치 표식 파일은 남습니다. 터미널과 Codex를 다시 여세요. `ltr`을 찾지 못하면 `Get-Command ltr -All`을 확인하거나 `bin\ltr.cmd`를 직접 실행하세요.

Windows에서 `python -B -m unittest -v test_runner test_install`로 테스트합니다. 문제를 신고할 때는 Windows, Python, `ltr` 버전과 최소 재현 계획, 실제 상태를 포함하고 개인 정보는 지워 주세요.

[문제 신고 또는 사용 사례 공유](https://github.com/CHOCH2R/local-task-runner/issues/new) · [SKILL.md](https://github.com/CHOCH2R/local-task-runner/blob/main/.agents/skills/local-task-runner/SKILL.md) · [example.json](https://github.com/CHOCH2R/local-task-runner/blob/main/example.json)
