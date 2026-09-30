import base64
import os
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse

from .agent import Agent
from .config import Settings, get_settings
from .data import DataStore
from .experiments import ExperimentManager
from .images import prepare_image, resolve_image
from .measure_tool import HeadCircumferenceTool
from .middleware import BodyLimitMiddleware
from .provider import Provider, ProviderError
from .schemas import STRATEGIES, AnswerRequest, ExperimentRequest, SelectionRequest


def create_app(settings: Settings | None = None, provider: Provider | None = None, measurement=None):
    settings = settings or get_settings()
    provider = provider or Provider(settings)
    data = DataStore(settings.data_dir)
    agent = Agent(provider, data)
    experiments = ExperimentManager(agent)
    measurement = measurement or HeadCircumferenceTool(settings.data_dir)

    @asynccontextmanager
    async def lifespan(app):
        experiments.recover()
        yield
        await experiments.close()

    app = FastAPI(title="PUMA Python Pipeline", version="0.1.0", lifespan=lifespan)
    app.state.experiments = experiments
    app.state.data = data
    app.add_middleware(BodyLimitMiddleware, max_bytes=15_000_000)

    @app.exception_handler(ProviderError)
    async def provider_error(_request, error):
        return JSONResponse(status_code=error.status_code, content={"detail": str(error)})

    @app.exception_handler(ValueError)
    async def value_error(_request, error):
        return JSONResponse(status_code=422, content={"detail": str(error)[:500]})

    @app.exception_handler(FileNotFoundError)
    async def not_found(_request, error):
        return JSONResponse(status_code=404, content={"detail": str(error)[:500]})

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request, error):
        # Do not echo the input payload (image data, question contents) in error responses.
        fields = sorted({".".join(str(p) for p in e["loc"][1:]) for e in error.errors()})
        return JSONResponse(status_code=422, content={"detail": "请求字段不合法：" + ", ".join(fields)})

    @app.get("/v1/health")
    def health():
        return {
            "status": "ok",
            "service": "puma-pipeline",
            "provider_configured": settings.provider_configured,
            "model": settings.model,
            "strategies": STRATEGIES,
        }

    @app.post("/v1/answer")
    async def answer(request: AnswerRequest):
        provider.require_configuration()
        image = prepare_image(request.image_base64, request.image_mime, settings.max_image_bytes)
        measurement_tool = None
        if request.strategy == "tool_vqa" and measurement.available:
            raw = base64.b64decode(image.split(",", 1)[1])

            def measurement_tool(question: str, payload: bytes = raw):
                fd, name = tempfile.mkstemp(suffix=".png")
                try:
                    with os.fdopen(fd, "wb") as handle:
                        handle.write(payload)
                    return measurement.observe(question, name)
                finally:
                    Path(name).unlink(missing_ok=True)

        return await agent.answer(request.question, request.strategy, image, measurement_tool=measurement_tool)

    @app.get("/v1/datasets")
    def datasets():
        return data.catalog()

    @app.get("/v1/datasets/records")
    def records(split: str | None = None, limit: int = Query(default=20, ge=1, le=200),
                offset: int = Query(default=0, ge=0, le=100_000)):
        if split and split not in {"train", "validation", "test", "quarantine", "official_test_unlabeled"}:
            raise ValueError("未知数据分区")
        rows = [r for r in data.records if not split or r.get("split") == split]
        return {"records": rows[offset:offset + limit], "total": len(rows), "limit": limit, "offset": offset}

    @app.get("/v1/datasets/image")
    def dataset_image(record_id: str = Query(min_length=1, max_length=300)):
        record = data.get(record_id)
        if not record or not record.get("image_path"):
            raise HTTPException(404, "此记录没有图像")
        image = resolve_image(data.root, record["image_path"])
        return FileResponse(
            image, headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=3600"}
        )

    @app.get("/v1/experiments")
    def list_experiments():
        return experiments.list_runs()

    @app.post("/v1/experiments", status_code=202)
    async def start_experiment(request: ExperimentRequest):
        return await experiments.start(request)

    @app.get("/v1/experiments/{run_id}")
    def get_experiment(run_id: str):
        return experiments.get(run_id)

    @app.post("/v1/experiments/{run_id}/select")
    async def select(run_id: str, request: SelectionRequest):
        return await experiments.select(run_id, request.strategy)

    return app


app = create_app()
