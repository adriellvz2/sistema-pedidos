"""Ponto de entrada do sistema de pedidos (API + frontend)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import models  # noqa: F401  (registra os modelos no metadata)
from app.database import Base, engine
from app.routers import auth, orders, products

STATIC_DIR = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Para um projeto deste tamanho, create_all basta. Num projeto maior,
    # o próximo passo seria gerenciar o schema com Alembic (migrations).
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="Sistema de Pedidos",
    description=(
        "Mini e-commerce full-stack: catálogo público, carrinho, "
        "pedidos com baixa de estoque e fluxo de status, com "
        "autenticação JWT e frontend servido pela própria aplicação."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(auth.router)
app.add_api_route(
    "/me",
    auth.read_me,
    methods=["GET"],
    response_model=auth.UserOut,
    tags=["users"],
)
app.include_router(products.router)
app.include_router(orders.router)


@app.get("/health", tags=["health"])
def health() -> dict[str, str]:
    return {"status": "ok"}


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")
