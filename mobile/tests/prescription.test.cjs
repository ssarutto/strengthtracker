const {test} = require('node:test');
const assert = require('node:assert/strict');
const {practicalLoad} = require('../src/prescription.ts');

test('suggested load rounds in the selected display unit', () => {
  const plan = {weight_lb: 187, low_lb: 170, high_lb: 204, sets: 3, reps: 5, rir: 2, note: ''};
  assert.equal(practicalLoad(plan, 'lb'), 185);
  assert.equal(practicalLoad({...plan, weight_lb: 220.46226218487757}, 'kg'), 100);
  assert.equal(practicalLoad({...plan, weight_lb: null}, 'lb'), null);
  assert.equal(practicalLoad({...plan, weight_lb: 1}, 'lb'), null);
});
