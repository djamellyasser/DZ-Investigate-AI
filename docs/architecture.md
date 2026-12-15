# Phase 0 architecture

FastAPI owns service configuration and exposes typed system endpoints. Its lifespan creates the SQLAlchemy engine and HTTP client and releases both during shutdown. The engine connects on demand and checks pooled connections before reuse. The database health route runs `SELECT 1`. The liveness and metadata routes work independently of database and provider connectivity.

Alembic runs against the same SQLAlchemy URL as the application. The initial revision enables pgvector. The only application-managed table in Phase 0 is the Alembic revision table.

The API depends on a provider-neutral LLM protocol. The Groq adapter owns request formatting, authentication, timeouts, safe error mapping, and one bounded retry for transient generation failures. Explicit connectivity tests use one short completion request. Future adapters can implement tool calling and structured response contracts alongside the existing message interface, and LangGraph can consume those contracts later.

React fetches backend health, database health, and project metadata on load and on refresh. The provider check runs exclusively through the test button. Provider configuration and the most recent explicit check are separate pieces of information on this page. Reloading or refreshing clears the previous provider result.

Docker Compose confines PostgreSQL to the shared development network by default. FastAPI receives secrets at runtime. The React container receives public configuration only. The status API is intended for a local development environment.
