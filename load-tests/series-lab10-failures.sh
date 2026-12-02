#!/usr/bin/env bash
# Лаба 10, 2.4: відмови Final під навантаженням — backend, Redis, репліка (C) і репліка під чистим читанням (A).
#   bash load-tests/series-lab10-failures.sh                    # з кореня репозиторію, ≈ 1 год
#   REPS="1" ONLY="backend" bash load-tests/series-lab10-failures.sh
# Кожен прогін — failure-under-load.sh на щойно піднятому стеку (ADR 0047), повтори по колу, готові пропускаються.
# Звіт — series-lab10-failures-report.py → docs/lab10/failure-tables.md.
cd "$(dirname "$0")/.." || exit 1
export MSYS_NO_PATHCONV=1
OV=load-tests/docker-compose.loadtest-lab10.yml
C="-f docker-compose.yml -f $OV"
R=load-tests/results

started=$(date +%s)
step() { echo "[$(( ($(date +%s) - started) / 60 )) min] $*"; }
selected() { [ -z "${ONLY:-}" ] || [[ " $ONLY " == *" $1 "* ]]; }
wait_login() {
  for _ in $(seq 1 90); do
    [ "$(curl -s -o /dev/null -w '%{http_code}' -X POST localhost:8080/api/auth/login -H 'Content-Type: application/json' \
      -d '{"email":"user001@example.com","password":"Password123!"}')" = 200 ] && return 0
    sleep 2
  done
  return 1
}
# one <target> <scenario a|c> <rep>
one() {
  local target=$1 scenario=$2 rep=$3 tag="l10-fail-$1-$2-r$3"
  selected "$target" || return 0
  if ls $R/scenario-failure-$tag-2*.json >/dev/null 2>&1; then step "skip $tag (done)"; return 0; fi
  step "$tag"
  docker compose $C down -v --remove-orphans >/dev/null 2>&1
  docker compose $C up -d --wait >/dev/null 2>&1
  wait_login || { echo "stack did not answer login 200"; exit 1; }
  SCENARIO=$scenario bash load-tests/failure-under-load.sh "$target" "$tag" > "$R/scenario-failure-$tag-run.txt" 2>&1
  ls $R/scenario-failure-$tag-2*.json >/dev/null 2>&1 || { echo "no JSON, see $R/scenario-failure-$tag-run.txt"; exit 1; }
}

step "building the image"
docker compose $C build >/dev/null 2>&1 || { echo "build failed"; exit 1; }
for rep in ${REPS:-1 2}; do
  one backend c $rep
  one redis c $rep
  one replica c $rep
  one replica a $rep
done

step "done, restoring the default stack"
docker compose $C down -v --remove-orphans >/dev/null 2>&1
docker compose up -d --wait >/dev/null 2>&1
python load-tests/series-lab10-failures-report.py > docs/lab10/failure-tables.md && echo "report: docs/lab10/failure-tables.md"
