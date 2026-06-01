// Smoke tests for router.js — no network/CLI required.
// Verifies the routing *policy* (the part that matters) and input contracts.
// Run: node test/router.test.js

const assert = require('assert');
const { route, ROUTING } = require('../router');

let passed = 0;
function test(name, fn) {
  return Promise.resolve()
    .then(fn)
    .then(() => { passed++; console.log(`ok - ${name}`); })
    .catch((e) => { console.error(`not ok - ${name}\n  ${e.message}`); process.exitCode = 1; });
}

(async () => {
  // Policy: light tasks route to the cheap tier.
  await test('classify/summarize/extract route to haiku', () => {
    for (const t of ['classify', 'tag', 'summarize', 'extract', 'draft-short']) {
      assert.strictEqual(ROUTING[t], 'haiku', `${t} should be haiku`);
    }
  });

  // Policy: voice-sensitive drafting is pinned to the stronger tier on purpose.
  await test('cold/warm drafting + follow-up route to sonnet', () => {
    for (const t of ['draft-email-cold', 'draft-email-warm', 'follow-up']) {
      assert.strictEqual(ROUTING[t], 'sonnet', `${t} should be sonnet`);
    }
  });

  // Unknown task types fall through to the safe default, never crash.
  await test('unknown task type falls back to default model', () => {
    const model = ROUTING['totally-unknown-task'] || ROUTING.default;
    assert.strictEqual(model, 'sonnet');
  });

  // Input contract: empty/non-string prompt is rejected before any model call.
  await test('route() rejects an empty prompt', async () => {
    await assert.rejects(() => route({ task_type: 'classify', prompt: '' }), /non-empty prompt/);
    await assert.rejects(() => route({ task_type: 'classify', prompt: 123 }), /non-empty prompt/);
  });

  console.log(`\n${passed} passed`);
})();
