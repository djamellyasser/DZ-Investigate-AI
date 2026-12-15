# PostgreSQL access boundary

Migrations run under a trusted schema owner or a deployment administrator that can create the schemas and trusted extensions. The local Compose owner remains the development credential. After upgrading, an authorized administrator can apply the non-login groups and explicit grants.

```bash
docker compose exec -T database sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < scripts/configure_database_access.sql
```

| Principal | Intended access |
| --- | --- |
| Migration owner | Own schemas, functions and tables. Apply Alembic migrations. |
| `dz_banking_import` | Read operational sources already stored in PostgreSQL, insert allowlisted banking records and one import receipt, run the fixed import lock and historical validation routines. |
| `dz_banking_app` | Execute approved historical projections. Health connectivity needs no banking table privilege. |
| `dz_banking_reader` | Execute approved historical projections without direct raw table access or writes. |

The script creates no login or password and refuses unexpectedly privileged pre-existing groups. Provision login credentials through environment or secret storage and explicitly grant only the needed group. Do not give an investigation service the Compose owner credential or membership in broad PostgreSQL reader roles. The current application keeps its Phase 0 environment configuration. This phase has no customer-scoped authorization, analyst login, or row-level policies.

The query functions fix their search paths, fully qualify referenced relations, and revoke default public execution. SQLAlchemy repositories call the allowlisted functions through bound parameters. Future agents should receive an application-level capability, not an arbitrary SQL interface. PostgreSQL role separation does not restrict a trusted superuser or migration owner. [PostgreSQL security-definer guidance](https://www.postgresql.org/docs/16/sql-createfunction.html)
