$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$env:PYTHONPATH = "$Root\backend"
$cmd = if ($args.Count -gt 0) { $args[0] } else { "doctor" }
$rest = if ($args.Count -gt 1) { $args[1..($args.Count-1)] } else { @() }
python -m polyglot $cmd @rest
