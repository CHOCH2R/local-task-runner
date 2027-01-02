"""Shared declaration checks and execution-time plan binding."""
import hashlib
import os
from pathlib import Path
import re

import coordination
from coordination import output_identity
from ltr import RESULT_KEY, artifact_path, require, unique_fields, shard_order


MANAGED_ENV = {"TEMP", "TMP", "TMPDIR", "LTR_CANCEL_FILE", "LTR_CHECKPOINT", "LTR_RESULT_FILE", "LTR_REQUIRED_CHECKS", "LTR_SHARDS"}


def name(value):
    require(isinstance(value, str) and re.fullmatch("[a-z0-9][a-z0-9_-]{0,63}", value),
            "use lowercase letters, digits, _ and - for IDs")
    return value


def check_program(program):
    require(program and re.split(r"[/\\]", program)[-1] not in ("", ".", ".."), "missing executable")
    require(Path(program).suffix.lower() not in (".bat", ".cmd"),
            f"{program}: batch scripts require an explicit command interpreter, e.g. cmd.exe /d /c build.cmd")
    require(Path(program).suffix.lower() != ".ps1", f"{program}: use pwsh -NoProfile -File script.ps1")
    require(not Path(program).anchor or Path(program).is_absolute(),
            "use a fully qualified or relative executable path")


def executable(program, cwd, env, generated):
    # Explicit paths belong to the task. Bare names use absolute PATH entries
    # only, never an implicit search in the directory that submitted the batch.
    if os.path.dirname(program):
        candidates = [cwd / program]
    else:
        dirs = (Path(p.strip().strip('"')) for p in os.get_exec_path(env if "PATH" in env else None))
        candidates = (d / program for d in dirs if d.is_absolute())
    for path in candidates:
        suffixes = ("",) if path.suffix.lower() in (".exe", ".com") else (".exe", ".com")
        for suffix in suffixes:
            file = path.with_name(path.name + suffix)
            if file.is_file() or (os.path.dirname(program) and output_identity(file.resolve()) in generated):
                return str(file.absolute())
    raise ValueError(f"executable not found: {program!r} (use .exe/.com, cmd.exe /d /c for .cmd/.bat or pwsh -File for .ps1)")


def positive(value, maximum, field="value"):
    require(type(value) is int and 0 < value <= maximum, f"{field}: expected integer 1..{maximum}")
    return value


def input_digest(cwd, relative, stop=None, *, generated=False, measurement=None):
    require(isinstance(relative, str) and relative and ":" not in relative
            and not Path(relative).anchor, "expected a relative input file")
    path = (cwd / relative).resolve()
    if generated:
        require(path == cwd / relative, "generated inputs must not use links")
    require(path.is_relative_to(cwd) and path.is_file(), f"missing or invalid input: {relative}")
    with path.open("rb") as source:
        digest = hashlib.sha256()
        while chunk := source.read(1024 * 1024):
            if stop is not None and stop.is_set():
                return None
            digest.update(chunk)
            if measurement is not None:
                measurement["preflight_bytes"] = measurement.get("preflight_bytes", 0) + len(chunk)
        return digest.hexdigest()


