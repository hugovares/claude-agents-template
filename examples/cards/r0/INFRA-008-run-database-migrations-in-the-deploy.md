---
id: INFRA-008
title: Run database migrations in the staging deploy
type: infra
epic: INFRA
release: R0
priority: should
size: M
status: todo
depends_on: [INFRA-007]
story:
  as_a: developer
  i_want: schema changes applied by versioned migrations during the staging deploy
  so_that: no one changes the schema by hand and a broken migration never reaches staging
nfr: [NFR-SEC-02, NFR-OBS-01]
pipeline: [PIPE-DEPLOY-01, PIPE-DEPLOY-02, PIPE-DEPLOY-03]
external_services: [hosting-platform, database-provider]
out_of_scope:
  - Domain tables (the first feature card that needs them)
  - A database per preview (PIPE-DEPLOY-04, only when a preview must write data)
  - Production data and backup policy (go-live decision)
---

## Context
A migration tool versions the schema in the repository. Migrations run in the
production build step of the hosting platform, before the app is built, so a
failing migration fails the build and the platform keeps serving the previous
release: schema and code ship together, with no manual step to forget. The first
migration creates only a small bookkeeping table, to prove the path end to end.

## Acceptance criteria

```gherkin
# AC-1
Scenario: A merge applies pending migrations to staging
  Given a merged pull request containing a new migration
  When the production build runs
  Then the staging database lists the migration in its migrations history table
  And the build log has a JSON line with event_name "migration_applied" and the migration id

# AC-2
Scenario: A failing migration stops the deploy
  Given a merged migration with a SQL error
  When the production build runs
  Then the build fails and the new version is not promoted
  And staging keeps serving the previous version
  And the failed migration left no change in the database

# AC-3
Scenario: Previews never reach the staging database
  Given a pull request preview deployment
  When its environment and build log are inspected
  Then no database connection string is set for the preview environment
  And the preview build ran no migration

# AC-4
Scenario: The rollback rule is recorded
  Given CONTEXT.md section 7
  When it is read
  Then it states that a rollback re-promotes a previous build and runs no migration
  And it states that recovering a schema is a forward-fix migration
```

## Notes
- Prune if: the project has no database → remove this card.
- Run each migration in one transaction, record a checksum, and take an advisory lock so two builds never migrate at once. Use a direct (non-pooled) connection if the provider offers a pooler.
- Prove AC-2 on staging with a throwaway pull request while the database holds no data (the cheap moment); revert it by a pull request afterwards. Until proven, "a failed production build leaves the previous deployment serving on this plan" is UNVERIFIED: say so.
- The connection string reaches the build for the production environment only (fail closed, PIPE-DEPLOY-02). Build logs redact secret variables only above a platform-specific length: never print the string.
- Teams that assume rollback also reverts the schema find out during the incident (PIPE-DEPLOY-03): expand, then contract, over two releases.

## Open questions
