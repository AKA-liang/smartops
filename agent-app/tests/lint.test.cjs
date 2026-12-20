const assert = require("node:assert/strict");
const { test } = require("node:test");
const { ESLint } = require("eslint");

test("Next and React rules still report violations with the shared ESLint runtime", async () => {
  const eslint = new ESLint();
  // Exercise the plugins whose peer ranges lag ESLint, without writing invalid source files.
  const [component] = await eslint.lintText(`
    import { useState } from "react";
    export function List({ show }: { show: boolean }) {
      if (show) useState(false);
      const unused = 1;
      return <div>
        <script src="/external.js" />
        <img src="/product.jpg" />
        {[1, 2].map(item => <b>{item}</b>)}
      </div>;
    }
  `, { filePath: "src/example.tsx" });
  const [moduleResult] = await eslint.lintText("export default []", { filePath: "src/example.ts" });
  const reported = new Set([...component.messages, ...moduleResult.messages].map(m => m.ruleId));
  for (const rule of [
    "import/no-anonymous-default-export",
    "jsx-a11y/alt-text",
    "react/jsx-key",
    "react-hooks/rules-of-hooks",
    "@next/next/no-sync-scripts",
    "@typescript-eslint/no-unused-vars",
  ]) {
    assert.ok(reported.has(rule), `Missing diagnostic: ${rule}`);
  }
});
