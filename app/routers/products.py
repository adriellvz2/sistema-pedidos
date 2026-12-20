"""Rotas de produtos: catálogo público e gestão pelo vendedor."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Product, User
from app.schemas import ProductCreate, ProductOut, ProductUpdate
from app.security import get_current_user

router = APIRouter(prefix="/products", tags=["products"])


def _get_product(db: Session, product_id: int) -> Product:
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Produto não encontrado.",
        )
    return product


def _get_owned_product(
    db: Session, product_id: int, user: User
) -> Product:
    """Produto do próprio vendedor; de outro usuário, 404.

    Responder 404 (e não 403) evita confirmar para terceiros que o
    produto existe como item gerenciável de outra conta.
    """
    product = _get_product(db, product_id)
    if product.seller_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Produto não encontrado.",
        )
    return product


@router.get("", response_model=list[ProductOut])
def list_products(
    q: str | None = Query(default=None, max_length=160),
    category: str | None = Query(default=None, max_length=40),
    db: Session = Depends(get_db),
) -> list[Product]:
    """Catálogo público: só produtos ativos, com busca e categoria."""
    stmt = select(Product).where(Product.active.is_(True))
    if q:
        term = f"%{q.strip().lower()}%"
        stmt = stmt.where(
            or_(
                func.lower(Product.name).like(term),
                func.lower(Product.description).like(term),
            )
        )
    if category:
        stmt = stmt.where(
            func.lower(Product.category) == category.strip().lower()
        )
    stmt = stmt.order_by(Product.created_at.desc(), Product.id.desc())
    return list(db.scalars(stmt))


@router.get("/mine", response_model=list[ProductOut])
def list_my_products(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Product]:
    """Produtos do vendedor logado, incluindo os inativos."""
    stmt = (
        select(Product)
        .where(Product.seller_id == current_user.id)
        .order_by(Product.created_at.desc(), Product.id.desc())
    )
    return list(db.scalars(stmt))


@router.get("/{product_id}", response_model=ProductOut)
def get_product(
    product_id: int, db: Session = Depends(get_db)
) -> Product:
    return _get_product(db, product_id)


@router.post(
    "", response_model=ProductOut, status_code=status.HTTP_201_CREATED
)
def create_product(
    payload: ProductCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Product:
    product = Product(seller_id=current_user.id, **payload.model_dump())
    db.add(product)
    db.commit()
    db.refresh(product)
    return product


@router.put("/{product_id}", response_model=ProductOut)
def update_product(
    product_id: int,
    payload: ProductUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Product:
    product = _get_owned_product(db, product_id, current_user)
    for field, value in payload.model_dump().items():
        setattr(product, field, value)
    db.commit()
    db.refresh(product)
    return product


@router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product(
    product_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    product = _get_owned_product(db, product_id, current_user)
    db.delete(product)
    db.commit()
