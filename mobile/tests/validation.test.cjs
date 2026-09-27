const {test} = require('node:test');
const assert = require('node:assert/strict');
const {normalizeSets} = require('../src/validation.ts');
const base = {weight: '100', reps: '5', rir: '2', set_type: 'work', include_in_estimate: true};
test('unknown RIR stays unknown; zero stays zero', () => {
  assert.equal(normalizeSets([{...base, rir: ''}])[0].rir, null);
  assert.equal(normalizeSets([{...base, rir: '  '}])[0].rir, null);
  assert.equal(normalizeSets([{...base, rir: '0'}])[0].rir, 0);
});
test('preserves load without converting twice, and keeps excluded workload', () => {
  const row = normalizeSets([{...base, weight: '82.5', set_type: 'warmup', include_in_estimate: false}])[0];
  assert.equal(row.weight, 82.5); assert.equal(row.set_type, 'warmup'); assert.equal(row.include_in_estimate, false);
});
test('rejects non-finite, fractional repetitions, invalid bounds, blanks', () => {
  for (const bad of [{weight: ''}, {weight: '-1'}, {weight: 'Infinity'}, {weight: '82,5'}, {reps: '5.5'}, {reps: '0'}, {rir: 'NaN'}, {rir: '11'}]) assert.throws(() => normalizeSets([{...base, ...bad}]));
});
test('rejects empty and oversized sessions', () => {
  assert.throws(() => normalizeSets([])); assert.throws(() => normalizeSets(Array(1001).fill(base)));
});
