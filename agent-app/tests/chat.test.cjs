const assert = require("node:assert/strict");
const { randomBytes } = require("node:crypto");
const { createServer } = require("node:http");
const { once } = require("node:events");
const { test } = require("node:test");
const { SignJWT } = require("jose");
const { chromium } = require("playwright-core");
const next = require("next");

test("switching conversations appends only the new turn and survives reload", async (t) => {
  process.env.JWT_SECRET = randomBytes(32).toString("hex");
  const app = next({ dev: false });
  await app.prepare();
  const server = createServer(app.getRequestHandler());
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  const url = `http://127.0.0.1:${server.address().port}`;
  t.after(async () => {
    server.close();
    await app.close();
  });

  const browser = await chromium.launch({ channel: "chrome" });
  t.after(() => browser.close());
  const page = await browser.newPage();
  page.setDefaultTimeout(10000);
  const token = await new SignJWT({ sub: "1", role: "purchaser" })
    .setProtectedHeader({ alg: "HS256" }).setExpirationTime("5m")
    .sign(Buffer.from(process.env.JWT_SECRET));
  await page.context().addCookies([{ url, name: "access_token", value: token }]);

  const conversations = [
    { id: "1", sessionId: "one", title: "上一会话" },
    { id: "2", sessionId: "two", title: "商品咨询" },
  ];
  const saved = [{ role: "user", content: "查询杯子" }, { role: "assistant", content: "找到一个杯子" }];
  // Keep the real page and middleware. Substitute only the external data and model responses.
  await page.route("**/api/**", async (route) => {
    const request = route.request();
    switch (new URL(request.url()).pathname) {
      case "/api/conversations":
        return route.fulfill({ json: conversations });
      case "/api/conversations/1":
        return route.fulfill({ json: [{ role: "user", content: "上一会话的内容" }] });
      case "/api/conversations/2":
        if (request.method() === "GET") return route.fulfill({ json: saved });
        const { messages } = request.postDataJSON();
        saved.push(...messages);
        return route.fulfill({ json: { success: true, count: messages.length } });
      case "/api/chat":
        const data = JSON.stringify({ content: "已查到" + request.postDataJSON().message });
        return route.fulfill({
          contentType: "text/event-stream",
          body: `event: token\ndata: ${data}\n\nevent: done\ndata: {"session_id":"two"}\n\n`,
        });
      default:
        return route.fulfill({ json: [] });
    }
  });

  async function selectProductChat() {
    await page.getByText("上一会话的内容", { exact: true }).waitFor();
    await page.getByText("商品咨询", { exact: true }).click();
    await page.getByText("找到一个杯子", { exact: true }).waitFor();
  }

  await page.goto(url + "/chat");
  await selectProductChat();
  const input = page.getByPlaceholder("输入商品关键词或问题...");
  for (const text of ["杯子价格", "杯子库存"]) {
    await input.fill(text);
    const receipt = page.waitForResponse((r) =>
      r.request().method() === "POST" && r.url().endsWith("/api/conversations/2"));
    await input.press("Enter");
    assert.deepEqual(await (await receipt).json(), { success: true, count: 2 });
  }
  await page.reload();
  await selectProductChat();
  assert.deepEqual(saved.map((m) => m.content), [
    "查询杯子", "找到一个杯子", "杯子价格", "已查到杯子价格", "杯子库存", "已查到杯子库存",
  ]);
  for (const { content } of saved) {
    assert.equal(await page.getByText(content, { exact: true }).count(), 1);
  }
  assert.equal(await page.getByText("上一会话的内容", { exact: true }).count(), 0);
});