# The field catalogue is also the allowlist used by both validators.
PLAN_FIELDS = {
    "tasks": "array of 1..256 tasks, any order, acyclic after edges",
    "parameters": "template only: declare required names for ${NAME} substitutions with --param or --matrix",
    "parallel": "integer 1..32, default 2",
    "memory_mb": "integer 1..1048576, total budget, default 4096",
    "log_mb": "integer 1..1024 per stream, default 16",
    "reserve_mb": "integer 1..1048576 free on task and state volumes, default 256",
    "log_overflow": "truncate (default) or terminate",
    "project": "optional ID for history and handoff",
    "resource_group": "optional group ID configured in limits.json",
}
TASK_FIELDS = {
    "id": "unique ID",
    "argv": "nonempty string array, .exe or .com. Use cmd.exe /d /c for .cmd/.bat or pwsh -File for .ps1",
    "cwd": "directory string relative to submission or absolute, default submission directory",
    "after": "array of prerequisite IDs, all must succeed, default []",
    "timeout": "hard runtime seconds, default 86400, null disables the runtime deadline",
    "reserve_memory_mb": "scheduling estimate in MiB without a Job memory cap, mutually exclusive with task memory_mb",
    "memory_mb": "hard Job memory cap in MiB, integer 1..batch memory_mb, default min(2048, batch memory_mb)",
    "artifacts": "object mapping paths to SHA-256 or null (nonempty file), default {}",
    "decision_exit": "optional integer 1..255 requests human input and blocks dependents",
    "env": "object of string overrides, default inherited environment, managed variables reserved",
    "result": "optional fresh JSON path, see schema result",
    "required_checks": "1..128 distinct check names, requires result",
    "queue_timeout": "registration to launch seconds, default unlimited",
    "check_timeout": "seconds per preflight or finalization, default 3600",
    "fresh_artifacts": "boolean, require absent before launch, default false",
    "inputs": "nonempty path array or path to SHA-256 map. Generated inputs require after and fresh artifacts",
    "input_manifests": "list of SHA256SUMS files, paths relative to task cwd; binds lists and members",
    "requires_env": "array of required nonempty variable names, default []",
    "resources": "object mapping limits.json resource IDs to integers 1..1048576",
    "cpu_slots": "integer 1..1048576, default 1, explicit value requires limits.json",
    "exclusive": "array of shared lock IDs, default []",
    "exclusive_cwd": "boolean, reserve the working directory, default false",
    "process_audit": "boolean, collect best-effort private Job process identities and exits",
    "min_host_free_mb": "physical memory required immediately before launch in MiB",
    "min_disk_free_mb": "free MiB required on state and work volumes for launch only",
    "priority": "high, normal (default) or low, for competing admissions",
    "deadline": "ISO 8601 timestamp with UTC offset, latest start minus estimated_seconds",
    "estimated_seconds": "positive runtime estimate for deadline admission, not a timeout",
    "workload": "ID for historical runtime and memory estimates",
    "retry_of": "prior batch ID for explicit retry accounting",
    "checkpoint": "optional fresh path for cooperative cancellation",
    "stall_warn": "seconds without observed worker output before an advisory event",
    "watch_dirs": "relative directories for direct-entry activity notifications, requires stall_warn",
    "watch": "relative activity files in addition to stdout, stderr and artifacts",
    "conditions": "fixed experiment metadata, a map of names to strings for baseline comparisons",
    "shards": "map of shard IDs to prerequisite lists for ltr.Shards. Bind worker code and data as inputs",
}


def sort_tasks(data):
    tasks = data.get("tasks")
    require(isinstance(tasks, list) and 1 <= len(tasks) <= 256, "tasks must contain 1..256 tasks")
    by_id = {}
    graph = {}
    for i, task in enumerate(tasks):
        require(isinstance(task, dict) and "id" in task, f"tasks[{i}]: missing id")
        key = name(task["id"])
        require(key not in by_id, f"duplicate task ID: {key}")
        unknown = set(task) - TASK_FIELDS.keys()
        require(not unknown, f"{key}: unknown task fields: {', '.join(sorted(unknown))}")
        require("argv" in task, f"{key}: missing argv")
        argv = task["argv"]
        require(isinstance(argv, list) and argv and all(
            isinstance(s, str) and "\0" not in s for s in argv), "expected argv array")
        check_program(argv[0])
        deps = task.setdefault("after", [])
        require(isinstance(deps, list) and all(isinstance(d, str) for d in deps),
                f"{key}.after: list prerequisites as an array of task IDs")
        graph[key] = deps
        by_id[key] = task
    seen = set()
    ordered = True
    for key, deps in graph.items():
        for dep in deps:
            require(dep in graph, f"{key}.after: unknown prerequisite {dep}")
            ordered &= dep in seen
        seen.add(key)
    if ordered:
        return tasks  # Preserve existing order and fingerprints.
    from graphlib import TopologicalSorter, CycleError
    try:
        return [by_id[k] for k in TopologicalSorter(graph).static_order()]
    except CycleError as exc:
        raise ValueError("dependency cycle: " + " -> ".join(exc.args[1])) from None


