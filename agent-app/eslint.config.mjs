import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

// React 18 uses the original Hooks checks. The app does not use React Compiler.
const react18 = nextVitals.map((config) => {
  if (config.name !== "next") return config;
  const rules = Object.fromEntries(
    Object.entries(config.rules).filter(([name]) => !name.startsWith("react-hooks/"))
  );
  return {
    ...config,
    rules: {
      ...rules,
      "react-hooks/rules-of-hooks": "error",
      "react-hooks/exhaustive-deps": "warn",
    },
  };
});

export default [
  ...react18,
  ...nextTs,
  {
    rules: {
      "@next/next/no-img-element": "off",
      "@typescript-eslint/no-unused-vars": ["warn", { argsIgnorePattern: "^_", varsIgnorePattern: "^_" }],
      "@typescript-eslint/no-explicit-any": "off",
      "@typescript-eslint/no-unsafe-function-type": "off",
      "@next/next/no-assign-module-variable": "off",
      "react/no-unescaped-entities": "off",
    },
  },
];
