# Hexagonal layer boundaries with ESLint (example)

`eslint.config.hexagonal.mjs` makes the `code-reviewer`'s "architecture layer violation" a lint error instead of a review finding: `src/domain` can't import `src/application` or `src/infrastructure`, and `src/application` can't import `src/infrastructure`. The template does not use it on itself; it has no application code.

## Adopting it
1. Install: `npm i -D eslint eslint-plugin-import @typescript-eslint/parser eslint-import-resolver-typescript` (flat config, ESLint 9+).
2. Copy the file into the project root, import it from `eslint.config.mjs` (`export default [...hexagonal, ...yourConfig]`), and set `SRC` and the three folder names to your layout.
3. Make sure the `lint` command in `CONTEXT.md` §5 runs it, so `product-qa-reviewer`'s clean-checkout gates fail on a violation.
4. Prove it once: add `import "../infrastructure/db"` to a domain file and confirm `npm run lint` fails.

Why `import/no-restricted-paths` and not `no-restricted-imports`: the first matches resolved files, so relative paths and aliases can't bypass it; the second only matches the import string. A layout other than three top-level folders (e.g. one folder per module with layers inside) needs one zone per module, or a boundary tool such as `eslint-plugin-boundaries`.
