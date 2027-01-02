# Local Task Runner (`ltr`)

[English](https://github.com/CHOCH2R/ltr/blob/main/README.md) · [简体中文](https://github.com/CHOCH2R/ltr/blob/main/docs/README.zh-CN.md) · [हिन्दी](https://github.com/CHOCH2R/ltr/blob/main/docs/README.hi.md) · **Español** · [العربية](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ar.md) · [Français](https://github.com/CHOCH2R/ltr/blob/main/docs/README.fr.md) · [বাংলা](https://github.com/CHOCH2R/ltr/blob/main/docs/README.bn.md) · [Português (Brasil)](https://github.com/CHOCH2R/ltr/blob/main/docs/README.pt-BR.md) · [Bahasa Indonesia](https://github.com/CHOCH2R/ltr/blob/main/docs/README.id.md) · [اردو](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ur.md) · [Русский](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ru.md) · [Deutsch](https://github.com/CHOCH2R/ltr/blob/main/docs/README.de.md) · [日本語](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ja.md) · [한국어](https://github.com/CHOCH2R/ltr/blob/main/docs/README.ko.md)

**Ejecución local de tareas en Windows y recuperación de resultados**

LTR coordina compilaciones, pruebas, procesos de datos y simulaciones. Las tareas independientes se ejecutan en paralelo. Cada etapa posterior espera a que se cumplan sus requisitos. La línea de comandos y la habilidad de Codex comparten el registro local.

**[Descargar para Windows · v1.4.2](https://github.com/CHOCH2R/ltr/releases/download/v1.4.2/ltr-1.4.2-windows.zip)** · [Notas de la versión](https://github.com/CHOCH2R/ltr/releases/latest) · [Pruebas y validación](https://github.com/CHOCH2R/ltr/blob/main/VALIDATION.md) · [Licencia MIT](https://github.com/CHOCH2R/ltr/blob/main/LICENSE)

![Ambas tareas arrancan juntas. quick termina en ~1 s y slow sigue hasta los 5 s.](https://raw.githubusercontent.com/CHOCH2R/ltr/main/docs/wait-any.svg)

## Ejecución y recuperación

El supervisor guarda el estado en SQLite y avisa al cliente que espera. Mientras la llamada siga abierta, el modelo puede evitar consultas periódicas. LTR no puede reactivar una conversación de Codex ya finalizada.

[Windows · Codex · CSV · 2 × 12,000,000](../VALIDATION.md) · [pytest · 626](../bench/README.md)

## Instalación

Requiere **Windows 10/11 (x64)**, **CPython 3.11+ de 64 bits** (`py -3` o `python.exe`) y una carpeta NTFS local.

1. Tras extraer el ZIP, ejecute `.\install.cmd` en PowerShell.
2. Reinicia por completo la terminal y Codex, y verifica en una nueva ventana de PowerShell:
   ```powershell
   ltr --version
   ltr --home
   ```
3. En cualquier proyecto de confianza, invoca `$local-task-runner` en Codex (o deja que Codex elija la skill automáticamente).

¿Prefieres Git? Una sola línea en PowerShell:

```powershell
git clone --depth 1 --branch v1.4.2 https://github.com/CHOCH2R/ltr.git; if ($LASTEXITCODE -eq 0) { python -I -S -B .\ltr\install.py install }
```

La primera instalación desde el código fuente elige Codex por defecto. Para seleccionar otro entorno, usa [`.\install.cmd --host`](../README.md#global-codex-instructions)

Por defecto se instala en `%LOCALAPPDATA%\local-task-runner`, añade `bin` al `PATH` de **usuario** y enlaza el directorio de [skills de usuario de Codex](https://developers.openai.com/codex/skills/) mediante una unión NTFS. Nunca toca el `PATH` del sistema, el `AGENTS.md` del repositorio ni `config.toml`.

¿Quieres otra unidad (por ejemplo `D:` o `E:`)? Ejecuta esto **en su lugar** desde la carpeta descomprimida —elige una carpeta privada nueva fuera de tus repos (sin `;` ni `%`) y repite el mismo `--root` para verificar, actualizar o desinstalar:

```powershell
python -I -S -B install.py install --root "D:\MyTools\local-task-runner-user"
python -I -S -B install.py check   --root "D:\MyTools\local-task-runner-user"
```

## Dos tareas en paralelo

**Guía breve** · [v1.4.2](../README.md#command-reference) · [`inspect` / `--param` / `--matrix` / `compare`](../README.md#repeated-experiments)

Use eventos intermedios solo en sesiones persistentes. En caso de duda, mantenga `ltr run demo-1 example.json --brief` en ejecución hasta el final.

[`ltr exec BATCH -- PROGRAM`](../README.md#run-without-a-plan-file) · `--stages "a,b c"` · `wait_any BATCH --brief --limit 16` · `more:true` → `collect BATCH ID...` → `wait_any BATCH --brief` · `recover BATCH ID --results`

`ltr query` lee un array JSON por línea. Si cambias de directorio, comprueba el proyecto con `ltr summary BATCH --brief` antes de usar `--expect-plan PLAN_ID`.

`ltr host` · `host_job` · `LTR_HOME` · `fresh_artifacts: true` · `--match-file` · `checks_required` · `checks_passed`

`timed_out: true` → `3` · `active` / `batch_active` · `ltr cancel BATCH ID --wait --timeout 30`

**Pídeselo directo a Codex:**

> Usa `$local-task-runner` para ejecutar `example.json` como el lote `demo-2`. Revisa y confirma cada resultado conforme llegue y mantén la espera dentro de la herramienta.

**O pruébalo a mano en PowerShell** (también hay una copia de `example.json` dentro de `app/` en tu instalación):

```powershell
ltr submit demo-1 example.json --wait --brief --collect
ltr wait_any demo-1 --brief --collect
ltr summary demo-1 --brief
```

Si ambas tareas terminaron antes de consultar, la primera espera devuelve las dos juntas. Reenviar el mismo ID con el mismo plan es idempotente (`duplicate:true`, mismos PID); para una nueva corrida, usa otro ID. Añade el nombre de tu proyecto como prefijo para evitar choques entre proyectos.

## Comandos

La terminal muestra texto y la salida redirigida devuelve una línea JSON. Elige el formato con `--format text` o `--format json`. Los errores van a `stderr`. Si ejecutas desde el código fuente sin instalar, sustituye `ltr` por `python -I -S -B -X utf8 runner.py` (el estado por defecto cambia de `state` a `.ltr`).

[Referencia de comandos y campos en inglés · 1.4.2](../README.md#command-reference)

```powershell
ltr run demo-3 example.json --brief
ltr summary demo-3 --brief
ltr run demo-3 --brief
```

El primer comando inicia el lote. Si se interrumpe la sesión, el segundo consulta el estado y el tercero retoma la espera sin volver a ejecutar las tareas.

`--brief` guarda `receipt.json` antes de confirmar la recepción. `verified` solo cuenta las tareas que superaron las comprobaciones obligatorias. El ejemplo no exige ninguna. Para investigar un fallo, usa `ltr recover demo-3 ID`.

`ltr gain` estima la diferencia entre la salida y las respuestas. Si faltan datos, `complete_subset` incluye solo lotes con mediciones completas. Las barras de las tablas representan proporciones de bytes. `ltr usage` compara los contadores exportados del modelo.

Con `source_truncated:true` se perdió parte del registro original. Una búsqueda sin coincidencias no descarta un fallo.

[`ltr audit` · `export` · `handoff` · `reconcile`](../README.md#verify-and-transfer-evidence) · [`gain`](../README.md#estimated-token-savings) · [`logs`](../README.md#read-a-log-excerpt) · [`usage`](../README.md#compare-observed-model-usage) · [Benchmark](../bench/README.md)

| Comando | Qué hace |
|---|---|
| `ltr run BATCH [FILE] [--timeout SEG] [--brief \| --results]` | Envía o reconecta, espera todo y confirma. Sale con `0` si todo tuvo éxito, `1` ante fallo terminal o error de entrada, `3` si sigue activo tras `--timeout` o no se puede verificar el supervisor. |
| `ltr summary BATCH [--brief \| --results]` | Fotografía compacta del lote sin consumir resultados (con detección de caída del supervisor). |
| `ltr submit BATCH FILE [--wait]` | Inicia un lote. `--wait` bloquea hasta el primer grupo de resultados. Un ID queda atado a su plan. |
| `ltr wait_any BATCH [ID ...]` | Espera a que termine cualquiera de las tareas indicadas (o cualquiera del lote). |
| `ltr collect BATCH ID [ID ...]` | Confirma resultados terminados atómicamente. Solo la primera confirmación devuelve `new:true`. |
| `ltr cancel BATCH (ID ... \| --all)` | Solicita cancelar tareas en cola o en ejecución. Espera después para confirmar el estado final. |
| `ltr recover BATCH [ID ...]` | Lee el estado completo sin confirmar. Las tareas finalizadas aparecen primero. |
| `ltr validate PLAN` | Validar el plan y las entradas (`inputs`) |
| `ltr list --active`, `ltr stats` | Ver lotes activos y tiempos |
| `ltr gain --batch BATCH` | Estimar el ahorro de tokens |
| `ltr logs BATCH ID --tail 20` | Leer el final del registro |
| `ltr prune --older-than 30d --dry-run` | Previsualizar la limpieza |
| `ltr audit BATCH`, `ltr export BATCH --output FILE` | Verificar y exportar evidencias |
| `ltr handoff --project NAME --output FILE`, `ltr reconcile FILE` | Transferir el proyecto y comparar cambios |
| `ltr cancel BATCH ID --grace 15 --wait` | Solicitar la cancelación y esperar el fin * |

\* v1.4.2 · `.\install.cmd --host codex` / `antigravity` / `claude` / `all` / `cli` · `audit --strict` · `cancel --wait`

`limits.json` · Limita los recursos compartidos (`cpu_slots`, `memory_mb`, `resources`).

- En todos los comandos salvo `run` y `exec`, código `0` significa que la petición fue procesada; revisa siempre el campo `state` de cada tarea.
- `submit --wait` y `wait_any` admiten `--merge-ms` (por defecto `200`) para agrupar llegadas cercanas. Todas las esperas aceptan `--timeout` en segundos (`timed_out:true` solo corta la espera del cliente).
- Los resultados no confirmados siguen disponibles hasta `collect`. `drained:true` se refiere solo a las tareas seleccionadas. Consulta `batch_active` para saber si el lote sigue en ejecución.
- IDs: 1–64 caracteres (`a-z`, `0-9`, `_`, `-`), empezando por letra o número.

### Resultados estructurados opcionales (`result`)

Si una tarea escribe un informe JSON propio (por ejemplo `result.json`), declara `"result": "result.json"` para validarlo y guardarlo al terminar. Ejemplo para una tarea con `"artifacts": {"out/report.json": null}`:

```json
{"status":"success","metrics":{"rows":304},"checks":{"complete":true},"artifacts":["out/report.json"]}
```

Solo `status` (`"success"`) es obligatorio. La ruta debe ser relativa, única, sin enlaces dentro de `cwd` y no existir antes de arrancar. Límite de 64 KiB, hasta 128 métricas numéricas finitas y 128 `checks` booleanos (todos `true`), claves de 1–64 caracteres (`a-z`, `A-Z`, `0-9`, `_`, `.`, `-`). Cualquier campo duplicado, desconocido, check fallido o artefacto no declarado produce `invalid_result` y bloquea dependientes. Los artefactos del plan se validan aparte. `run --results` · `summary --results` · `recover BATCH ID --results`

## Diseña tu propio plan

Guarda un JSON en UTF-8 o usa `-` para leer de stdin. `after` indica el orden de ejecución.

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

- **Ejecución (`argv`, `cwd`, `env`):** `argv` lanza el ejecutable directamente como array (usa un intérprete explícito para scripts). `cwd` es relativo al directorio de envío; las rutas relativas de ejecutables se resuelven dentro de `cwd`, y los nombres simples solo buscan en entradas absolutas del `PATH`. `stdin` va cerrado. `env` sobrescribe variables de texto; `TEMP`, `TMP` y `TMPDIR` se gestionan aparte en `t-ID/tmp` y se limpian al salir (`temp_retained:true` avisa si quedó algo).
- **Dependencias y decisiones humanas:** Solo `succeeded` desbloquea tareas en `after` (si no, quedan `blocked`). Un `decision_exit` distinto de cero (ej. `42`) devuelve `needs_input`; tras decidir, envía los siguientes pasos aprobados en un nuevo lote.
- **Capacidad y memoria:** 1–256 tareas por lote, `parallel` por defecto `2` (máx. `32`), presupuesto de memoria por defecto `4096` MiB (máx. `2048` MiB por tarea por defecto). Windows Job Objects limita la memoria comprometida del árbol completo; `memory_limit_hit:true` es una señal diagnóstica (su ausencia no descarta falta de memoria).
- **Tiempos límite y limpieza:** `timeout` por defecto `86400` s. Al salir el proceso raíz, agotar tiempo o cancelar, Windows cierra todos los descendientes. Mantén vivo el proceso raíz mientras sus hijos trabajen.
- **Artefactos:** Rutas relativas dentro de `cwd`. `null` exige archivo no vacío; un SHA-256 en minúsculas verifica bytes exactos (incluso archivos vacíos). Fallos dan `invalid_artifact`.
- **Logs:** Tope por defecto de `16` MiB por flujo. Con `log_overflow: "truncate"` (por defecto) sigue drenando la tubería y conserva el inicio y los últimos 64 KiB, devolviendo `stdout_log`, `stdout_bytes`, `stdout_truncated` (y `stderr_*`). Usa `"terminate"` para detener la tarea con `log_limit`.
- **Disco:** Comprueba espacio libre ~1 vez por segundo; bajo `reserve_mb` (por defecto `256` MiB) detiene las tareas afectadas.

## Recuperación y modelo de seguridad

Cada lote tiene un supervisor que confirma resultados en SQLite **antes** de emitir un evento Win32, y los clientes también verifican localmente cada 2 segundos. `ltr --home` muestra la carpeta de estado (`LTR_HOME` permite sobrescribirla con una ruta privada absoluta); los logs están en `b-BATCH/t-ID/`.

1. **¿Se cerró la terminal?** Corre `ltr recover BATCH` y luego `ltr wait_any BATCH` (o `ltr run BATCH`) si queda trabajo activo.
2. **¿Murió el supervisor?** Windows limpia todos los procesos hijos y la siguiente consulta marca las tareas pendientes como `interrupted`. Ante `cleanup_error` u `owner_unverified`, revisa procesos y efectos secundarios antes de reintentar.
3. **Entrega vs. efecto externo:** `received` marca la primera lectura; `consumed` marca `collect`. Borrar la base SQLite elimina la protección contra duplicados.

> **Seguridad:** Las tareas heredan tus permisos y entorno. Los Job Objects controlan recursos y ciclo de vida, **no** son un sandbox contra código hostil. Ejecuta solo planes autorizados, no pongas secretos en el JSON y trata los logs como datos no confiables.

## Comprobar, actualizar o desinstalar

Termina o cancela primero las tareas activas y ejecuta **uno** de estos comandos desde el código fuente (añade el mismo `--root` si personalizaste la ruta):

```powershell
python -I -S -B install.py check
python -I -S -B install.py install
python -I -S -B install.py uninstall
```

Desinstalar borra los binarios gestionados, la entrada en `PATH` y el enlace de la skill, conservando el historial de estado y el marcador. Reinicia tu terminal y Codex. Si `ltr` no aparece, revisa `Get-Command ltr -All` o ejecuta `bin\ltr.exe` directamente.

Pruebas en Windows con procesos reales:

```powershell
python -B -m unittest -v test_runner test_install
```

[Reportar un problema o compartir un caso de uso](https://github.com/CHOCH2R/ltr/issues/new) · [SKILL.md](https://github.com/CHOCH2R/ltr/blob/main/.agents/skills/local-task-runner/SKILL.md) · [example.json](https://github.com/CHOCH2R/ltr/blob/main/example.json)
