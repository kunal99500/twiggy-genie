from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import engine, settings
from app.routers.restaurants import router as restaurant_router
from app.routers.addresses import router as addresses_router
from app.routers.recovery import router as recovery_router
from app.routers.auth import router as auth_router
from app.routers.eval import router as eval_router
from app.routers.cart import router as cart_router
from app.routers.orders import router as order_router
from app.mcp_server import mcp
from app.routers.genie import router as genie_router
from app.routers.groups import router as group_router
from app.routers.suggestions import router as suggestion_router
from app.routers.location import router as location_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with mcp.session_manager.run():
        yield


app = FastAPI(
    title="Twiggy Genie API",
    lifespan=lifespan
)


app.include_router(restaurant_router)
app.include_router(auth_router)
app.include_router(addresses_router)
app.include_router(recovery_router)
app.include_router(eval_router)
app.include_router(cart_router)
app.include_router(order_router)
app.include_router(genie_router)
app.include_router(location_router)
app.include_router(group_router)
app.include_router(suggestion_router)

WEB_ROOT = Path(__file__).resolve().parents[2] / "frontend" / "dist"


if settings.serve_frontend:
    if not (WEB_ROOT / "index.html").is_file():
        raise RuntimeError("Build the frontend with npm run build before enabling SERVE_FRONTEND.")
    app.mount("/assets", StaticFiles(directory=WEB_ROOT / "assets"), name="assets")

    # The app serves dish photos from the root; keep /mcp for the MCP transport.
    @app.get("/{name}.webp", include_in_schema=False)
    def dish_photo(name: str):
        path = WEB_ROOT / (name + ".webp")
        if not path.is_file():
            raise HTTPException(404, "Image not found")
        return FileResponse(path, media_type="image/webp")


@app.get("/")
def welcome():
    if settings.serve_frontend:
        return FileResponse(WEB_ROOT / "index.html", headers={"Cache-Control": "no-cache"})
    return {
        "message": "Welcome to Twiggy Genie API!",
        "version": "1.0.0"
    }


@app.get("/ready")
def readiness():
    try:
        with Session(engine) as session:
            session.execute(text("SELECT 1"))

    except SQLAlchemyError:
        raise HTTPException(
            status_code=503,
            detail="Database unavailable"
        ) from None

    return {"database": "connected"}


@app.get("/health")
def health_check():
    return {"status": "ok"}


app.mount("/", mcp.streamable_http_app())
