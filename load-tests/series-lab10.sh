#!/usr/bin/env bash
# Лаба 10, 2.2 (ADR 0071): Lab 5 Baseline проти Final Architecture на одному стенді (8 потоків), профіль лаби 5.
#   bash load-tests/series-lab10.sh                      # з кореня репозиторію, ≈ 2 год
#   REPS="1" ONLY="b" bash load-tests/series-lab10.sh    # лише вибрані повтори / сценарії (a b c c-ext)
# «Lab 5 Baseline» — код коміту 09ddfda у робочому дереві ../highload-lab5-baseline з образом backend:lab5
# (див. runbook, «Lab 10 stand»); «Final» — поточний код з усіма перемикачами за замовчуванням.
# Кожен прогін — на щойно піднятому стеку з чистою БД (ADR 0047); повтори «по колу» (повтор 1 обох конфігурацій,
# потім повтор 2…), щоб дрейф машини розподілився між ними (ADR 0064). Готові прогони пропускаються (є JSON з тією
# самою міткою), тож перервану серію можна просто запустити знову. Звіт — series-lab10-report.py.
cd "$(dirname "$0")/.." || exit 1
export MSYS_NO_PATHCONV=1
set -o pipefail
OV=load-tests/docker-compose.loadtest-lab10.yml
C="-f docker-compose.yml -f $OV"
L5="-p polling-platform -f ../highload-lab5-baseline/docker-compose.yml -f load-tests/docker-compose.loadtest-lab10-lab5.yml"
R=load-tests/results
[ -f ../highload-lab5-baseline/docker-compose.yml ] || { echo "no ../highload-lab5-baseline worktree (runbook: Lab 10 stand)"; exit 1; }

started=$(date +%s)
step() { echo "[$(( ($(date +%s) - started) / 60 )) min] $*"; }
selected() { [ -z "${ONLY:-}" ] || [[ " $ONLY " == *" $1 "* ]]; }
clean() { docker compose $L5 down -v --remove-orphans >/dev/null 2>&1; docker compose $C down -v --remove-orphans >/dev/null 2>&1; }
# HAProxy повертає backend у пул після кількох своїх перевірок: `up --wait` цього не чекає, тому — до першого логіну 200.
wait_login() {
  for _ in $(seq 1 90); do
    [ "$(curl -s -o /dev/null -w '%{http_code}' -X POST localhost:8080/api/auth/login -H 'Content-Type: application/json' \
      -d '{"email":"user001@example.com","password":"Password123!"}')" = 200 ] && return 0
    sleep 2
  done
  return 1
}
# fresh <lab5|final> — чистий стек потрібної конфігурації (SEED_USERS береться з оточення).
fresh() {
  clean
  if [ "$1" = lab5 ]; then docker compose $L5 up -d --wait >/dev/null 2>&1
  else docker compose $C up -d --wait >/dev/null 2>&1; fi
  wait_login || { echo "stack $1 did not answer login 200"; exit 1; }
}
# run <lab5|final> <rep> <id> <scenario> [k6 -e ...]
run() {
  local cfg=$1 rep=$2 id=$3 scenario=$4; shift 4
  local tag="l10-$id-$cfg-r$rep"
  selected "$id" || return 0
  if ls $R/$scenario-$tag-*.json >/dev/null 2>&1; then step "skip $tag (done)"; return 0; fi
  step "$scenario / $tag"
  fresh "$cfg"
  # K6_EXTRA — для перевірки самого скрипта коротким профілем, напр. K6_EXTRA="LEVELS=10,50 STEP=10 WARMUP=5".
  OVERLAY=$OV bash load-tests/run.sh "$scenario" "$tag" "$@" ${K6_EXTRA:-} > "$R/$scenario-$tag-k6.txt" 2>&1
  ls $R/$scenario-$tag-*.json >/dev/null 2>&1 || { echo "k6 produced no JSON, see $R/$scenario-$tag-k6.txt"; exit 1; }
}

step "building both images"
docker compose $L5 build >/dev/null 2>&1 && docker compose $C build >/dev/null 2>&1 || { echo "build failed"; exit 1; }
for rep in ${REPS:-1 2 3}; do
  for cfg in lab5 final; do
    run $cfg $rep a scenario-a-read
    run $cfg $rep b scenario-b-write
    run $cfg $rep c scenario-c-workflow
    # 800 VU — 800 різних користувачів (один VU = один користувач): більший сід лише для цього прогону, як у лабі 5.
    SEED_USERS=800 run $cfg $rep c-ext scenario-c-workflow LEVELS=200,400,800 USERS=800
  done
done

step "done, restoring the default stack"
clean
docker compose up -d --wait >/dev/null 2>&1
[ -n "${K6_EXTRA:-}" ] || { python load-tests/series-lab10-report.py > docs/lab10/comparison-tables.md && echo "report: docs/lab10/comparison-tables.md"; }
