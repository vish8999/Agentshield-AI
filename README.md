# AgentShield AI

**Verify intent before execution.**

An agent can have permission to use a tool while a particular call exceeds the task its user authorized. AgentShield AI is a prototype for checking each proposed action against that task before it reaches files, APIs, or company records.

## Architecture and current scope

Phase 1 provides a React workspace, a FastAPI service, live connectivity checks, and endpoint tests. Six navigation destinations reserve space for later phases. The overview polls the backend every 15 seconds and supports manual refresh.

The planned execution path is user task → task contract → agent proposal → gateway → controlled tool. Only the gateway-authorized executor may invoke a tool. A blocked decision ends the action. An approval decision pauses it for human review. Future tools will use synthetic company data and predefined operations. Agent-generated shell commands are outside the execution design.

## Stack

The frontend uses React, TypeScript, Vite, Tailwind CSS, Axios, React Router, and Lucide React. Recharts is available for future charts. The backend uses Python, FastAPI, Uvicorn, Pydantic, and python-dotenv. SQLAlchemy with SQLite and the Google Gen AI SDK are dependencies for later phases. Endpoint tests use pytest and HTTPX.

## Repository layout

```text
backend/
  app/
    main.py, config.py, __init__.py
    api/, agents/, security/, tools/, database/, models/, schemas/, services/
  tests/test_api.py
  requirements.txt, .env.example
frontend/
  src/
    components/navigation.ts, layouts/Shell.tsx, pages/Overview.tsx
    services/api.ts, hooks/useHealth.ts, types/, utils/
    main.tsx, style.css
  index.html, package.json, tsconfig.json
  vite.config.ts, postcss.config.js, tailwind.config.js
docs/
.gitignore
README.md
```

## Local development

Use Python 3.13 and Node.js 22 with npm. From the repository root, run the following in PowerShell. The environment file is optional for Phase 1. Keep any future Gemini key in the backend environment. The default allowed frontend origin is `http://localhost:5173`.

```powershell
cd backend
py -3.13 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python -m pytest
.\.venv\Scripts\python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Copy the example only during initial setup. In a second terminal, starting at the repository root, run

```powershell
cd frontend
npm.cmd install
npm.cmd run build
npm.cmd run dev
```

Open the [local workspace](http://localhost:5173). The browser contacts the [local API](http://127.0.0.1:8000) directly. If the overview reports an unavailable connection, check the backend process and the configured frontend origin.

## API

| Method and path | Response |
| --- | --- |
| GET / | Project name, version, and server status |
| GET /api/health | JSON with status equal to healthy |
| GET /api/system/status | Backend running, with ai_agent, security_gateway, and database each marked not_implemented |
| GET /docs | Interactive Swagger UI |
| GET /openapi.json | OpenAPI schema |

## Development roadmap

| Phase | Deliverable |
| --- | --- |
| 1 | Project foundation, application shell, and health checks |
| 2 | Synthetic company database and controlled tools |
| 3 | Gemini-powered agent with function-call proposals |
| 4 | Intent-bound gateway and task contracts |
| 5 | Human approval and audit logging |
| 6 | Complete frontend and dashboard integration |
| 7 | Security testing and attack simulation |
| 8 | Deployment and hackathon demonstration |
