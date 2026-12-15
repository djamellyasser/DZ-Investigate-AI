# DZ-Investigate AI frontend

The Phase 0 frontend is a React system status page. Use Node.js 22.13 or newer and run the following commands from this directory.

```bash
npm ci
npm run dev
npm run lint
npm run build
```

Set `VITE_API_BASE_URL` in `.env.local` to the browser-accessible backend URL when using a custom API port. The default is `http://localhost:8000`. See the [project README](../README.md) for backend and database setup.
