from contextlib import asynccontextmanager
import asyncio

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi import HTTPException
import logging

from .api.health import router as health_router
from .database import init_db, SessionLocal
from .api.phase2 import router as phase2_router
from .api.tasks import router as tasks_router
from .api.context import router as context_router
from .api.prompts import router as prompts_router
from .api.agent import router as agent_router
from .api.conflicts import router as conflicts_router
from .api.reviews import router as reviews_router
from .api.network_lab import router as network_lab_router
from .api.browser_demo import router as browser_demo_router
from .api.workloads import router as workload_router
from .api.workspace import router as workspace_router
from .models import DistributedWorkItem,DistributedWorkload,utcnow
from sqlalchemy import select
from .workload_service import recover_expired
from .config import settings
from . import models


@asynccontextmanager
async def lifespan(_: FastAPI):
    async def reap_expired_work():
        while True:
            try:
                with SessionLocal() as db:
                    expired=db.execute(select(DistributedWorkload.project_id,DistributedWorkload.id).join(DistributedWorkItem,DistributedWorkItem.workload_id==DistributedWorkload.id).where(DistributedWorkItem.status.in_(['ASSIGNED','ACCEPTED','RUNNING']),DistributedWorkItem.lease_expires_at<=utcnow()).distinct()).all()
                    recover_expired(db)
                from .api.agent import hub
                for project_id,workload_id in expired:
                    await hub.broadcast(project_id,{'type':'workload.updated','workload_id':workload_id})
            except asyncio.CancelledError:
                raise
            except Exception:
                logging.getLogger('meshmind.workloads').exception('Workload lease recovery failed')
            await asyncio.sleep(5)
    reaper=asyncio.create_task(reap_expired_work())
    try:yield
    finally:
        reaper.cancel()
        try:await reaper
        except asyncio.CancelledError:pass


app = FastAPI(title="MeshMind Coordinator", version="0.1.0", lifespan=lifespan)
app.include_router(health_router)
app.include_router(phase2_router)
app.include_router(tasks_router)
app.include_router(context_router)
app.include_router(prompts_router)
app.include_router(agent_router)
app.include_router(conflicts_router)
app.include_router(reviews_router)
app.include_router(network_lab_router)
app.include_router(browser_demo_router)
app.include_router(workload_router)
app.include_router(workspace_router)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins.split(','), allow_methods=['*'], allow_headers=['*'])
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger('meshmind')

@app.exception_handler(HTTPException)
async def http_error(_: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={'error': {'code': 'REQUEST_ERROR', 'message': str(exc.detail)}}, headers=exc.headers)

@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(status_code=422, content={'error': {'code': 'VALIDATION_ERROR', 'message': 'Invalid request', 'details': [{'field': '.'.join(map(str, e['loc'])), 'message': e['msg']} for e in exc.errors()]}})


@app.exception_handler(Exception)
async def unhandled_exception_handler(_: Request, __: Exception) -> JSONResponse:
    logger.exception('Unhandled request error')
    return JSONResponse(status_code=500, content={'error': {'code': 'INTERNAL_ERROR', 'message': 'Internal server error'}})

