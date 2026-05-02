from fastapi import FastAPI

from app.routes.analyze import router as analyze_router
from app.routes.results import router as results_router
from app.utils.logging import setup_logging
from app.utils.storage import ensure_storage_root


setup_logging()
ensure_storage_root()

app = FastAPI(
    title="Network Forensics API using Sleuth Kit",
    version="1.0.0",
    description=(
        "FastAPI backend that analyzes raw disk images with Sleuth Kit CLI tools "
        "to reconstruct browser and network activity."
    ),
)

app.include_router(analyze_router)
app.include_router(results_router)


@app.get("/health", tags=["health"])
async def healthcheck() -> dict[str, str]:
    return {"status": "ok"}
