#!/usr/bin/env bash
# Groups a -> b -> c under one shared budget (USD). Oncology is left for later.
set -u
cd "$(dirname "$0")/.."
source scripts/groups.sh
TOTAL=15
spent=0
run() {  # name, args...
  local name=$1; shift
  local left; left=$(python3 -c "print(max(0, $TOTAL - $spent))")
  echo "=== group $name (budget left \$$left)"
  .venv/bin/python extract.py "$@" --name "group_$name" --budget "$left" 2>&1 | tee "data/group_$name.log"
  local s; s=$(grep -oP 'spent this run: \$\K[0-9.]+' "data/group_$name.log" || echo 0)
  spent=$(python3 -c "print($spent + $s)")
  echo "=== group $name spent \$$s; total \$$spent of \$$TOTAL"
  grep -q "billing/auth error" "data/group_$name.log" && { echo "STOP: billing/auth error"; exit 1; }
}
run a --all --type STW
run b --docs $GB
run c --docs $GC
echo "=== all groups done; total spent \$$spent"
