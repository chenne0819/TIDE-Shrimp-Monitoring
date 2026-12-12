const test = require("node:test");
const assert = require("node:assert/strict");
const { loadSource, createHooks, deferred, flush } = require("./helpers.cjs");

function setup() {
  const hooks = createHooks();
  const { usePollingResource } = loadSource("src/lib/use-polling-resource.ts", {
    react: hooks.react,
    "@/lib/api": { errorMessage: (reason) => reason.message },
  });
  return { hooks, render: (load, enabled = true) =>
    hooks.render(() => usePollingResource(load, { enabled })) };
}

test("changing the request aborts it and an older result cannot replace the new data", async () => {
  const { hooks, render } = setup();
  const pending = deferred();
  let signal;
  const first = (s) => { signal = s; return pending.promise; };
  const second = async () => "current";
  render(first);
  render(second);
  assert.equal(signal.aborted, true);
  pending.resolve("old");
  await flush();
  assert.equal(render(second).data, "current");
  hooks.cleanup();
});

test("manual reload clears the previous error after a successful response", async () => {
  const { hooks, render } = setup();
  let calls = 0;
  const load = async () => {
    if (!calls++) throw new Error("offline");
    return 42;
  };
  render(load, false);
  assert.equal(calls, 0);
  render(load);
  await flush();
  const failed = render(load);
  assert.equal(failed.error, "offline");
  assert.equal(failed.loading, false);
  failed.reload();
  render(load);
  await flush();
  const ready = render(load);
  assert.equal(ready.data, 42);
  assert.equal(ready.error, "");
  assert.equal(calls, 2);
  hooks.cleanup();
});