def result_contract(task):
    key = task["id"]
    if "required_checks" in task:
        keys = task["required_checks"]
        require("result" in task and isinstance(keys, list) and 1 <= len(keys) <= 128
                and all(isinstance(k, str) and RESULT_KEY.fullmatch(k) for k in keys)
                and len(set(keys)) == len(keys),
                f"{key}: required_checks needs result and 1..128 distinct check names")
    outputs = task.get("artifacts", {})
    require(isinstance(outputs, dict), f"{key}: artifacts maps relative paths to SHA256 or null")
    require(len({artifact_path(k) for k in outputs}) == len(outputs), f"{key}: duplicate artifact path")
    for digest in outputs.values():
        require(digest is None or (isinstance(digest, str) and re.fullmatch("[0-9a-f]{64}", digest)),
                f"{key}: invalid SHA256")


def register_outputs(t, fresh, artifacts, output_names):
    key, cwd = t["id"], Path(t["cwd"])
    require(type(t.get("fresh_artifacts", False)) is bool, "fresh_artifacts must be boolean")
    if "decision_exit" in t:
        positive(t["decision_exit"], 255, f"{key}.decision_exit")
    result_contract(t)
    outputs = t.setdefault("artifacts", {})
    for path in outputs:
        output = (cwd / path).resolve()
        require(output != cwd and output.is_relative_to(cwd), "output outside working directory")
        identity = output_identity(output)
        require(identity not in fresh, f"{key}: artifact conflicts with reserved output {path}")
        if t.get("fresh_artifacts"):
            require(identity not in artifacts, f"{key}: duplicate output {path}")
            fresh[identity] = key
        # Preserve any earlier owner for the result/alias conflict check.
        artifacts.setdefault(identity, (key, path))
        output_names[key, path] = cwd / path if cwd / path == output else output
    if "checkpoint" in t:
        checkpoint = output_identity(report_path(t, "checkpoint"))
        require(checkpoint not in fresh and checkpoint not in artifacts, "checkpoint path is already reserved")
        fresh[checkpoint] = key
    if "result" in t:
        file = output_identity(report_path(t))
        require(file not in artifacts or artifacts[file][0] == key, f"{key}: result conflicts with artifact")
        require(file not in fresh or (fresh[file] == key and
                ("checkpoint" not in t or file != checkpoint)),
                "tasks must have distinct result files")
        fresh[file] = key


def check_layout(tasks, fresh, artifacts, readers):
    outputs = fresh.keys() | artifacts.keys()
    if not outputs:
        return
    files = outputs | {path for path, _ in readers}
    for path in files:
        require(files.isdisjoint(path.parents), f"file also required as a directory: {path}")
    for t in tasks:
        cwd = output_identity(Path(t["cwd"]))
        require(cwd not in files and files.isdisjoint(cwd.parents),
                f"{t['id']}: output conflicts with working directory")
    for path, key in readers:
        require(path not in outputs, f"{key}: input or executable overlaps output {path}. "
                "Declare after on the consumer and fresh_artifacts on the producer, or use separate files")


def generated_inputs(task, parents, artifacts, fresh):
    ancestors = parents[task["id"]] = set(task["after"])
    for dep in task["after"]:
        ancestors.update(parents[dep])
    return {path: ref for path, ref in artifacts.items()
            if ref[0] in ancestors and fresh.get(path) == ref[0]}


