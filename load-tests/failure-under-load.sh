#!/usr/bin/env bash
# Лаба 10, 2.4 — відмова компонента під навантаженням: розігрів 120 с, 60 с до, 60 с без компонента, 60 с після.
#   bash load-tests/failure-under-load.sh <backend|redis|replica> [мітка]      # з кореня, стек Final піднятий
#   SCENARIO=a bash load-tests/failure-under-load.sh replica                     # читання (A) замість C
# backend — `kill` backend-1 (аварія, SIGKILL); redis — `stop` redis; replica — `stop` репліки Shard A. Повернення —
# `start`. Навантаження — scenario-failure.js (VUS, PHASE, WARMUP — змінні оточення, як там). Той самий скрипт — для
# live failure на захисті. Результати: load-tests/results/scenario-failure-<мітка>-*.json (k6), …-events.tsv (коли
# компонент зник і повернувся, коли HAProxy виключив і повернув backend), ресурси — як у run.sh.
cd "$(dirname "$0")/.." || exit 1
export MSYS_NO_PATHCONV=1
target=${1:?usage: failure-under-load.sh <backend|redis|replica> [tag]}
case $target in
  backend) service=backend-1; down=kill ;;
  redis) service=redis; down=stop ;;
  replica) service=postgres-replica; down=stop ;;
  *) echo "unknown target $target"; exit 1 ;;
esac
SCENARIO=${SCENARIO:-c}
tag=${2:-$target-$SCENARIO}
WARMUP=${WARMUP:-120}
PHASE=${PHASE:-60}
OV=${OVERLAY:-load-tests/docker-compose.loadtest-lab10.yml}
C="-f docker-compose.yml -f $OV"
R=load-tests/results
out="$R/scenario-failure-$tag"
mkdir -p $R

docker compose $C ps --status running --services | grep -qx "$service" || { echo "$service is not running"; exit 1; }
printf 'epoch_s\tevent\n' > "$out-events.tsv"
event() { printf '%s\t%s\n' "$(date +%s.%N | cut -c1-14)" "$1" >> "$out-events.tsv"; echo "[$(date +%T)] $1"; }

OVERLAY=$OV bash load-tests/run.sh scenario-failure "$tag" "SCENARIO=$SCENARIO" "WARMUP=$WARMUP" "PHASE=$PHASE" \
  ${VUS:+"VUS=$VUS"} > "$out-k6.txt" 2>&1 &
k6=$!
for _ in $(seq 1 300); do grep -q "LOAD STARTED" "$out-k6.txt" 2>/dev/null && break; sleep 1; done
t0=$(grep -o "LOAD STARTED [0-9]*" "$out-k6.txt" | awk '{ printf "%.3f", $3 / 1000 }')
[ -n "$t0" ] || { echo "k6 did not start, see $out-k6.txt"; kill $k6; exit 1; }
printf '%s\tload started (%s)\n' "$t0" "$SCENARIO" >> "$out-events.tsv"
# sleep_until <секунд від початку навантаження> — межі фаз рахуються від того самого моменту, що й у k6.
sleep_until() { sleep "$(awk -v t0="$t0" -v at="$1" -v now="$(date +%s.%N)" 'BEGIN { d = t0 + at - now; print (d > 0 ? d : 0) }')"; }

# Стан backend-1 у HAProxy (секція be_api) — лише для відмови backend: момент виключення і повернення в пул.
lb_state() { curl -s "localhost:8404/stats;csv" | awk -F, '$1 == "be_api" && $2 == "backend-1" { print $18 }'; }
watch_lb() {
  local want=$1 label=$2
  for _ in $(seq 1 600); do [[ "$(lb_state)" == $want* ]] && { event "$label"; return; }; sleep 0.2; done
}

sleep_until $((WARMUP + PHASE))
docker compose $C $down $service >/dev/null 2>&1
event "$service $down"
[ "$target" = backend ] && watch_lb DOWN "haproxy: backend-1 DOWN"
sleep_until $((WARMUP + 2 * PHASE))
docker compose $C start $service >/dev/null 2>&1
event "$service start"
[ "$target" = backend ] && watch_lb UP "haproxy: backend-1 UP"
wait $k6
event "load finished"
tail -6 "$out-k6.txt"
