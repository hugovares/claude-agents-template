---
id: INFRA-010
title: Enforce the layer boundaries in the lint gate
type: chore
epic: INFRA
release: R0
priority: should
size: S
status: todo
depends_on: [INFRA-001]
story:
  as_a: developer
  i_want: the lint gate to reject imports that cross the layer boundaries
  so_that: the architecture stays enforced by a deterministic check instead of depending on a reviewer noticing it
nfr: []
pipeline: [PIPE-GATE-01]
out_of_scope:
  - Creating domain code (the rules cover it before it exists)
  - Refactoring existing code
  - A new tool when the project's linter can express the rules
---

## Context
The code follows a layered (hexagonal) layout: domain, application (use cases and
the ports they define), infrastructure (adapters implementing those ports) and the
app layer that is the composition root. Nothing yet stops an inner layer from
importing an outer one or a framework. The `code-reviewer` checks this by eye; a
lint rule makes the cheap, certain part deterministic, so the reviewer spends its
judgement elsewhere.

## Acceptance criteria

```gherkin
# AC-1
Scenario: Inner layers cannot import outer layers
  Given fixtures linted under the domain, application and infrastructure paths that import from an outer layer
  When the developer runs the test command
  Then a test lints each fixture with the project configuration and passes only if each reports the boundary rule

# AC-2
Scenario: Domain and application code cannot import framework or driver packages
  Given a fixture linted under the domain path that imports a database driver and one under the application path that imports the web framework
  When the developer runs the test command
  Then a test passes only if each reports the restricted-import rule

# AC-3
Scenario: The composition root stays allowed and the current code is clean
  Given a fixture linted under the app layer path that imports from the application and infrastructure layers
  When the developer runs the test command and the lint command
  Then the test reports no boundary message for that fixture
  And the lint command exits with code 0 on the current code
```

## Notes
- Prune if: the project is not layered, or its language's tooling cannot enforce import boundaries → remove this card; `code-reviewer` then checks layers by eye (a violation is a MAJOR finding).
- For an ESLint stack start from the template's `docs/examples/eslint/` (`import/no-restricted-paths` zones plus `no-restricted-imports`); other stacks use their equivalent (for example import-linter in Python or an architecture test in the JVM). Reuse the plugin the framework's preset already registers: registering it twice fails.
- Lint each fixture through the linter's API with a virtual file path under the layer's directory, so the layer needs no real file. Import real existing modules: an unresolved import is not reported by the rule.
- Record the layer rules in CONTEXT.md section 3. A rule proven by hand is lost with the next configuration change, so the regression test is part of the card (as in INFRA-001 AC-2).

## Open questions
