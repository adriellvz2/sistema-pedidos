"""Rotas de pedidos: criação atômica, estoque e fluxo de status.

Fluxo de status:
    pending -> paid -> shipped -> delivered
    pending/paid -> cancelled (restaura o estoque)

Na v1, quem avança/cancela é o comprador dono do pedido. Papéis de
vendedor/admin e pagamento real ficam para o roadmap; "paid" aqui é
apenas a marcação do status, sem gateway de pagamento.
"""

from collections import Counter
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models import Order, OrderItem, Product, User
from app.schemas import OrderCreate, OrderOut, OrderStatus, OrderStatusUpdate
from app.security import get_current_user

router = APIRouter(prefix="/orders", tags=["orders"])

# Transições permitidas a partir de cada status.
ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "pending": {"paid", "cancelled"},
    "paid": {"shipped", "cancelled"},
    "shipped": {"delivered"},
    "delivered": set(),
    "cancelled": set(),
}


def _get_own_order(db: Session, order_id: int, user: User) -> Order:
    stmt = (
        select(Order)
        .options(selectinload(Order.items))
        .where(Order.id == order_id, Order.buyer_id == user.id)
    )
    order = db.scalar(stmt)
    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Pedido não encontrado.",
        )
    return order


def _restore_stock(db: Session, order: Order) -> None:
    for item in order.items:
        product = db.get(Product, item.product_id)
        if product is not None:
            product.stock += item.quantity


@router.post("", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
def create_order(
    payload: OrderCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Order:
    """Cria o pedido e baixa o estoque numa transação só.

    Itens duplicados do mesmo produto são somados. Se qualquer item
    estiver indisponível ou sem estoque, nada é alterado (409/404).
    """
    quantities: Counter[int] = Counter()
    for item in payload.items:
        quantities[item.product_id] += item.quantity

    # Valida TUDO antes de mutar qualquer coisa.
    products: dict[int, Product] = {}
    for product_id, quantity in quantities.items():
        product = db.get(Product, product_id)
        if product is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Produto {product_id} não encontrado.",
            )
        if not product.active:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Produto '{product.name}' está inativo.",
            )
        if product.stock < quantity:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Estoque insuficiente para '{product.name}': "
                    f"disponível {product.stock}, pedido {quantity}."
                ),
            )
        products[product_id] = product

    total = Decimal("0.00")
    order = Order(buyer_id=current_user.id, status="pending", total=total)
    db.add(order)
    db.flush()  # gera order.id sem fechar a transação

    for product_id, quantity in quantities.items():
        product = products[product_id]
        product.stock -= quantity
        # Snapshot: nome e preço do momento da compra.
        db.add(
            OrderItem(
                order_id=order.id,
                product_id=product.id,
                product_name=product.name,
                unit_price=product.price,
                quantity=quantity,
            )
        )
        total += product.price * quantity

    order.total = total
    db.commit()
    return _get_own_order(db, order.id, current_user)


@router.get("", response_model=list[OrderOut])
def list_orders(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Order]:
    stmt = (
        select(Order)
        .options(selectinload(Order.items))
        .where(Order.buyer_id == current_user.id)
        .order_by(Order.created_at.desc(), Order.id.desc())
    )
    return list(db.scalars(stmt))


@router.get("/{order_id}", response_model=OrderOut)
def get_order(
    order_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Order:
    return _get_own_order(db, order_id, current_user)


@router.patch("/{order_id}/status", response_model=OrderOut)
def update_order_status(
    order_id: int,
    payload: OrderStatusUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Order:
    order = _get_own_order(db, order_id, current_user)
    new_status = payload.status.value
    if new_status not in ALLOWED_TRANSITIONS.get(order.status, set()):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Transição inválida: {order.status} -> {new_status}."
            ),
        )
    if new_status == OrderStatus.cancelled.value:
        _restore_stock(db, order)
    order.status = new_status
    db.commit()
    return _get_own_order(db, order.id, current_user)


@router.post("/{order_id}/cancel", response_model=OrderOut)
def cancel_order(
    order_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Order:
    """Atalho para PATCH status=cancelled, restaurando o estoque."""
    return update_order_status(
        order_id,
        OrderStatusUpdate(status=OrderStatus.cancelled),
        current_user,
        db,
    )
