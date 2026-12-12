const test = require("node:test");
const assert = require("node:assert/strict");
const { createHooks, elements, flush, loadSource } = require("./helpers.cjs");

const session = (auth_enabled) => ({ csrf_token: "fresh", max_upload_bytes: 1024, auth_enabled });
const reply = (data, status = 200) => new Response(JSON.stringify(data), { status });

test("protected requests bootstrap without cookies, include the session, and return to the same URL on 401", async () => {
  const calls = [], redirects = [];
  const { api } = loadSource("src/lib/api.ts", {}, {
    fetch: async (url, options) => {
      calls.push(options.credentials);
      return url.endsWith("/session") ? reply(session(true)) : reply({ detail: "請先登入" }, 401);
    },
    window: { location: { pathname: "/recordings", search: "?pond=A", hash: "#list", replace: (url) => redirects.push(url) } },
  });
  await assert.rejects(api("/jobs"), /請先登入/);
  assert.deepEqual(calls, ["omit", "include"]);
  assert.deepEqual(redirects, ["/login?next=%2Frecordings%3Fpond%3DA%23list"]);
});

test("demo pages can stay open after session expiry", async () => {
  const { redirectToLogin } = loadSource("src/lib/api.ts", {}, {
    window: { location: { pathname: "/assistant", search: "?demo=1", replace: assert.fail } },
  });
  redirectToLogin();
});

test("disabled API uses ordinary cross-origin reads and writes", async () => {
  const modes = [];
  const { api } = loadSource("src/lib/api.ts", {}, {
    fetch: async (url, options) => {
      modes.push(options.credentials);
      return reply(url.endsWith("/session") ? session(false) : {});
    },
  });
  await api("/jobs");
  await api("/jobs/1/retry", { method: "POST" });
  assert.deepEqual(modes, ["omit", "same-origin", "omit", "same-origin"]);
});

test("login return path stays on this site", () => {
  const { loginNext } = loadSource("src/lib/login-next.ts", {}, { URL });
  for (const value of [undefined, "//outside.example", "/a/..//outside.example", "https://outside.example", "/login"]) {
    assert.equal(loginNext(value), "/dashboard");
  }
  assert.equal(loginNext("/recordings?pond=A#list"), "/recordings?pond=A#list");
});

test("login form shows a rejected password and returns to the requested page after success", async () => {
  const hooks = createHooks(), redirects = [], calls = [];
  const { LoginForm } = loadSource("src/components/login-form.tsx", {
    react: hooks.react, "./brand": { Brand: () => null },
    "@/lib/api": {
      getSession: async () => session(true), errorMessage: (reason) => reason.message,
      api: async (path, options) => {
        calls.push([path, JSON.parse(options.body)]);
        if (calls.length === 1) throw new Error("使用者名稱或密碼錯誤。");
      },
    },
  }, { FormData: class { get(key) { return key === "username" ? "keeper" : "secret"; } },
       window: { location: { replace: (url) => redirects.push(url) } } });
  const render = () => hooks.render(LoginForm, { next: "/upload" });
  assert.equal(elements(render(), (e) => e.type === "form").length, 0);
  await flush();
  const form = elements(render(), (e) => e.type === "form")[0];
  assert.equal(elements(form, (e) => e.props.name === "password")[0].props.type, "password");
  const event = { preventDefault() {}, currentTarget: {} };
  await form.props.onSubmit(event);
  assert.equal(elements(render(), (e) => e.props.role === "alert")[0].props.children, "使用者名稱或密碼錯誤。");
  assert.deepEqual(redirects, []);
  await form.props.onSubmit(event);
  assert.deepEqual(calls[1], ["/auth/login", { username: "keeper", password: "secret" }]);
  assert.deepEqual(redirects, ["/upload"]);
  hooks.cleanup();
});

test("disabled login returns directly to the workspace without asking for a password", async () => {
  const hooks = createHooks(), redirects = [];
  const { LoginForm } = loadSource("src/components/login-form.tsx", {
    react: hooks.react, "./brand": { Brand: () => null },
    "@/lib/api": { getSession: async () => session(false) },
  }, { window: { location: { replace: (url) => redirects.push(url) } } });
  const render = () => hooks.render(LoginForm, { next: "/recordings" });
  assert.equal(elements(render(), (e) => e.type === "input").length, 0);
  await flush();
  assert.deepEqual(redirects, ["/recordings"]);
  assert.equal(elements(render(), (e) => e.type === "input").length, 0);
  hooks.cleanup();
});
