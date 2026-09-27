// React Navigation 7 imports the v7 CommonJS namespace (parse/stringify).
// Forward it to the maintained upstream implementation; do not vendor a decoder.
module.exports = require('query-string-modern').default;
