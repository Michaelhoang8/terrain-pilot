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
  nominal: 'Nothing goes wrong',
  'progress-timeout': 'Told to hurry too much',
  'stall-recovery': 'Wheels stall, then tries again',
  'tf-loss': 'Stops hearing where it is',
  cancel: 'Cancelled',
  deadline: 'Runs out of time',
  'blocked-goal': 'Goal is inside a wall',
};
const statusName = { 4: 'Succeeded', 5: 'Cancelled', 6: 'Gave up' };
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
        color = value === 0 ? [255, 255, 255] : value === 100 ? [20, 33, 61] : [31, 91, 74];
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
  context.font = "600 14px Karla";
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
  context.font = "600 14px Karla";
  for (let value = -3; value <= 3; value++) {
    line(
      [
        [value, -3.1],
        [value, 3.1],
      ],
      '#1f5b4a22',
      1,
    );
    line(
      [
        [-3.1, value],
        [3.1, value],
      ],
      '#1f5b4a22',
      1,
    );
    context.fillStyle = '#d9ece5';
    const [x] = point(value, -3.1);
    context.fillText(`${value} m`, x - 10, height - 14);
  }
  const report = state.detail?.report;
  if (!report) return;
  if ($('compare').checked && state.comparison)
    for (const attempt of state.comparison.attempts)
      line(attempt.planner.path, '#7a4fb5', 2, [6, 4]);
  if ($('show-plan').checked)
    for (const attempt of report.attempts) line(attempt.planner.path, '#1565c0', 2);
  const samples = report.samples,
    selected = samples[state.sample];
  if ($('show-trail').checked && samples.length)
    line(
      samples.slice(0, state.sample + 1).map((s) => s.pose),
      '#e4322b',
      3,
    );
  marker(report.request.start, 'Start', '#1565c0');
  marker(report.request.goal, 'Goal', '#e4322b');
  if (selected) {
    const [x, y] = point(...selected.pose),
      radius = Math.max(5, 0.12 * scale);
    context.save();
    context.translate(x, y);
    context.rotate(-selected.pose[2]);
    context.setLineDash(selected.tf_published ? [] : [4, 3]);
    context.strokeStyle = selected.tf_published ? '#e4322b' : '#e4322b';
    context.fillStyle = '#ffffffe6';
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
    context.fillStyle = '#e4322b';
    context.fill();
    context.restore();
  }
}
function drawTimeline() {
  const { width, height } = timeline.getBoundingClientRect();
  chart.clearRect(0, 0, width, height);
  const report = state.detail?.report;
  if (!report?.samples.length) {
    timeline.setAttribute('aria-label', 'Nothing selected');
    return;
  }
  const samples = report.samples,
    duration = samples.at(-1).t_ns,
    x = (time) => 32 + ((width - 42) * time) / duration;
  chart.font = "600 14px Karla";
  chart.fillStyle = '#4c6159';
  chart.fillText('0.5 m/s', 0, 18);
  chart.fillText('0', 18, height - 16);
  chart.strokeStyle = '#8aa39a';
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
      chart.fillStyle = event.type === 'recovery_started' ? '#2f9e4480' : '#ffc629';
      chart.fillRect(x(event.t_ns), 0, 3, height - 20);
    }
  chart.beginPath();
  chart.strokeStyle = '#e4322b';
  chart.lineWidth = 1.5;
  samples.forEach((s, i) => {
    const y = height - 20 - (Math.max(0, s.applied[0]) / 0.5) * (height - 35);
    i ? chart.lineTo(x(s.t_ns), y) : chart.moveTo(x(s.t_ns), y);
  });
  chart.stroke();
  const selected = samples[state.sample];
  chart.strokeStyle = '#14213d';
  chart.beginPath();
  chart.moveTo(x(selected.t_ns), 0);
  chart.lineTo(x(selected.t_ns), height);
  chart.stroke();
  timeline.setAttribute(
    'aria-label',
    `Speed at ${seconds(selected.t_ns)} is ${fixed(selected.applied[0])} metres per second`,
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
    `x ${fixed(s.pose[0], 2)} m, y ${fixed(s.pose[1], 2)} m, facing ${Math.round((s.pose[2] * 180) / Math.PI)}°`;
  $('transform').textContent = s.tf_published
    ? 'Knows where it is'
    : 'Not told where it is';
  $('sample-state').textContent =
    `Moment ${state.sample + 1} of ${report.samples.length}${s.stall ? ', wheels stalled' : ''}`;
  pairs('sample', [
    ['Time', seconds(s.t_ns)],
    ['Speed', `${fixed(s.applied[0])} m/s`],
    ['Turning', `${fixed(s.applied[1])} rad/s`],
    ['Step', `${fixed(s.dt_s * 1000, 2)} ms`],
    ['Gap to the nearest wall', `${fixed(s.sample_clearance_m)} m`],
    ['Most the gap could be off', `${fixed(s.arc_sampling_slack_m * 1000)} mm`],
    ['Knows where it is', s.tf_published ? 'yes' : 'no'],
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
          `Try ${i + 1}: ${statusName[attempt.controller.status] || attempt.controller.status}`,
        ),
        node(
          'p',
          `${attempt.planner.path.length} points in the plan${attempt.controller.error_code ? `, error ${attempt.controller.error_code}` : ''}`,
        ),
        node('p', `${fixed(attempt.controller.elapsed_s, 2)} s`),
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
    ['Map file', report.source_sha256],
    ['Our code', report.implementation.sha256],
    ['ROS', report.provider.ros],
    ['Middleware', report.provider.middleware],
    ['Container', report.execution_image_id],
    ['Started', report.started_utc],
    ['Clock', 'Time on the computer that ran it'],
  ]);
}
function updateCancellationFeedback(row) {
  if (!row || state.cancelFeedbackRun !== row.id) return;
  let text;
  if (row.status === 'completed')
    text = `Finished: ${(row.outcome || 'completed').replaceAll('_', ' ')}.`;
  else if (row.status === 'cancelled') text = 'Cancelled before it started.';
  else if (row.status === 'interrupted' || row.status === 'failed')
    text = `Drive ${row.status}, so there is nothing to show. ${row.error || ''}`.trim();
  else text = 'Cancelling. Waiting for the robot to stop.';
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
  $('sample-state').textContent = 'Nothing selected';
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
    $('sample-state').textContent = `Drive ${row.status}`;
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
      
      ['Stopped this far from the goal', `${fixed(report.goal_error_m)} m`],
      ['Tries', report.attempts.length],
      ['Things recorded', report.events.count],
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
        `${names[row.request.scenario]}, ${row.request.planner === 'AStar' ? 'A*' : row.request.planner}${row.retained ? '' : `, yours ${row.id.slice(0, 8)}`}`,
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
