import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

const features = ["assistant", "dashboard", "recordings", "upload"];
function restrictImports(forbidden) {
  return {
    "no-restricted-imports": ["error", {
      patterns: [{
        regex: "^(?:@/|(?:\\.\\./)+)(?:app/|(?:features/)?(?:" + forbidden.join("|") + ")/)",
        message: "Compose features in app routes. Put shared code in components or lib.",
      }],
    }],
  };
}

export default defineConfig([
  ...nextVitals,
  ...nextTs,
  {
    files: ["src/{components,lib}/**/*.{ts,tsx}"],
    rules: restrictImports(features),
  },
  ...features.map((feature) => ({
    files: ["src/features/" + feature + "/**/*.{ts,tsx}"],
    rules: restrictImports(features.filter((name) => name !== feature)),
  })),
  {
    files: ["tests/**/*.cjs"],
    // Node's built-in test runner and the isolated TS loader use CommonJS.
    rules: { "@typescript-eslint/no-require-imports": "off" },
  },
  globalIgnores([".next/**", "next-env.d.ts"]),
]);
