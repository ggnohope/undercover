"""The UnderCover backend's HTTP API: the app, its startup and how domain
errors become responses. The routes are in backend/routes/, each turning a
request into a call to the rules or the views, and the result into a response."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from backend import db
from backend.errors import Conflict, NotFound
from backend.routes import claims, reference, runs


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # Variables already set win over .env, so the e2e tests keep their own database.
    load_dotenv()
    if db.path().exists():
        db.migrate()
    else:
        db.reset()
    yield


app = FastAPI(title="UnderCover", lifespan=lifespan)
app.include_router(reference.router)
app.include_router(claims.router)
app.include_router(runs.router)


@app.exception_handler(NotFound)
def not_found(_: Request, error: NotFound) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=404)


@app.exception_handler(Conflict)
def conflict(_: Request, error: Conflict) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=409)
