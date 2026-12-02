// Лаба 10, 2.4 — відмова компонента під навантаженням (Graceful Degradation). Запускає failure-under-load.sh.
// Безперервне навантаження сценарію C (SCENARIO=c, за замовчуванням) або A (SCENARIO=a) на сталому рівні VUS;
// кожен запит позначено фазою (warmup / before / failure / after) і 5-секундним вікном `w` — так видно і середнє
// по фазах, і саму яму та відновлення в часі. Зупиняє / запускає компонент сам скрипт оболонки: він чекає рядка
// LOAD STARTED і відлічує час від нього, тож межі фаз тут і там збігаються з точністю до секунди.
//   VUS (C — 100, A — 25: нижче точки насичення, див. docs/lab10/attribution.md), WARMUP=120, PHASE=60 (секунди).
// Розігрів 120 с: щойно піднятий стек під 100 VU виходить на плато лише за ≈ 2 хв (JIT, пули, кеш БД) — коротший
// розігрів змішав би «до» з холодним стартом.
import exec from 'k6/execution';
import * as workflowScenario from './scenario-c-workflow.js';
import * as readScenario from './scenario-a-read.js';
import { SUMMARY_TREND_STATS } from './lib.js';

const SCENARIO = __ENV.SCENARIO || 'c';
const VUS = Number(__ENV.VUS || (SCENARIO === 'a' ? 25 : 100));
const WARMUP = Number(__ENV.WARMUP || 120);
const PHASE = Number(__ENV.PHASE || 60);
const WINDOW = 5;
const TOTAL = WARMUP + 3 * PHASE;
const PHASES = ['before', 'failure', 'after'];
const NAMES = SCENARIO === 'a' ? ['results', 'poll_details', 'catalog']
  : ['catalog', 'poll_details', 'vote', 'results', 'create_poll', 'publish', 'close'];

const thresholds = {};
const watch = (selector) => {
  thresholds[`http_req_duration{${selector}}`] = ['max>=0'];
  thresholds[`http_req_failed{${selector}}`] = ['rate>=0'];
  thresholds[`http_reqs{${selector}}`] = ['count>=0'];
};
for (const p of PHASES) {
  watch(`phase:${p}`);
  for (const n of NAMES) watch(`phase:${p},name:${n}`);
}
for (let w = 0; w < Math.ceil(TOTAL / WINDOW); w++) watch(`w:${String(w).padStart(3, '0')}`);

export const options = {
  scenarios: { load: { executor: 'constant-vus', exec: 'work', vus: VUS, duration: `${TOTAL}s`, gracefulStop: '5s' } },
  thresholds,
  summaryTrendStats: SUMMARY_TREND_STATS,
  setupTimeout: '180s',
};

export function setup() {
  const data = SCENARIO === 'a' ? readScenario.setup() : workflowScenario.setup();
  data.startedAt = Date.now();
  console.log(`LOAD STARTED ${data.startedAt}`);
  return data;
}

export function work(data) {
  const t = (Date.now() - data.startedAt) / 1000;
  const phase = t < WARMUP ? 'warmup' : PHASES[Math.min(2, Math.floor((t - WARMUP) / PHASE))];
  exec.vu.metrics.tags.phase = phase;
  exec.vu.metrics.tags.w = String(Math.floor(t / WINDOW)).padStart(3, '0');
  if (SCENARIO === 'a') readScenario.read(data);
  else workflowScenario.workflow(data);
}

export function handleSummary(data) {
  const m = (k) => (data.metrics[k] || {}).values || {};
  const fmt = (v) => (v === undefined ? '-' : v.toFixed(1));
  let out = `\nfailure under load: ${SCENARIO.toUpperCase()}, ${VUS} VUs, phases of ${PHASE}s\n`;
  out += 'phase      RPS     p50 ms  p95 ms  p99 ms  max ms  errors %\n';
  for (const p of PHASES) {
    const d = m(`http_req_duration{phase:${p}}`);
    out += `${p.padEnd(9)} ${String(Math.round((m(`http_reqs{phase:${p}}`).count || 0) / PHASE)).padStart(5)}  ` +
      `${fmt(d.med).padStart(6)}  ${fmt(d['p(95)']).padStart(6)}  ${fmt(d['p(99)']).padStart(6)}  ` +
      `${fmt(d.max).padStart(6)}  ${((m(`http_req_failed{phase:${p}}`).rate || 0) * 100).toFixed(2).padStart(7)}\n`;
  }
  const stamp = new Date().toISOString().replace(/[:.]/g, '-');
  const tag = __ENV.RUN_TAG ? `-${__ENV.RUN_TAG}` : '';
  const { tokens, ...setupData } = data.setup_data || {};
  const saved = { ...data, setup_data: setupData,
    schedule: { scenario: SCENARIO, vus: VUS, warmup: WARMUP, phase: PHASE, window: WINDOW } };
  return { stdout: out, [`results/scenario-failure${tag}-${stamp}.json`]: JSON.stringify(saved, null, 1) };
}