def report_tasks(data):
    """Validate declarations even when the original execution environment is gone."""
    tasks = ordered_tasks(data)
    fresh, artifacts, output_names = {}, {}, {}
    parents, readers = {}, []
    for task in tasks:
        directory = task.get("cwd", ".")
        require(isinstance(directory, str) and directory, f"{task['id']}: invalid working directory")
        task["cwd"] = str(Path(directory).resolve())
        inputs = task.get("inputs", ())
        require(len({artifact_path(k, "input") for k in inputs}) == len(inputs), f"{task['id']}: duplicate input")
        coordination.demand(task, data.get("resource_group"), None)
        generated = generated_inputs(task, parents, artifacts, fresh)
        for path in inputs:
            full = output_identity((Path(task["cwd"]) / path).resolve())
            if full not in generated:
                readers.append((full, task["id"]))
        register_outputs(task, fresh, artifacts, output_names)
    check_layout(tasks, fresh, artifacts, readers)
    return tasks


def deadline_time(value):
    from datetime import datetime
    require(isinstance(value, str), "deadline requires an ISO timestamp with UTC offset")
    timestamp = datetime.fromisoformat(value)
    require(timestamp.tzinfo is not None, "deadline requires a UTC offset, e.g. 2027-02-03T09:20:00+08:00")
    return timestamp.timestamp()


PRIORITY = {"high": 0, "normal": 1, "low": 2}


def ordered_tasks(data):
    require(isinstance(data, dict), "expected a plan object")
    require("parameters" not in data, "parameters must be expanded before validation")
    unknown = set(data) - PLAN_FIELDS.keys()
    require(not unknown, "unknown plan fields: " + ", ".join(sorted(unknown)))
    require(data.get("log_overflow", "truncate") in ("truncate", "terminate"), "invalid log_overflow")
    positive(data.setdefault("parallel", 2), 32, "parallel")
    positive(data.setdefault("memory_mb", 4096), 1048576, "memory_mb")
    positive(data.setdefault("log_mb", 16), 1024, "log_mb")
    positive(data.setdefault("reserve_mb", 256), 1048576, "reserve_mb")
    if "project" in data:
        name(data["project"])
    if "resource_group" in data:
        name(data["resource_group"])
    tasks = sort_tasks(data)
    budget = data["memory_mb"]
    for t in tasks:
        env = t.get("env", {})
        require(isinstance(env, dict), "env must be a JSON object")
        for k, v in env.items():
            require(k and "=" not in k and "\0" not in k and isinstance(v, str) and "\0" not in v,
                    "invalid environment key or value")
            require(k.upper() not in MANAGED_ENV,
                    f"{t['id']}.env.{k}: managed by LTR. Remove this override")
        if env:
            t["env"] = {k.upper(): v for k, v in env.items()}
            require(len(t["env"]) == len(env), "duplicate case-insensitive environment names")
        required = t.get("requires_env", [])
        require(isinstance(required, list), "requires_env must be a list")
        for variable in required:
            require(isinstance(variable, str) and variable and "=" not in variable and "\0" not in variable,
                    f"invalid required environment variable: {variable}")
            require(variable.upper() not in MANAGED_ENV,
                    f"managed or reserved environment variable cannot be required: {variable}")
        if "reserve_memory_mb" in t:
            require("memory_mb" not in t, f"{t['id']}: choose reserve_memory_mb or memory_mb")
            positive(t["reserve_memory_mb"], budget, f"{t['id']}.reserve_memory_mb")
        else:
            positive(t.setdefault("memory_mb", min(2048, budget)), budget, f"{t['id']}.memory_mb")
        if t.setdefault("timeout", 86400) is not None:
            positive(t["timeout"], 31536000, f"{t['id']}.timeout")
        for field in ("queue_timeout", "check_timeout", "stall_warn"):
            if field in t:
                positive(t[field], 31536000, f"{t['id']}.{field}")
        require(type(t.get("process_audit", False)) is bool, "process_audit must be boolean")
        require(t.get("priority", "normal") in PRIORITY, "expected high, normal or low priority")
        if "workload" in t:
            name(t["workload"])
        if "retry_of" in t:
            name(t["retry_of"])
        if "deadline" in t:
            deadline_time(t["deadline"])
        if "estimated_seconds" in t:
            require("deadline" in t, "estimated_seconds requires deadline")
            positive(t["estimated_seconds"], 31536000, "estimated_seconds")
        for field in ("min_host_free_mb", "min_disk_free_mb"):
            if field in t:
                positive(t[field], 2**40, field)
        for field in ("watch", "watch_dirs"):
            if field in t:
                require("stall_warn" in t and isinstance(t[field], list) and t[field],
                        f"{field} requires a list of activity paths and stall_warn")
                for path in t[field]:
                    artifact_path(path, field)
        if "conditions" in t:
            conditions = t["conditions"]
            require(isinstance(conditions, dict) and 1 <= len(conditions) <= 64 and
                    all(RESULT_KEY.fullmatch(k) and isinstance(v, str) and 0 < len(v) <= 256
                        for k, v in conditions.items()), f"{t['id']}: conditions must map names to short strings")
        if "shards" in t:
            shard_order(t["shards"])
            require(t.get("inputs") or t.get("input_manifests"), "shards require bound inputs")
        if "input_manifests" in t:
            lists = t["input_manifests"]
            require(isinstance(lists, list) and lists and
                    len({artifact_path(f, "manifest") for f in lists}) == len(lists),
                    f"{t['id']}: expected distinct manifest paths")
        if "inputs" in t:
            inputs = t["inputs"]
            require(isinstance(inputs, (list, dict)) and inputs, "inputs must be a nonempty list or map")
            require(all(isinstance(k, str) for k in inputs), f"{t['id']}: inputs must contain path strings")
            if isinstance(inputs, dict):
                for digest in inputs.values():
                    require(isinstance(digest, str) and re.fullmatch("[0-9a-f]{64}", digest),
                            f"{t['id']}: invalid input digest")
    return tasks


