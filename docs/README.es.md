# Local Task Runner (`ltr`)

[English](https://github.com/CHOCH2R/local-task-runner/blob/main/README.md) · [简体中文](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.zh-CN.md) · [हिन्दी](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.hi.md) · **Español** · [العربية](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ar.md) · [Français](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.fr.md) · [বাংলা](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.bn.md) · [Português (Brasil)](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.pt-BR.md) · [Bahasa Indonesia](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.id.md) · [اردو](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ur.md) · [Русский](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ru.md) · [Deutsch](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.de.md) · [日本語](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ja.md) · [한국어](https://github.com/CHOCH2R/local-task-runner/blob/main/docs/README.ko.md)

**Deja de quemar tokens haciendo que tu agente de IA haga polling cada pocos segundos en Windows.**  
Lanza de una vez un lote de compilaciones, pruebas o simulaciones, actúa en cuanto termine la primera tarea y cierra la terminal sin perder ni un solo resultado. Úsalo como CLI independiente (`ltr`) o como skill para OpenAI Codex.

**[Descargar para Windows · v1.3.0](https://github.com/CHOCH2R/local-task-runner/releases/download/v1.3.0/local-task-runner-1.3.0-windows.zip)** · [Notas de la versión](https://github.com/CHOCH2R/local-task-runner/releases/latest) · [Pruebas y validación](https://github.com/CHOCH2R/local-task-runner/blob/main/VALIDATION.md) · [Licencia MIT](https://github.com/CHOCH2R/local-task-runner/blob/main/LICENSE)

![Ambas tareas arrancan juntas. quick termina en ~1 s y slow sigue hasta los 5 s.](https://raw.githubusercontent.com/CHOCH2R/local-task-runner/main/docs/wait-any.svg)

## Por qué existe esto

Cuando ejecutas tareas locales lentas —compilaciones, síntesis FPGA, baterías de pruebas o simulaciones— desde un agente de IA, hay dos dolores clásicos:

1. **El impuesto del polling.** Los tiempos de espera cortos devuelven el control al modelo cada pocos segundos, reenviando todo el contexto solo para preguntar *"¿ya terminó?"*.
2. **Estado frágil en la terminal.** Si cierras la ventana o se corta la sesión a mitad de camino, pierdes la pista de qué acabó, qué procesos huérfanos siguen vivos y si es seguro reintentar.

`ltr` resuelve esto con piezas simples y a prueba de balas: **un supervisor ligero en Python por lote (que sale al terminar), Windows Job Objects para contener todo el árbol de procesos y SQLite para estado persistente.** Sin demonios en segundo plano, sin puertos abiertos, sin dependencias externas, sin permisos de administrador y sin claves API.

> **Hablando claro:** Si solo necesitas esperar a un único proceso, PowerShell ya sabe hacerlo —en nuestra [comparativa local](https://github.com/CHOCH2R/local-task-runner/blob/main/VALIDATION.md), ambos corrieron las mismas 14 pruebas con cero respuestas facturadas del modelo durante la espera. Donde `ltr` marca la diferencia es en **grafos de dependencias, `wait_any`, recuperación desde otra terminal, protección contra envíos duplicados y limpieza garantizada del árbol de procesos**. La skill mantiene la espera dentro de una sola llamada de herramienta cuando el cliente lo permite, pero no puede despertar un hilo inactivo de Codex una vez finalizado el turno.

## Instalación en 30 segundos

Requiere **Windows 10/11 (x64)**, **CPython 3.11+ de 64 bits** (`py -3` o `python.exe`) y una carpeta NTFS local.

1. Descarga y descomprime el ZIP; luego haz doble clic en **`install.cmd`** con tu cuenta normal.
2. Reinicia por completo la terminal y Codex, y verifica en una nueva ventana de PowerShell:
   ```powershell
   ltr --version
   ltr --home
   ```
3. En cualquier proyecto de confianza, invoca `$local-task-runner` en Codex (o deja que Codex elija la skill automáticamente).

¿Prefieres Git? Una sola línea en PowerShell:

```powershell
git clone --depth 1 --branch v1.3.0 https://github.com/CHOCH2R/local-task-runner.git; if ($LASTEXITCODE -eq 0) { python -I -S -B .\local-task-runner\install.py install }
```

El instalador del código fuente actual actualiza automáticamente las instrucciones globales de Codex del usuario. [LTR](../README.md#global-codex-instructions)

Por defecto se instala en `%LOCALAPPDATA%\local-task-runner`, añade `bin` al `PATH` de **usuario** y enlaza el directorio de [skills de usuario de Codex](https://developers.openai.com/codex/skills/) mediante una unión NTFS. Nunca toca el `PATH` del sistema, el `AGENTS.md` del repositorio ni `config.toml`.

¿Quieres otra unidad (por ejemplo `D:` o `E:`)? Ejecuta esto **en su lugar** desde la carpeta descomprimida —elige una carpeta privada nueva fuera de tus repos (sin `;` ni `%`) y repite el mismo `--root` para verificar, actualizar o desinstalar:

```powershell
python -I -S -B install.py install --root "D:\MyTools\local-task-runner-user"
python -I -S -B install.py check   --root "D:\MyTools\local-task-runner-user"
```

## Prueba rápida de 5 segundos

En el [ejemplo incluido](https://github.com/CHOCH2R/local-task-runner/blob/main/example.json), `quick` (~1 s) y `slow` (~5 s) arrancan en paralelo. `submit --wait` te devuelve el control en cuanto termina `quick` mientras `slow` sigue corriendo. Incluso si cierras la consola, `ltr recover demo-1` recupera el estado guardado.

**Pídeselo directo a Codex:**

> Usa `$local-task-runner` para ejecutar `example.json` como el lote `demo-2`. Revisa y confirma cada resultado conforme llegue y mantén la espera dentro de la herramienta.

**O pruébalo a mano en PowerShell** (también hay una copia de `example.json` dentro de `app/` en tu instalación):

```powershell
ltr submit demo-1 example.json --wait
ltr collect demo-1 quick
ltr wait_any demo-1
ltr collect demo-1 slow
ltr recover demo-1
```

Si ambas tareas terminaron antes de consultar, la primera espera devuelve las dos juntas. Reenviar el mismo ID con el mismo plan es idempotente (`duplicate:true`, mismos PID); para una nueva corrida, usa otro ID. Añade el nombre de tu proyecto como prefijo para evitar choques entre proyectos.

## Comandos

La terminal muestra texto y la salida redirigida devuelve una línea JSON. Elige el formato con `--format text` o `--format json`. Los errores van a `stderr`. Si ejecutas desde el código fuente sin instalar, sustituye `ltr` por `python -B runner.py` (el estado por defecto cambia de `state` a `.ltr`).

[Referencia de comandos y campos en inglés · 1.3](../README.md#command-reference)

Para el flujo más directo, `ltr run demo-3 example.json` envía el lote, espera todas las ramas, confirma las tareas terminadas de forma atómica e imprime un único resumen. Si perdiste el cliente, revisa con `ltr summary demo-3` y reconéctate con `ltr run demo-3` (sin pasar archivo de plan nunca inicia trabajo nuevo). Usa un solo consumidor por lote.

| Comando | Qué hace |
|---|---|
| `ltr run BATCH [FILE] [--timeout SEG] [--results]` | Envía o reconecta, espera todo y confirma. Sale con `0` si todo tuvo éxito, `1` ante fallo terminal o error de entrada, `3` si sigue activo tras `--timeout` o no se puede verificar el supervisor. |
| `ltr summary BATCH [--results]` | Fotografía compacta del lote sin consumir resultados (con detección de caída del supervisor). |
| `ltr submit BATCH FILE [--wait]` | Inicia un lote. `--wait` bloquea hasta el primer grupo de resultados. Un ID queda atado a su plan. |
| `ltr wait_any BATCH [ID ...]` | Espera a que termine cualquiera de las tareas indicadas (o cualquiera del lote). |
| `ltr collect BATCH ID [ID ...]` | Confirma resultados terminados atómicamente. Solo la primera confirmación devuelve `new:true`. |
| `ltr cancel BATCH (ID ... \| --all)` | Solicita cancelar tareas en cola o en ejecución. Espera después para confirmar el estado final. |
| `ltr recover BATCH [ID ...]` | Lee el estado completo sin confirmar. Las tareas finalizadas aparecen primero. |

- En todos los comandos salvo `run`, código `0` significa que la petición fue procesada; revisa siempre el campo `state` de cada tarea.
- `submit --wait` y `wait_any` admiten `--merge-ms` (por defecto `200`) para agrupar llegadas cercanas. Todas las esperas aceptan `--timeout` en segundos (`timed_out:true` solo corta la espera del cliente).
- Los resultados no confirmados siguen disponibles hasta `collect`. `drained:true` indica que no queda nada activo ni pendiente.
- IDs: 1–64 caracteres (`a-z`, `0-9`, `_`, `-`), empezando por letra o número.

### Resultados estructurados opcionales (`result`)

Si una tarea escribe un informe JSON propio (por ejemplo `result.json`), declara `"result": "result.json"` para validarlo y guardarlo al terminar. Ejemplo para una tarea con `"artifacts": {"out/report.json": null}`:

```json
{"status":"success","metrics":{"rows":304},"checks":{"complete":true},"artifacts":["out/report.json"]}
```

Solo `status` (`"success"`) es obligatorio. La ruta debe ser relativa, única, sin enlaces dentro de `cwd` y no existir antes de arrancar. Límite de 64 KiB, hasta 128 métricas numéricas finitas y 128 `checks` booleanos (todos `true`), claves de 1–64 caracteres (`a-z`, `A-Z`, `0-9`, `_`, `.`, `-`). Cualquier campo duplicado, desconocido, check fallido o artefacto no declarado produce `invalid_result` y bloquea dependientes. Los artefactos del plan se validan aparte. El snapshot solo se incluye si pasas `--results` a `run` o `summary`.

## Diseña tu propio plan

Guarda un JSON en UTF-8 (o usa `-` para leer de stdin) declarando primero las dependencias:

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

Desinstalar borra los binarios gestionados, la entrada en `PATH` y el enlace de la skill, conservando el historial de estado y el marcador. Reinicia tu terminal y Codex. Si `ltr` no aparece, revisa `Get-Command ltr -All` o ejecuta `bin\ltr.cmd` directamente.

Pruebas en Windows con procesos reales:

```powershell
python -B -m unittest -v test_runner test_install
```

[Reportar un problema o compartir un caso de uso](https://github.com/CHOCH2R/local-task-runner/issues/new) · [SKILL.md](https://github.com/CHOCH2R/local-task-runner/blob/main/.agents/skills/local-task-runner/SKILL.md) · [example.json](https://github.com/CHOCH2R/local-task-runner/blob/main/example.json)
