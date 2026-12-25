$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$env:PYTHONPATH = "$Root\backend"
$suite = if ($env:SUITE) { $env:SUITE } else { "pilot" }
$budget = if ($env:BUDGET_HOURS) { $env:BUDGET_HOURS } else { "8" }
python -m polyglot audit
python -m polyglot prepare-datasets --protocol v2
python -m polyglot run E11 --protocol v2 --suite $suite
python -m polyglot run E09 --protocol v2 --suite $suite
python -m polyglot run-all --protocol v2 --suite $suite --budget-hours $budget
python -m polyglot compare --protocols v1,v2
python -m polyglot report --protocol v2
