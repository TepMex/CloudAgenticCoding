import test from 'node:test';
import assert from 'node:assert/strict';
import { DAY, defaults, mean, sample } from './model.js';

test('fixed thread length and free switches remove the effect entirely', () => {
  for (let d = 1; d <= 60; d++) {
    const x = mean(d, { ...defaults, elastic: false, cost: 0 });
    assert.equal(x.messages, 30);
    assert.equal(x.load, 30);
    assert.ok(x.switches <= Math.min(30, DAY / d));
  }
});

test('reference scenario agrees with simulation from the article', () => {
  const x = mean(20, defaults);
  assert.ok(Math.abs(x.messages - 24.35) < 0.1);
  assert.ok(Math.abs(x.switches - 15.29) < 0.1);
  assert.ok(Math.abs(x.onTime - 0.9225) < 0.001);
  assert.ok(mean(60, defaults).wait > 37);
});

test('paired days are replayable and responses land on the grid', () => {
  for (const seed of [1, 452, 1000000]) {
    const config = { ...defaults, seed };
    const baseline = sample(1, config);
    for (const d of [1, 7, 20, 60]) {
      const a = sample(d, config);
      assert.deepEqual(a, sample(d, config));
      assert.equal(a.starts, baseline.starts);
      assert.ok(a.events.every(([t, n]) => t > 0 && t <= DAY && t % d === 0 && n >= 1));
    }
  }
});

test('simulated mean batch counts match the analytic model for complete cycles', () => {
  for (const d of [1, 20, 60]) {
    const n = 1800;
    let switches = 0,
      messages = 0;
    for (let seed = 1; seed <= n; seed++) {
      const { events } = sample(d, { ...defaults, seed });
      switches += events.length;
      for (const [, count] of events) messages += count;
    }
    const expected = mean(d, defaults);
    assert.ok(Math.abs(switches / n - expected.switches) < 0.9);
    assert.ok(Math.abs(messages / n - expected.messages) < 1);
  }
});
