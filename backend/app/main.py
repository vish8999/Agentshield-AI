import logging
from contextlib import asynccontextmanager
from sqlalchemy import select

from fastapi import Depends, FastAPI, Request
from sqlalchemy.orm import Session
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .config import FRONTEND_ORIGIN
from .api.company import router
from .database import company
from .tools.registry import catalog


@asynccontextmanager
async def lifespan(app):
    company.initialize(company.engine)
    yield


app = FastAPI(title="AgentShield AI", version="0.1.0", lifespan=lifespan)
app.include_router(router)
local_origins = [FRONTEND_ORIGIN]
if FRONTEND_ORIGIN == "http://localhost:5173":
    local_origins.append("http://127.0.0.1:5173")
app.add_middleware(CORSMiddleware, allow_origins=local_origins,
                   allow_methods=["GET"], allow_headers=["Accept"])


class ProjectInfo(BaseModel):
    name: str
    version: str
    status: str


class Health(BaseModel):
    status: str


class SystemStatus(BaseModel):
    backend: str
    ai_agent: str
    security_gateway: str
    database: str
    tool_registry: str
    approval_workflow: str


@app.exception_handler(Exception)
async def unexpected_error(request: Request, exc: Exception):
    logging.getLogger(__name__).exception("Unhandled error on %s", request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


@app.get("/")
def project() -> ProjectInfo:
    return ProjectInfo(name=app.title, version=app.version, status="running")


@app.get("/api/health")
def health() -> Health:
    return Health(status="healthy")


@app.get("/api/system/status")
def system_status(db: Session = Depends(company.session)) -> SystemStatus:
    db.execute(select(1))
    return SystemStatus(backend="running", ai_agent="not_implemented",
                        security_gateway="not_implemented", database="connected",
                        tool_registry="ready" if catalog() else "empty", approval_workflow="not_implemented")
