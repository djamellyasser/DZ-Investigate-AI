# Development guide

Follow the [README](../README.md) for the full Compose stack. For a native backend with containerized PostgreSQL, run the database service with its loopback-only port override from the repository root.

```bash
docker compose -f docker-compose.yml -f docker-compose.local.yml up -d --wait database
```

The native backend and Alembic use `localhost` and `POSTGRES_PORT` by default. Older example URLs using the Compose hostname `database` resolve to localhost during native development. The full Compose stack sets `POSTGRES_HOST=database` and `POSTGRES_PORT=5432` for its backend container. Explicit process environment variables take precedence over dotenv values. If set, `POSTGRES_HOST` and `POSTGRES_PORT` override the corresponding address parts of `DATABASE_URL`. Restart the native backend or recreate the container after editing `.env`.

Keep the role and database password consistent with the initialized volume. Run `alembic upgrade head` followed by `alembic current` from `backend/`.

Use `main` for validated milestones, `develop` for integration, and `feature/backend`, `feature/frontend`, `feature/data`, or `feature/ai` for work streams. Review API schema changes with frontend and backend owners. Run relevant tests and include results in pull requests. Keep credentials, local configuration, and generated data out of Git.
