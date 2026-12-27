import time

from fastapi import FastAPI, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, ConfigDict, Field

from model import load_model, predict

app = FastAPI(title="SMS spam classifier")
model = load_model()
requests = Counter("inference_requests_total", "Prediction requests", ["status"])
latency = Histogram(
    "inference_duration_seconds", "Prediction request duration",
    buckets=(0.001, 0.0025, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2, 5),
)
for status in ("success", "invalid", "error"):
    requests.labels(status)


class Message(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    text: str = Field(min_length=1, max_length=4096)


@app.middleware("http")
async def instrument(request: Request, call_next):
    if request.url.path != "/predict" or request.method != "POST":
        return await call_next(request)
    started = time.perf_counter()
    status = "error"
    try:
        response = await call_next(request)
        if response.status_code < 400:
            status = "success"
        elif response.status_code < 500:
            status = "invalid"
        return response
    finally:
        requests.labels(status).inc()
        latency.observe(time.perf_counter() - started)


@app.get("/healthz")
def health():
    return {"status": "ok"}


@app.get("/readyz")
def ready():
    return {"status": "ready"}


@app.get("/metrics", include_in_schema=False)
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/predict")
def classify(message: Message):
    return {"label": predict(model, message.text)}
