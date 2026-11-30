import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .config import FRONTEND_ORIGIN

app = FastAPI(title="AgentShield AI", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=[FRONTEND_ORIGIN],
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
def system_status() -> SystemStatus:
    return SystemStatus(backend="running", ai_agent="not_implemented",
                        security_gateway="not_implemented", database="not_implemented")