def command_plan(args, argv):
    """Expand repeated invocations to ordinary plan data before validation."""
    require(not args.check or args.result, "--check requires --result FILE")
    stages = args.stages.split() if args.stages is not None else ["main"]
    require(stages, "expected at least one stage")
    tasks, previous = [], []
    for stage in stages:
        ids = [name(key) for key in stage.split(",")]
        require(len(tasks) + len(ids) <= 256, "tasks must contain 1..256 tasks")
        for key in ids:
            def expand(value):
                return value.replace("{id}", key) if args.stages is not None else value

            task = dict(id=key, argv=[expand(value) for value in argv], after=previous)
            if args.artifact:
                paths = [expand(value) for value in args.artifact]
                require(len(paths) == len(set(paths)), "duplicate artifact path")
                task.update(artifacts=dict.fromkeys(paths), fresh_artifacts=True)
            if args.result is not None:
                task["result"] = expand(args.result)
            if args.check:
                task["required_checks"] = args.check
            tasks.append(task)
        previous = ids
    data = dict(tasks=tasks)
    if args.resource_group:
        data["resource_group"] = args.resource_group
    if args.gpu:
        args.exclusive = sorted(set(args.exclusive or ()) | {"gpu"})
    worker_memory = args.task_memory_mb or args.reserve_memory_mb
    if worker_memory and args.memory_mb is None:
        data["memory_mb"] = max(4096, worker_memory)
    if args.project is not None:
        data["project"] = args.project
    if args.parallel is not None:
        data["parallel"] = args.parallel
    if args.memory_mb is not None:
        data["memory_mb"] = args.memory_mb
    for task in tasks:
        if args.process_audit:
            task["process_audit"] = True
        for field in ("min_host_free_mb", "min_disk_free_mb", "deadline", "estimated_seconds", "priority", "retry_of", "workload"):
            if getattr(args, field) is not None:
                task[field] = getattr(args, field)
        if args.cwd is not None:
            task["cwd"] = args.cwd
        if args.no_task_timeout or (args.quick and args.task_timeout is None):
            task["timeout"] = None
        if args.quick and worker_memory is None:
            task["reserve_memory_mb"] = min(2048, args.memory_mb or 4096)
        if args.threads is not None:
            threads = positive(args.threads, 1048576, "--threads")
            task["env"] = {k: str(threads) for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS",
                                                    "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS")}
        for field, value in (("stall_warn", args.stall_warn), ("timeout", args.task_timeout), ("memory_mb", args.task_memory_mb),
                             ("reserve_memory_mb", args.reserve_memory_mb),
                             ("queue_timeout", args.queue_timeout), ("cpu_slots", args.cpu_slots)):
            if value is not None:
                task[field] = value
        for field in ("exclusive", "inputs", "input_manifests", "watch", "watch_dirs"):
            values = getattr(args, field)
            if values:
                task[field] = [v.replace("{id}", task["id"]) if args.stages else v for v in values]
        if args.exclusive_cwd:
            task["exclusive_cwd"] = True
        if args.resource:
            resources = {}
            for token in args.resource:
                key, _, units = token.partition("=")
                require(key not in resources and units.isdecimal(), "expected distinct --resource NAME=N")
                resources[name(key)] = int(units)
            task["resources"] = resources
    return data


