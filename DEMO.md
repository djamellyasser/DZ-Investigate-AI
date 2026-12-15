# Temporary WSL hackathon demo

This setup serves the existing React app and FastAPI backend from WSL through Caddy on loopback port `8080`, then creates a temporary localhost.run SSH tunnel. PostgreSQL, regulatory files, checkpoints, and the RAG index remain local. No Vercel, cloud database, bucket, or Cloudflare account is used. Existing Vercel configuration is unchanged.

## Requirements

- WSL2 with the repository and its existing `.env` and synthetic data.
- The repository Python environment at `.venv` or `backend/.venv`, with `backend/requirements-portal.txt` installed.
- Node.js `22.13+`, npm, and installed `frontend/node_modules` (`npm ci` in `frontend`).
- PostgreSQL client tools (`pg_isready`) and the existing local PostgreSQL service. Docker Desktop with WSL integration can start the existing Compose database service when it is not running. Existing Compose volumes are reused and never removed.
- OpenSSH client (`ssh`) in WSL.
- Caddy installed in WSL.

Keep the existing root `.env` private. The demo requires local database settings, `DZ_DEMO_ANALYST_PASSWORD` (12+ characters), and `GROQ_API_KEY` for LLM-backed investigations and generated regulatory answers. Do not send `.env` to the jury. The frontend is built with `VITE_API_BASE_URL` unset so browser API calls are relative to the public origin.

## Start and stop

From the repository root, run:

```bash
bash start_demo.sh
```

The script reuses a responding local database and checks that its Alembic schema is current. It builds the frontend, starts Caddy and the SSH tunnel, and starts FastAPI with the exact generated HTTPS origin. It checks both loopback listeners and public HTTPS before testing analyst login, session retrieval, Secure and HttpOnly cookies, and logout. The ready banner includes the verified public URL. Startup leaves existing application data and schema in place.

Share only the printed HTTPS URL with the jury. Share the demo analyst username/password separately through a private channel. That account retains the existing analyst permissions; human approval is still required for report review.

Stop demo-owned backend, Caddy, and tunnel processes with:

```bash
bash stop_demo.sh
```

Shutdown stops the specific PostgreSQL container or native cluster started by this demo. Database files and Docker volumes are retained. Logs remain in `.demo/logs/`; the directory is private and is not served by Caddy. Do not copy logs publicly without checking them first.

## Demo walkthrough

After startup, sign in as `analyst` using the credential already configured locally. Check the Dashboard and Alerts, open a synthetic alert, start an investigation, and watch persisted events update in the workspace. Open Hypotheses, Evidence, Financial Graph, and Regulations. Generate the English report, download its PDF, review and validate it as an authorized analyst, refresh the page to verify session and investigation persistence, then log out.

The Caddy gateway serves only `frontend/dist` and forwards `/api/*` to FastAPI. It binds to `127.0.0.1:8080`; the SSH tunnel is the public ingress. FastAPI trusts forwarded headers only from the loopback Caddy proxy. The backend receives an exact CORS origin for the generated tunnel URL, and its session cookie remains `Secure`, `HttpOnly`, and `SameSite=Lax`.

Investigation events use SSE with an authenticated JSON polling fallback. Regulatory chat uses persisted turn state and polling. Refreshing a workspace reloads persisted case state and event history from PostgreSQL.

## Troubleshooting

| Problem | Action |
| --- | --- |
| Docker command unavailable in WSL | Enable Docker Desktop’s WSL integration, or start the existing PostgreSQL service manually. `start_demo.sh` never creates or deletes a data volume. |
| PostgreSQL is not ready | Check the host and port configured in `.env`; run `pg_isready`. Verify the existing database is running and has the project schema. |
| Schema readiness fails | Check the configured database and its applied Alembic revisions. Startup requires the existing project schema to be current. |
| Caddy is unavailable | Install Caddy in WSL, then retry. Review `.demo/logs/caddy.log` for config or port conflicts. |
| Port 8080, 8000, or 5173 is occupied | Stop only the process you own or configure the existing app to free the port. The demo script will not kill an unrelated listener. |
| `ssh` is missing | Install the OpenSSH client in WSL. |
| Tunnel URL does not appear | Check `.demo/logs/ssh-tunnel.log` and WSL internet access. Restart with `bash stop_demo.sh` then `bash start_demo.sh`. |
| Login fails through the public URL | Confirm the root `.env` analyst password, backend logs, and that the public CORS origin is configured by the script. Never turn off authentication or cookie security. |
| RAG readiness fails | Confirm the local database contains regulatory chunks and local source PDFs. The script reports failure rather than claiming RAG is ready. |
| Groq request fails | Check the backend-only `GROQ_API_KEY`, selected model, network access, and provider quota. Retrieval and persisted investigation evidence remain available when generation fails. |
| Investigation appears stuck | Check its persisted status and `.demo/logs/backend.log`. Refresh the page; event polling resumes from stored event sequence IDs. Resume or cancel through the existing analyst controls. |
| Tunnel is disconnected | Keep the startup terminal and WSL running. Restarting the SSH tunnel creates a new URL; share the new URL with the jury. |

## Demo constraints

- Use synthetic records only. Tunnel URLs are temporary and publicly reachable by anyone who has the URL; share them only with the jury and stop the tunnel immediately after the event.
- Keep the computer awake, connected to the internet, and WSL open for the entire demo. Do not close the terminal running `start_demo.sh`.
- localhost.run tunnels are temporary and provide no stable hostname or SLA. Long-running local investigations still use the existing bounded workflow and persisted PostgreSQL checkpoints.
- The start script verifies public authentication. The investigation, report, and review walkthrough is analyst-driven and can update local investigation records and call the configured LLM.
