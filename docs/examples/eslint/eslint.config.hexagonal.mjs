// Example only — this template does not lint itself with it. Copy it into a project
// (see README.md next to this file) and adjust the three folder paths.
//
// Enforces the layer boundaries of CLAUDE.md §3 (Domain / Application / Infrastructure):
//   domain          imports nothing from application or infrastructure
//   application     imports nothing from infrastructure
//   infrastructure  may import both (adapters implement the ports the inner layers define)
//
// Rule choice: `import/no-restricted-paths` (eslint-plugin-import) is the one built for
// "files under A must not import files under B". `no-restricted-imports` matches import
// strings, so a relative path such as ../../infrastructure/db slips past it; zones match
// resolved files. It is used below only for the third-party frameworks the domain must not
// know about, where matching the package name is exactly what is wanted.
import importPlugin from "eslint-plugin-import";
import tsParser from "@typescript-eslint/parser";

const SRC = "./src"; // project root of the three layers

export default [
  {
    files: ["src/**/*.{ts,tsx,js,mjs}"],
    languageOptions: { parser: tsParser, sourceType: "module" },
    plugins: { import: importPlugin },
    settings: {
      // lets the plugin resolve TypeScript paths and path aliases (eslint-import-resolver-typescript)
      "import/resolver": { typescript: { alwaysTryTypes: true } },
    },
    rules: {
      "import/no-restricted-paths": ["error", {
        zones: [
          {
            target: `${SRC}/domain`,
            from: [`${SRC}/application`, `${SRC}/infrastructure`],
            message: "Domain must not depend on application or infrastructure.",
          },
          {
            target: `${SRC}/application`,
            from: `${SRC}/infrastructure`,
            message: "Application depends on ports it defines, not on infrastructure adapters.",
          },
        ],
      }],
    },
  },
  {
    // Frameworks and drivers stay outside the domain: adjust the list to your stack.
    files: ["src/domain/**/*.{ts,tsx,js,mjs}"],
    rules: {
      "no-restricted-imports": ["error", {
        patterns: [
          { group: ["express", "fastify", "@nestjs/*", "react", "react-dom", "pg", "mysql2", "mongodb", "@prisma/*", "axios"],
            message: "The domain is framework-free: define a port and implement it in infrastructure." },
        ],
      }],
    },
  },
];
