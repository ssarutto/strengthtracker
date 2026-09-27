const {test} = require('node:test');
const assert = require('node:assert/strict');
const {dateInTimezone, isDateOnly} = require('../src/sessionDate.ts');

test('calendar date follows the profile timezone around UTC day boundaries', () => {
  const instant = new Date('2025-03-06T02:00:00Z');
  assert.equal(dateInTimezone(instant, 'America/New_York'), '2025-03-05');
  assert.equal(dateInTimezone(instant, 'Asia/Tokyo'), '2025-03-06');
});

test('manual date accepts valid ISO calendar days only', () => {
  assert.equal(isDateOnly('2024-02-29'), true);
  for (const value of ['2025-02-29', '2025-13-01', '2025-03-06T00:00:00Z', '03/06/2025', '']) {
    assert.equal(isDateOnly(value), false, value);
  }
});
