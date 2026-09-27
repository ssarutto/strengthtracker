const {test} = require('node:test');
const assert = require('node:assert/strict');
const {createRequire} = require('node:module');
test('navigation query-string compatibility forwards parse and stringify', () => {
  const fromCore = createRequire(require.resolve('@react-navigation/core/package.json'));
  const query = fromCore('query-string');
  assert.equal(typeof query.parse, 'function'); assert.equal(typeof query.stringify, 'function');
  const parsed = query.parse('lift=bench%20press&reps=5&tag=am&tag=pm');
  assert.equal(parsed.lift, 'bench press'); assert.equal(parsed.reps, '5'); assert.deepEqual(parsed.tag, ['am', 'pm']);
  assert.equal(query.stringify({lift: 'bench press', reps: 5}, {sort: false}), 'lift=bench%20press&reps=5');
  assert.doesNotThrow(() => query.parse('q=%E0%A4%A'));
});
test('xcode build helper retains working v4 uuid generation', () => {
  const project = require('xcode').project('unused.pbxproj');
  project.hash = {project: {objects: {}}};
  const id = project.generateUuid();
  assert.match(id, /^[A-F0-9]{24}$/);
});
