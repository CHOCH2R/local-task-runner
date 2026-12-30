# The same scheduler serves both shell arms. Each stage depends on the entire previous stage.
$ErrorActionPreference = 'Stop'
$plan = Get-Content -LiteralPath plan.json -Raw -Encoding utf8 | ConvertFrom-Json
$states = @{}
$failures = @()
foreach ($stage in (Get-Content -LiteralPath stages.json -Raw | ConvertFrom-Json).stages) {
    $running = @{}
    $timer = [Diagnostics.Stopwatch]::StartNew()
    try {
        foreach ($id in $stage.ids) {
            $task = $plan.tasks | Where-Object { $_.id -eq $id }
            if (@($task.after | Where-Object { $states[$_] -ne 'succeeded' }).Count) {
                $states[$id] = 'blocked'
                $failures += @{id=$id;state='blocked'}
                continue
            }
            # The generated argument list contains only fixed, whitespace-free fixture values.
            $start = New-Object System.Diagnostics.ProcessStartInfo
            $start.FileName = $task.argv[0]
            $start.Arguments = $task.argv[1..($task.argv.Length - 1)] -join ' '
            $start.UseShellExecute = $false
            $start.CreateNoWindow = $true
            $start.RedirectStandardOutput = $start.RedirectStandardError = $true
            $process = [Diagnostics.Process]::Start($start)
            $running[$id] = @{process = $process}
            foreach ($side in 'stdout','stderr') {
                $sink = [IO.File]::Create((Join-Path $PWD "$id.$side"))
                $running[$id]["$side-file"] = $sink
                $reader = if ($side -eq 'stdout') { $process.StandardOutput } else { $process.StandardError }
                $running[$id][$side] = $reader.BaseStream.CopyToAsync($sink)
            }
        }
        foreach ($id in $running.Keys) {
            $job = $running[$id].process
            if (!$job.WaitForExit([int][Math]::Max(0L, 300000L - $timer.ElapsedMilliseconds))) {
                throw "Stage timed out"
            }
            foreach ($side in 'stdout','stderr') {
                if (!$running[$id][$side].Wait([int][Math]::Max(0L, 300000L - $timer.ElapsedMilliseconds))) {
                    throw "Stage log drain timed out"
                }
            }
            if ($job.ExitCode -ne 0) {
                $state = 'failed'
            } elseif (!(Test-Path "$id.out") -or !(Get-Item "$id.out").Length) {
                $state = 'invalid_artifact'
            } else {
                $doc = Get-Content -LiteralPath "$id.json" -Raw | ConvertFrom-Json
                $state = if ($doc.status -eq 'success' -and $doc.checks.ready -is [bool] -and $doc.checks.ready) { 'succeeded' } elseif ($doc.status -in @('success','failed') -and $doc.checks.ready -is [bool] -and !$doc.checks.ready) { 'check_failed' } else { 'invalid_result' }
            }
            if ($state -ne 'succeeded') {
                $failures += @{id=$id;state=$state;exit_code=$job.ExitCode;stderr_log="$id.stderr"}
            }
            $states[$id] = $state
        }
    } finally {
        foreach ($record in $running.Values) {
            if (!$record.process.HasExited) { $record.process.Kill() }
            $record.process.Dispose()
            foreach ($side in 'stdout','stderr') {
                if ($record["$side-file"]) { $record["$side-file"].Dispose() }
            }
        }
    }
}
$summary = @{state=if ($failures.Count) {'failed'} else {'succeeded'};tasks=$states.Count;failures=$failures;verified=$states.Count-$failures.Count}
$summary | ConvertTo-Json -Compress -Depth 4
if ($failures.Count) {exit 1}
