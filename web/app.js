const $ = (id) => document.getElementById(id);
const state = {
  world: null,
  runs: [],
  id: null,
  detail: null,
  sample: 0,
  revision: 0,
  listRevision: 0,
  playing: false,
  comparison: null,
  cancelFeedbackRun: null,
};
const canvas = $('map'),
  context = canvas.getContext('2d');
const timeline = $('timeline'),
  chart = timeline.getContext('2d');
let raster, transform, animation, playStart, playOffset;
const names = {
  nominal: 'Nominal',
  'progress-timeout': 'Progress timeout',
  'stall-recovery': 'Stall / recovery',
  'tf-loss': 'TF loss',
  cancel: 'Cancellation',
  deadline: 'Deadline',
  'blocked-goal': 'Blocked goal',
};
const statusName = { 4: 'Succeeded', 5: 'Cancelled', 6: 'Aborted' };
function node(tag, text, className) {
  const value = document.createElement(tag);
  if (text !== undefined) value.textContent = text;
  if (className) value.className = className;
  return value;
}
function message(text = '') {
  $('notice').textContent = text;
  $('notice').hidden = !text;
}
async function api(path, value) {
  const response = await fetch(
    path,
    value === undefined
      ? {}
      : {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'X-Terrain-Request': '1' },
          body: JSON.stringify(value),
        },
  );
  const result = await response.json();
  if (!response.ok) throw Error(result.error || 'Local request failed');
  return result;
}
function pairs(target, values) {
  $(target).replaceChildren(
    ...values.map(([key, value]) => {
      const row = node('div');
      row.append(node('dt', key), node('dd', value));
      return row;
    }),
  );
}
function fixed(value, digits = 3) {
  return Number.isFinite(value) ? value.toFixed(digits) : '—';
}
function seconds(ns) {
  return fixed(ns / 1e9, 2) + ' s';
}
function pause() {
  state.playing = false;
  cancelAnimationFrame(animation);
  $('play').textContent = 'Play';
}
function resize() {
  for (const [element, drawing] of [
    [canvas, context],
    [timeline, chart],
  ]) {
    const box = element.getBoundingClientRect();
    const scale = Math.min(devicePixelRatio || 1, 2);
    element.width = Math.round(box.width * scale);
    element.height = Math.round(box.height * scale);
    drawing.setTransform(scale, 0, 0, scale, 0, 0);
  }
  draw();
  drawTimeline();
}
function sourceRaster() {
  const { width, height, cells } = state.world;
  raster = document.createElement('canvas');
  raster.width = width;
  raster.height = height;
  const surface = raster.getContext('2d'),
    image = surface.createImageData(width, height);
  for (let y = 0; y < height; y++)
    for (let x = 0; x < width; x++) {
      const value = cells[y * width + x],
        color = value === 0 ? [32, 51, 50] : value === 100 ? [124, 150, 138] : [16, 27, 29];
      const offset = ((height - 1 - y) * width + x) * 4;
      image.data.set([...color, 255], offset);
    }
  surface.putImageData(image, 0, 0);
}
function point(x, y) {
  return [transform.x + x * transform.scale, transform.y - y * transform.scale];
}
function line(points, color, width, dash = []) {
  if (!points.length) return;
  context.beginPath();
  context.strokeStyle = color;
  context.lineWidth = width;
  context.setLineDash(dash);
  points.forEach((p, i) => {
    const q = point(p[0], p[1]);
    i ? context.lineTo(...q) : context.moveTo(...q);
  });
  context.stroke();
  context.setLineDash([]);
}
function marker(position, label, color) {
  const [x, y] = point(...position);
  context.strokeStyle = color;
  context.lineWidth = 1.5;
  context.beginPath();
  context.arc(x, y, 7, 0, Math.PI * 2);
  context.stroke();
  context.fillStyle = color;
  context.font = "12px 'Mona Sans'";
  context.fillText(label, x + 12, y - 9);
}
function draw() {
  const { width, height } = canvas.getBoundingClientRect();
  context.clearRect(0, 0, width, height);
  if (!state.world) return;
  const scale = Math.min((width - 70) / 6.4, (height - 80) / 6.4);
  transform = { x: width / 2, y: height / 2 + 15, scale };
  context.imageSmoothingEnabled = false;
  const { origin, resolution, width: columns, height: rows } = state.world;
  const [left, top] = point(origin[0], origin[1] + rows * resolution);
  context.drawImage(raster, left, top, columns * resolution * scale, rows * resolution * scale);
  context.font = "12px 'Mona Sans'";
  for (let value = -3; value <= 3; value++) {
    line(
      [
        [value, -3.1],
        [value, 3.1],
      ],
      '#78948a20',
      1,
    );
    line(
      [
        [-3.1, value],
        [3.1, value],
      ],
      '#78948a20',
      1,
    );
    context.fillStyle = '#a7bbb4';
    const [x] = point(value, -3.1);
    context.fillText(`${value} m`, x - 10, height - 14);
  }
  const report = state.detail?.report;
  if (!report) return;
  if ($('compare').checked && state.comparison)
    for (const attempt of state.comparison.attempts)
      line(attempt.planner.path, '#b8b2da', 2, [6, 4]);
  if ($('show-plan').checked)
    for (const attempt of report.attempts) line(attempt.planner.path, '#a8d9c480', 2);
  const samples = report.samples,
    selected = samples[state.sample];
  if ($('show-trail').checked && samples.length)
    line(
      samples.slice(0, state.sample + 1).map((s) => s.pose),
      '#e7b166',
      3,
    );
  marker(report.request.start, 'START', '#a8d9c4');
  marker(report.request.goal, 'GOAL', '#e7b166');
  if (selected) {
    const [x, y] = point(...selected.pose),
      radius = Math.max(5, 0.12 * scale);
    context.save();
    context.translate(x, y);
    context.rotate(-selected.pose[2]);
    context.setLineDash(selected.tf_published ? [] : [4, 3]);
    context.strokeStyle = selected.tf_published ? '#f4d6a4' : '#eb977f';
    context.fillStyle = '#112221e6';
    context.lineWidth = 2;
    context.beginPath();
    context.arc(0, 0, radius, 0, 2 * Math.PI);
    context.fill();
    context.stroke();
    context.setLineDash([]);
    context.beginPath();
    context.moveTo(radius + 5, 0);
    context.lineTo(-radius / 2, -radius / 2);
    context.lineTo(-radius / 2, radius / 2);
    context.closePath();
    context.fillStyle = '#e7b166';
    context.fill();
    context.restore();
  }
}
function drawTimeline() {
  const { width, height } = timeline.getBoundingClientRect();
  chart.clearRect(0, 0, width, height);
  const report = state.detail?.report;
  if (!report?.samples.length) {
    timeline.setAttribute('aria-label', 'No recorded execution selected');
    return;
  }
  const samples = report.samples,
    duration = samples.at(-1).t_ns,
    x = (time) => 32 + ((width - 42) * time) / duration;
  chart.font = "12px 'Mona Sans'";
  chart.fillStyle = '#a7bbb4';
  chart.fillText('0.5 m/s', 0, 18);
  chart.fillText('0', 18, height - 16);
  chart.strokeStyle = '#455752';
  chart.lineWidth = 1;
  chart.beginPath();
  chart.moveTo(32, height - 20);
  chart.lineTo(width, height - 20);
  chart.stroke();
  for (const event of state.detail.events)
    if (
      [
        'fault_injected',
        'recovery_started',
        'action_cancel_response',
        'controller_result',
      ].includes(event.type)
    ) {
      chart.fillStyle = event.type === 'recovery_started' ? '#a8d9c430' : '#eb977f35';
      chart.fillRect(x(event.t_ns), 0, 3, height - 20);
    }
  chart.beginPath();
  chart.strokeStyle = '#e7b166';
  chart.lineWidth = 1.5;
  samples.forEach((s, i) => {
    const y = height - 20 - (Math.max(0, s.applied[0]) / 0.5) * (height - 35);
    i ? chart.lineTo(x(s.t_ns), y) : chart.moveTo(x(s.t_ns), y);
  });
  chart.stroke();
  const selected = samples[state.sample];
  chart.strokeStyle = '#ecf1e9';
  chart.beginPath();
  chart.moveTo(x(selected.t_ns), 0);
  chart.lineTo(x(selected.t_ns), height);
  chart.stroke();
  timeline.setAttribute(
    'aria-label',
    `Applied linear velocity; selected time ${seconds(selected.t_ns)}, velocity ${fixed(selected.applied[0])} metres per second`,
  );
}
function selectedSample(index) {
  const report = state.detail?.report;
  if (!report?.samples.length) return;
  state.sample = Math.max(0, Math.min(report.samples.length - 1, index));
  const s = report.samples[state.sample];
  $('scrub').value = state.sample;
  $('clock').textContent = seconds(s.t_ns);
  $('position').textContent =
    `x ${fixed(s.pose[0])} · y ${fixed(s.pose[1])} m · yaw ${fixed(s.pose[2])} rad`;
  $('transform').textContent = s.tf_published
    ? 'TF + odometry published'
    : 'TF + odometry withheld';
  $('sample-state').textContent =
    `Sample ${state.sample + 1} / ${report.samples.length} · ${s.stall ? 'Actuator stall' : 'Plant integration'}`;
  pairs('sample', [
    ['Elapsed', seconds(s.t_ns)],
    ['Applied velocity', `${fixed(s.applied[0])} m/s`],
    ['Angular velocity', `${fixed(s.applied[1])} rad/s`],
    ['Integration step', `${fixed(s.dt_s * 1000, 2)} ms`],
    ['Footprint clearance', `${fixed(s.sample_clearance_m)} m`],
    ['Arc sampling bound', `${fixed(s.arc_sampling_slack_m * 1000)} mm`],
    ['TF published', String(s.tf_published)],
  ]);
  draw();
  drawTimeline();
}
function inspection() {
  const { report, events } = state.detail;
  $('attempts').replaceChildren(
    ...report.attempts.map((attempt, i) => {
      const row = node('div', undefined, 'attempt');
      row.append(
        node(
          'strong',
          `Attempt ${i + 1} · ${statusName[attempt.controller.status] || attempt.controller.status}`,
        ),
        node(
          'p',
          `${attempt.planner.path.length} planned poses · controller error ${attempt.controller.error_code}`,
        ),
        node('p', `${fixed(attempt.controller.elapsed_s, 2)} s observed`),
      );
      return row;
    }),
  );
  const displayed = events.filter(
    (event) => !['cmd_vel_received', 'controller_feedback'].includes(event.type),
  );
  $('events').replaceChildren(
    ...displayed.map((event) => {
      const li = node('li'),
        button = node('button');
      button.append(
        node('time', seconds(event.t_ns)),
        node('span', event.type.replaceAll('_', ' ')),
      );
      button.onclick = () => {
        pause();
        const index = report.samples.findIndex((s) => s.t_ns >= event.t_ns);
        selectedSample(index < 0 ? report.samples.length - 1 : index);
      };
      li.append(button);
      const compact = { ...event.detail };
      if (compact.path) compact.path = `${compact.path.length} poses`;
      if (compact.topics) compact.topics = `${compact.topics.length} observed topics`;
      li.append(node('code', JSON.stringify(compact)));
      return li;
    }),
  );
  pairs('source', [
    ['Map', 'Nav2 tb3_sandbox'],
    ['Map SHA256', report.source_sha256],
    ['Method SHA256', report.implementation.sha256],
    ['ROS', report.provider.ros],
    ['Middleware', report.provider.middleware],
    ['Image identity', report.execution_image_id],
    ['Started UTC', report.started_utc],
    ['Clock', 'Observed monotonic host time'],
  ]);
}
function updateCancellationFeedback(row) {
  if (!row || state.cancelFeedbackRun !== row.id) return;
  let text;
  if (row.status === 'completed')
    text = `Terminal evidence verified: ${(row.outcome || 'completed').replaceAll('_', ' ')}.`;
  else if (row.status === 'cancelled') text = 'Cancelled before execution; no action was started.';
  else if (row.status === 'interrupted' || row.status === 'failed')
    text = `Execution ${row.status}; no verified terminal evidence. ${row.error || ''}`.trim();
  else text = 'Cancellation requested; awaiting terminal action evidence.';
  $('settings-status').textContent = text;
}
async function select(id) {
  pause();
  const revision = ++state.revision;
  if (state.cancelFeedbackRun !== id) {
    state.cancelFeedbackRun = null;
    $('settings-status').textContent = '';
  }
  state.id = id;
  state.detail = null;
  state.comparison = null;
  message();
  $('export').removeAttribute('href');
  $('export').setAttribute('aria-disabled', 'true');
  $('scrub').disabled = $('play').disabled = $('start').disabled = true;
  $('position').textContent = $('transform').textContent = $('clock').textContent = '—';
  $('sample-state').textContent = 'No verified run selected';
  $('duration').textContent = '—';
  pairs('facts', []);
  pairs('sample', []);
  pairs('source', []);
  $('events').replaceChildren();
  $('attempts').replaceChildren();
  draw();
  drawTimeline();
  const row = state.runs.find((r) => r.id === id);
  if (!row) return;
  $('outcome').textContent = row.outcome || row.status;
  $('cancel').disabled = !['queued', 'running'].includes(row.status);
  if (row.status !== 'completed') {
    $('sample-state').textContent = `Local execution: ${row.status}`;
    return;
  }
  try {
    const detail = await api(`/api/runs/${id}`);
    if (revision !== state.revision) return;
    state.detail = detail;
    const { report } = detail;
    $('scrub').max = Math.max(0, report.samples.length - 1);
    $('scrub').disabled = $('play').disabled = $('start').disabled = !report.samples.length;
    $('export').href = `/api/runs/${id}/export`;
    $('export').setAttribute('aria-disabled', 'false');
    $('outcome').textContent = report.outcome.replaceAll('_', ' ');
    pairs('facts', [
      ['Planner', report.request.planner],
      ['Controller', 'Regulated pure pursuit'],
      ['Goal distance', `${fixed(report.goal_error_m)} m`],
      ['Action attempts', report.attempts.length],
      ['Evidence events', report.events.count],
    ]);
    $('duration').textContent =
      `${seconds(report.samples.at(-1)?.t_ns || 0)} observed · 0.12 m radius`;
    inspection();
    selectedSample(report.samples.length - 1);
    const other = state.runs.find(
      (r) =>
        r.retained &&
        r.request.scenario === 'nominal' &&
        r.request.planner !== report.request.planner,
    );
    if (other) {
      const alternative = await api(`/api/runs/${other.id}`);
      if (revision === state.revision) {
        state.comparison = alternative.report;
        draw();
      }
    }
  } catch (error) {
    if (revision === state.revision) message(error.message);
  }
}
async function refresh(initial = false) {
  const ticket = ++state.listRevision,
    selected = state.revision;
  const rows = await api('/api/runs');
  if (ticket !== state.listRevision) return;
  state.runs = rows;
  $('runs').replaceChildren(
    ...rows.map((row) => {
      const option = node(
        'option',
        `${names[row.request.scenario]} · ${row.request.planner} · ${row.outcome || row.status} · ${row.retained ? 'Retained' : `Local ${row.id.slice(0, 8)}`}`,
      );
      option.value = row.id;
      return option;
    }),
  );
  if (state.id && rows.some((row) => row.id === state.id)) $('runs').value = state.id;
  if (selected !== state.revision) return;
  if (initial && rows.length) await select(rows[0].id);
  else {
    const current = rows.find((row) => row.id === state.id);
    updateCancellationFeedback(current);
    $('cancel').disabled = !current || !['queued', 'running'].includes(current.status);
    if (current && !state.detail) {
      $('outcome').textContent = current.status;
      if (current.status === 'completed') await select(current.id);
    }
  }
}
$('runs').onchange = () => select($('runs').value);
$('scrub').oninput = () => {
  pause();
  selectedSample(Number($('scrub').value));
};
$('start').onclick = () => {
  pause();
  selectedSample(0);
};
$('play').onclick = () => {
  if (state.playing) return pause();
  const report = state.detail?.report;
  if (!report?.samples.length) return;
  if (state.sample === report.samples.length - 1) selectedSample(0);
  state.playing = true;
  $('play').textContent = 'Pause';
  playStart = performance.now();
  playOffset = report.samples[state.sample].t_ns / 1e6;
  const tick = (clock) => {
    if (!state.playing) return;
    const target = (playOffset + clock - playStart) * 1e6;
    let index = state.sample;
    while (index + 1 < report.samples.length && report.samples[index + 1].t_ns <= target) index++;
    selectedSample(index);
    if (index === report.samples.length - 1) pause();
    else animation = requestAnimationFrame(tick);
  };
  animation = requestAnimationFrame(tick);
};
document.addEventListener('visibilitychange', () => {
  if (document.hidden) pause();
});
matchMedia('(prefers-reduced-motion: reduce)').addEventListener('change', pause);
for (const id of ['show-plan', 'show-trail', 'compare']) $(id).onchange = draw;
$('fit').onclick = resize;
function inspector(open) {
  $('inspector').hidden = !open;
  $('inspect-open').setAttribute('aria-expanded', String(open));
}
$('inspect-open').onclick = () => inspector($('inspector').hidden);
$('inspect-close').onclick = () => inspector(false);
document.querySelectorAll('[data-panel]').forEach((button) => {
  button.onclick = () => {
    document
      .querySelectorAll('[data-panel]')
      .forEach((item) => item.setAttribute('aria-pressed', String(item === button)));
    for (const id of ['route', 'events', 'source'])
      $(`${id}-panel`).hidden = id !== button.dataset.panel;
  };
});
$('configure-open').onclick = () => {
  state.cancelFeedbackRun = null;
  $('settings-status').textContent = '';
  $('settings').showModal();
};
$('settings-close').onclick = () => $('settings').close();
$('scenario').onchange = () => {
  $('goal-x').value = $('scenario').value === 'blocked-goal' ? 0 : 1.5;
  $('goal-y').value = $('scenario').value === 'blocked-goal' ? -1 : 1.5;
};
$('run-form').onsubmit = async (event) => {
  event.preventDefault();
  const selected = state.revision;
  $('submit').disabled = true;
  try {
    const row = await api('/api/runs', {
      key: crypto.randomUUID(),
      request: {
        scenario: $('scenario').value,
        planner: $('planner').value,
        start: [Number($('start-x').value), Number($('start-y').value)],
        goal: [Number($('goal-x').value), Number($('goal-y').value)],
      },
    });
    await refresh();
    if (selected === state.revision) {
      $('runs').value = row.id;
      await select(row.id);
    }
    $('settings').close();
  } catch (error) {
    $('settings-status').textContent = error.message;
  } finally {
    $('submit').disabled = false;
  }
};
$('cancel').onclick = async () => {
  const row = state.runs.find((r) => r.id === state.id);
  if (!row) return;
  try {
    $('cancel').disabled = true;
    const accepted = await api(`/api/runs/${row.id}/cancel`, { revision: row.revision });
    if (state.id !== row.id) return;
    state.cancelFeedbackRun = row.id;
    updateCancellationFeedback(accepted);
    await refresh();
  } catch (error) {
    if (state.id === row.id) $('settings-status').textContent = error.message;
  }
};
new ResizeObserver(resize).observe(canvas.parentElement);
try {
  state.world = await api('/api/map');
  sourceRaster();
  await document.fonts.ready;
  await refresh(true);
  resize();
  setInterval(() => refresh().catch((error) => message(error.message)), 1500);
} catch (error) {
  message(error.message);
}
