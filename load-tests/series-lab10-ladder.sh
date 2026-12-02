#!/usr/bin/env bash
# Лаба 10, 2.3 (ADR 0071): драбина атрибуції L0 → L4 на поточному коді і межі масштабованості фінальної системи.
#   bash load-tests/series-lab10-ladder.sh                       # з кореня репозиторію, ≈ 2 год 40 хв
#   REPS="1" ONLY="L0 L4" bash load-tests/series-lab10-ladder.sh  # лише вибрані повтори / сходинки (L0…L4, limits)
# Сходинка вмикає одне покращення поверх попередньої (таблиця — docs/lab10/plan.md, етап 3):
#   L0 — нічого (поведінка лаби 5) · L1 + репліка (лаба 6) · L2 + другий шард (лаба 7) · L3 + lock, TTL jitter і
#   негативний кеш (лаба 8) · L4 = Final + auto-prepare (лаба 9).
# Сценарії A / B / C у профілі лаби 5, з розкладом затримок за типом запиту (BY_NAME). «limits» — Final під навантаженням
# ×2 і ×5 від свого насичення в C (200 VU → 400 / 1000 VU) — для Scaling Limits.
# Свіжий стек на кожен прогін, повтори по колу, готові прогони пропускаються — як series-lab10.sh. Звіт —
# series-lab10-ladder-report.py.
cd "$(dirname "$0")/.." || exit 1
export MSYS_NO_PATHCONV=1
set -o pipefail
OV=load-tests/docker-compose.loadtest-lab10.yml
C="-f docker-compose.yml -f $OV"
R=load-tests/results

# Перемикачі сходинок (змінні docker-compose.yml). Усе, чого тут немає, — за замовчуванням, як у Final.
OFF5="READ_REPLICA_ENABLED=false STICKY_TTL_SECONDS=0"
OFF7="SHARD_COUNT=1"
OFF8="RESULTS_STAMPEDE_PROTECTION=SingleFlight RESULTS_NEGATIVE_CACHING=false RESULTS_TTL_JITTER=0"
OFF9="DB_MAX_AUTO_PREPARE=0"
declare -A LADDER=(
  [L0]="$OFF5 $OFF7 $OFF8 $OFF9"
  [L1]="$OFF7 $OFF8 $OFF9"
  [L2]="$OFF8 $OFF9"
  [L3]="$OFF9"
  [L4]=""
)

started=$(date +%s)
step() { echo "[$(( ($(date +%s) - started) / 60 )) min] $*"; }
selected() { [ -z "${ONLY:-}" ] || [[ " $ONLY " == *" $1 "* ]]; }
clean() { docker compose $C down -v --remove-orphans >/dev/null 2>&1; }
wait_login() {
  for _ in $(seq 1 90); do
    [ "$(curl -s -o /dev/null -w '%{http_code}' -X POST localhost:8080/api/auth/login -H 'Content-Type: application/json' \
      -d '{"email":"user001@example.com","password":"Password123!"}')" = 200 ] && return 0
    sleep 2
  done
  return 1
}
# fresh <L0…L4> — чистий стек сходинки; перемикачі й SEED_USERS — через оточення docker compose.
fresh() {
  clean
  env ${LADDER[$1]} docker compose $C up -d --wait >/dev/null 2>&1
  wait_login || { echo "stack $1 did not answer login 200"; exit 1; }
}
# run <L0…L4> <rep> <id> <scenario> <names> [k6 -e ...]
run() {
  local cfg=$1 rep=$2 id=$3 scenario=$4 names=$5; shift 5
  local tag="l10-$id-$cfg-r$rep"
  if ls $R/$scenario-$tag-*.json >/dev/null 2>&1; then step "skip $tag (done)"; return 0; fi
  step "$scenario / $tag"
  fresh "$cfg"
  OVERLAY=$OV bash load-tests/run.sh "$scenario" "$tag" "BY_NAME=$names" "$@" ${K6_EXTRA:-} > "$R/$scenario-$tag-k6.txt" 2>&1
  ls $R/$scenario-$tag-*.json >/dev/null 2>&1 || { echo "k6 produced no JSON, see $R/$scenario-$tag-k6.txt"; exit 1; }
}

step "building the image"
docker compose $C build >/dev/null 2>&1 || { echo "build failed"; exit 1; }
for rep in ${REPS:-1 2}; do
  for cfg in L0 L1 L2 L3 L4; do
    selected "$cfg" || continue
    run $cfg $rep ladder-a scenario-a-read results,poll_details,catalog
    run $cfg $rep ladder-b scenario-b-write vote
    run $cfg $rep ladder-c scenario-c-workflow catalog,poll_details,vote,results,create_poll,publish,close
  done
  if selected limits; then
    SEED_USERS=1000 run L4 $rep limits scenario-c-workflow catalog,poll_details,vote,results,create_poll,publish,close \
      LEVELS=200,400,1000 USERS=1000
  fi
done

step "done, restoring the default stack"
clean
docker compose up -d --wait >/dev/null 2>&1
[ -n "${K6_EXTRA:-}" ] || { python load-tests/series-lab10-ladder-report.py > docs/lab10/attribution-tables.md && echo "report: docs/lab10/attribution-tables.md"; }
