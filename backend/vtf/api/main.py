"""The HTTP API (spec §9): `uvicorn vtf.api.main:app --reload`.

It reads what the pipeline stored and starts pipeline runs as separate
processes. It is meant for this computer only: unknown host names and
state-changing requests from other web origins are refused.
"""

from __future__ import annotations

import os

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from vtf.api import routes_explore, routes_harden, routes_pipeline, routes_results, schemas
from vtf.api.deps import get_session


def _env_list(name: str) -> list[str]:
    return [item.strip() for item in os.getenv(name, "").split(",") if item.strip()]


# The Vite dev server, plus any set in VTF_ORIGINS (the docker-compose web page).
ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173", *_env_list("VTF_ORIGINS")]
OWN_ORIGINS = {*ORIGINS, "http://localhost:8000", "http://127.0.0.1:8000"}
HOSTS = ["localhost", "127.0.0.1", "testserver", *_env_list("VTF_HOSTS")]

app = FastAPI(title="Visual Task Factory", version="1.0",
              description="Set up, run, read and inspect experiments on vision models.")


@app.middleware("http")
async def refuse_foreign_writes(request: Request, call_next):
    origin = request.headers.get("origin")
    if request.method not in ("GET", "HEAD", "OPTIONS") and origin and origin not in OWN_ORIGINS:
        return JSONResponse({"detail": "Requests from this web page are not allowed."}, 403)
    return await call_next(request)


app.add_middleware(CORSMiddleware, allow_origins=ORIGINS, allow_methods=["GET", "POST"],
                   allow_headers=["Content-Type"])
app.add_middleware(TrustedHostMiddleware, allowed_hosts=HOSTS)


@app.exception_handler(RequestValidationError)
async def plain_validation(request: Request, exc: RequestValidationError):
    messages = []
    for error in exc.errors():
        where = ".".join(str(p) for p in error["loc"] if p != "body")
        message = error["msg"].removeprefix("Value error, ")
        messages.append(f"{where}: {message}" if where else message)
    return JSONResponse({"detail": "; ".join(messages)}, 422)


@app.exception_handler(SQLAlchemyError)
async def database_down(request: Request, exc: SQLAlchemyError):
    return JSONResponse({"detail": "The database could not be reached. Check DATABASE_URL in "
                                   ".env and the internet connection, then try again."}, 503)


@app.get("/api/health", response_model=schemas.Health)
def health(session: Session = Depends(get_session)):
    try:
        session.execute(text("select 1"))
    except SQLAlchemyError:
        return schemas.Health(status="degraded", database=False,
                              detail="The database cannot be reached.")
    return schemas.Health(status="ok", database=True)


app.include_router(routes_pipeline.router)
app.include_router(routes_results.router)
app.include_router(routes_explore.router)
app.include_router(routes_harden.router)