def expand(data, params, matrix):
    """Single-pass substitution on parsed JSON. No evaluation or shell expansion."""
    if not params and matrix is None and not (isinstance(data, dict) and "parameters" in data):
        return data
    require(isinstance(data, dict), "expected plan object")
    values = {}
    for token in params or ():
        key, sep, value = token.partition("=")
        require(sep and key not in values and re.fullmatch(r"\w+", key), "expected distinct --param NAME=VALUE")
        values[key] = value
    axis, _, series = (matrix or "").partition("=")
    points = series.split(",")
    if matrix is not None:
        require(re.fullmatch(r"\w+", axis) and axis not in values and all(points)
                and len(set(points)) == len(points), "expected --matrix NAME=A,B with distinct values")
        values[axis] = points[0]
    declared = data.pop("parameters", list(values))
    require(isinstance(declared, list) and all(isinstance(k, str) for k in declared)
            and len(set(declared)) == len(declared) and set(declared) == values.keys(),
            f"expected parameters {declared}")
    used = set()

    def substitute(match):
        if match[0].startswith("$$"):
            return match[0][1:]
        key = match[1]
        require(key in values, f"missing --param {key}=VALUE")
        used.add(key)
        return values[key]

    pattern = re.compile(r"\$\$?\{(\w+)\}")

    def render(item):
        if isinstance(item, str):
            return pattern.sub(substitute, item)
        if isinstance(item, list):
            return [render(v) for v in item]
        if isinstance(item, dict):
            return unique_fields([(render(k), render(v)) for k, v in item.items()])
        return item

    templates = data.pop("tasks", None)
    require(isinstance(templates, list) and 1 <= len(templates) * len(points) <= 256,
            "expanded plan requires 1..256 tasks")
    result = render(data)
    require(not matrix or axis not in used, "matrix variables belong inside tasks")
    result["tasks"] = []
    owners = {}
    for i, point in enumerate(points):
        if matrix:
            values[axis] = point
        tasks = render(templates)
        if matrix:
            for t in sort_tasks({"tasks": tasks}):
                # Check before task IDs lose their matrix coordinates. Ordinary
                # artifacts may be shared within a point, never across points.
                result_contract(t)
                for path in t.get("artifacts", {}):
                    identity = output_identity((Path(t.get("cwd", ".")) / path).resolve())
                    require(owners.setdefault(identity, i) == i,
                            f"matrix points share output {path}. Include the axis in the path or cwd")
                t["id"] = f"m{i}-" + t["id"]
                t["after"] = [f"m{i}-" + dep for dep in t["after"]]
        result["tasks"].extend(tasks)
    require(used == values.keys(), f"unused parameters: {sorted(values.keys() - used)}")
    return result


