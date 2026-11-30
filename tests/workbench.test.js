import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const source = readFileSync(new URL('../web/app.js', import.meta.url), 'utf8');

function harness() {
  const elements = new Map();
  const $ = (id) => {
    if (!elements.has(id))
      elements.set(id, {
        replaceChildren(...children) {
          this.children = children;
        },
        removeAttribute(key) {
          delete this[key];
        },
        setAttribute(key, value) {
          this[key] = value;
        },
      });
    return elements.get(id);
  };
  const pending = [],
    selections = [];
  const state = { revision: 0, listRevision: 0, id: null, runs: [] };
  const context = {
    $,
    state,
    names: { nominal: 'Nominal' },
    node: (tag, text) => ({ textContent: text }),
    api: () => new Promise((resolve) => pending.push(resolve)),
    select: async (id) => selections.push(id),
  };
  const begin = source.indexOf('async function refresh(');
  const end = source.indexOf("$('runs').onchange", begin);
  vm.createContext(context);
  vm.runInContext(
    source.slice(source.indexOf('function updateCancellationFeedback('), source.indexOf('async function select(id)')),
    context,
  );
  vm.runInContext(source.slice(begin, end), context);
  return { context, state, pending, selections, $ };
}
const row = (id) => ({
  id,
  status: 'completed',
  request: { scenario: 'nominal', planner: 'AStar' },
});

test('old list response cannot replace a newer listing', async () => {
  const h = harness();
  const old = vm.runInContext('refresh()', h.context);
  const latest = vm.runInContext('refresh()', h.context);
  h.pending[1]([row('new')]);
  await latest;
  h.pending[0]([row('old')]);
  await old;
  assert.equal(h.state.runs[0].id, 'new');
  assert.match(h.$('runs').children[0].textContent, /Local new$/);
});

test('initial listing does not auto-select over a newer explicit selection', async () => {
  const h = harness();
  const pending = vm.runInContext('refresh(true)', h.context);
  h.state.revision++;
  h.state.id = 'chosen';
  h.pending[0]([{ ...row('default'), retained: true }, row('chosen')]);
  await pending;
  assert.deepEqual(h.selections, []);
  assert.equal(h.$('runs').value, 'chosen');
  assert.match(h.$('runs').children[0].textContent, /Retained$/);
  assert.match(h.$('runs').children[1].textContent, /Local chosen$/);
});

test('unchanged initial selection and completed pending run can auto-load', async () => {
  const h = harness();
  let pending = vm.runInContext('refresh(true)', h.context);
  h.pending.shift()([row('default')]);
  await pending;
  assert.deepEqual(h.selections, ['default']);
  h.state.id = 'queued';
  h.state.cancelFeedbackRun = 'queued';
  pending = vm.runInContext('refresh()', h.context);
  h.pending.shift()([{ ...row('queued'), outcome: 'cancelled' }]);
  await pending;
  assert.deepEqual(h.selections, ['default', 'queued']);
  assert.equal(h.$('settings-status').textContent, 'Terminal evidence verified: cancelled.');
});

test('cancellation feedback tracks terminal outcomes without attributing another run', () => {
  const h = harness();
  h.state.cancelFeedbackRun = 'chosen';
  const update = (status, outcome, error) => {
    h.context.current = { id: 'chosen', status, outcome, error };
    vm.runInContext('updateCancellationFeedback(current)', h.context);
    return h.$('settings-status').textContent;
  };
  assert.match(update('cancelling'), /awaiting terminal/);
  assert.equal(update('completed', 'controller_failed'), 'Terminal evidence verified: controller failed.');
  assert.equal(update('cancelled'), 'Cancelled before execution; no action was started.');
  assert.match(update('interrupted', undefined, 'Owned runner stopped'), /no verified terminal evidence.*Owned runner stopped/);
  h.context.current = { id: 'different', status: 'completed', outcome: 'succeeded' };
  const before = h.$('settings-status').textContent;
  vm.runInContext('updateCancellationFeedback(current)', h.context);
  assert.equal(h.$('settings-status').textContent, before);
});

test('old detail cannot restore output after a newer pending selection', async () => {
  const h = harness();
  Object.assign(h.context, {
    pause() {},
    message() {},
    pairs() {},
    draw() {},
    drawTimeline() {},
  });
  h.state.runs = [row('old'), { ...row('new'), status: 'running' }];
  const begin = source.indexOf('async function select(id)');
  const end = source.indexOf('async function refresh(', begin);
  vm.runInContext(source.slice(begin, end), h.context);
  const old = vm.runInContext("select('old')", h.context);
  await vm.runInContext("select('new')", h.context);
  h.pending[0]({ report: { id: 'wrong' } });
  await old;
  assert.equal(h.state.id, 'new');
  assert.equal(h.state.detail, null);
  assert.equal(h.$('export')['aria-disabled'], 'true');
  assert.equal(h.$('scrub').disabled, true);
});
