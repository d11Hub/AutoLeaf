$pythonExe = Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
if (-not (Test-Path -LiteralPath $pythonExe)) { $pythonExe = 'python.exe' }
& $pythonExe -B -X utf8 (Join-Path $PSScriptRoot 'scripts\viewer.py') @args
exit $LASTEXITCODE