def manifest_inputs(task, cwd, cache):
    """Pin the exact bytes that were parsed as well as every listed input."""
    original = task.get("inputs", {})
    inputs = dict(original) if isinstance(original, dict) else dict.fromkeys(original)
    require(len(inputs) == len(original), "duplicate input")
    for relative in task["input_manifests"]:
        path = cwd / artifact_path(relative, "manifest")
        if str(path) not in cache:
            require(path.resolve() == path and path.is_file(), f"invalid input manifest: {relative}")
            with path.open("rb") as f:
                raw = f.read(8 * 1024 * 1024 + 1)
            require(0 < len(raw) <= 8 * 1024 * 1024, f"empty or oversized manifest: {relative}")
            listed = {relative: hashlib.sha256(raw).hexdigest()}
            for number, line in enumerate(raw.decode("utf-8-sig").splitlines(), 1):
                match = re.fullmatch(r"([0-9a-fA-F]{64}) [ *](.+)", line)
                require(match and match[2] not in listed, f"{relative}:{number}: invalid or duplicate SHA256SUMS entry")
                listed[match[2]] = match[1].lower()
            require(len(listed) > 1, f"no entries in {relative}")
            cache[str(path)] = listed
        for file, digest in cache[str(path)].items():
            require(file not in inputs, f"duplicate manifest input: {file}")
            inputs[file] = digest
    return inputs


def plan(data, home):
    import subprocess

    tasks = data["tasks"] = ordered_tasks(data)
    resource_root = coordination.resource_root(home)
    limits = coordination.policy(resource_root, unique_fields)
    if resource_root != home:
        data["_resource_root"] = str(resource_root)
    if limits:
        data["_limits"] = limits
    fresh, artifacts, parents = {}, {}, {}
    output_names = {}
    input_snapshot, directories, paths, manifests = {}, {}, {}, {}
    bindings = {}
    readers = []
    has_outputs = any(t.get("artifacts") or "result" in t or "checkpoint" in t for t in tasks)
    for t in tasks:
        key = t["id"]
        generated = generated_inputs(t, parents, artifacts, fresh)
        argv = t["argv"]
        directory = t.get("cwd", ".")
        require(isinstance(directory, str) and directory, f"{key}: invalid working directory")
        if directory not in directories:
            cwd = Path(directory).resolve()
            directories[directory] = (cwd, cwd.is_dir())
        cwd, exists = directories[directory]
        # Windows resolve() changes spelling when a previously missing directory
        # appears. Keep the producer's spelling for generated directories and files.
        directory_key = output_identity(cwd)
        generated_dir = next((p for p in generated if directory_key in p.parents), None)
        require(exists or generated_dir is not None, f"{key}: invalid working directory")
        if generated_dir is not None:
            declared = output_names[generated[generated_dir]]
            cwd = Path(cwd.anchor, *declared.parts[1:len(cwd.parts)])
        for variable in t.get("requires_env", []):
            require(t.get("env", {}).get(variable.upper(), os.environ.get(variable)),
                    f"missing required environment variable: {variable}")
        bound = {}
        # Reuse identical static bindings within this submission. Readers
        # already registered for the first copy still participate in layout
        # validation. Every worker independently rehashes before launch.
        cache_key = None
        if not generated and ("inputs" in t or "input_manifests" in t):
            original = t.get("inputs", ())
            cache_key = (str(cwd), tuple(t.get("input_manifests", ())),
                         tuple(original.items()) if isinstance(original, dict) else tuple(original))
        if cache_key in bindings:
            t["inputs"] = bindings[cache_key]
        elif "inputs" in t or "input_manifests" in t:
            inputs = manifest_inputs(t, cwd, manifests) if "input_manifests" in t else t["inputs"]
            hashes, seen = {}, set()
            for relative in inputs:
                rel = artifact_path(relative, "input")
                full = str(cwd / rel)
                if full not in paths:
                    paths[full] = Path(full).resolve()
                path = paths[full]
                require(path not in seen, f"{key}: duplicate input {relative}")
                seen.add(path)
                expected = inputs.get(relative) if isinstance(inputs, dict) else None
                identity = output_identity(path)
                if identity in generated:
                    require(relative not in t.get("input_manifests", ()), "manifest must exist at submission")
                    require(path.is_relative_to(cwd), "generated input outside working directory")
                    require((cwd / rel) == path, f"{key}: generated input must not use links")
                    ref = generated[identity]
                    bound[str(output_names[ref])] = (*ref, expected)
                    continue
                require(identity not in artifacts and identity not in fresh,
                        f"{key}: input {relative} overlaps an output. Declare after on the consumer and "
                        "fresh_artifacts: true on the producer, or use separate files")
                readers.append((identity, key))
                # One submission snapshot per shared input. Each launch rehashes independently.
                require(path.is_relative_to(cwd), f"{key}: input outside working directory")
                if str(path) not in input_snapshot:
                    input_snapshot[str(path)] = input_digest(cwd, relative)
                digest = input_snapshot[str(path)]
                if expected is not None:
                    require(digest == expected, f"input digest mismatch: {relative}")
                normalized = path.relative_to(cwd) if path == cwd / rel else rel
                hashes[normalized.as_posix()] = digest
            t["inputs"] = hashes
            if cache_key is not None:
                bindings[cache_key] = hashes
        argv[0] = executable(argv[0], cwd, t.get("env", {}), generated)
        if has_outputs:
            if argv[0] not in paths:
                paths[argv[0]] = Path(argv[0]).resolve()
            program = output_identity(paths[argv[0]])
            if program in generated:
                ref = generated[program]
                argv[0] = str(Path(Path(argv[0]).anchor, *output_names[ref].parts[1:]))
                bound.setdefault(str(output_names[ref]), (*ref, None))
            else:
                readers.append((program, key))
        if bound:
            t["_generated"] = bound
        require(len(subprocess.list2cmdline(argv).encode("utf-16-le")) < 65534,
                "command exceeds the Windows command line limit")
        t["cwd"] = str(cwd)
        coordination.demand(t, data.get("resource_group"), limits)
        register_outputs(t, fresh, artifacts, output_names)
    check_layout(tasks, fresh, artifacts, readers)
    return data


def report_path(task, field="result"):
    cwd = Path(task["cwd"])
    rel = task[field]
    path = cwd / artifact_path(rel, field)
    require(path.resolve() == path and path != cwd and path.is_relative_to(cwd),
            "use a result path inside cwd without links or ..")
    return path


def check_fresh_outputs(task, stop=None):
    if "checkpoint" in task:
        try:
            report_path(task, "checkpoint").lstat()
        except FileNotFoundError:
            pass
        except (OSError, RuntimeError, ValueError):
            return "invalid_checkpoint", dict(error="unsafe_checkpoint")
        else:
            return "invalid_checkpoint", dict(error="checkpoint_already_exists")
    if "result" in task:
        try:
            report_path(task).lstat()
        except FileNotFoundError:
            pass
        except (OSError, RuntimeError, ValueError):
            return "invalid_result", dict(error="unsafe_result_path")
        else:
            return "invalid_result", dict(error="result_already_exists")
    if task.get("fresh_artifacts"):
        for path in task["artifacts"]:
            if stop is not None and stop.is_set():
                return "cancelled", {}
            try:
                (Path(task["cwd"]) / path).lstat()
            except FileNotFoundError:
                continue
            except OSError:
                return "invalid_artifact", dict(error="artifact_io_error", artifact=path)
            return "invalid_artifact", dict(error="artifact_already_exists", artifact=path)
