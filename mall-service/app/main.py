import logging
import secrets
from datetime import datetime, timezone
from decimal import Decimal
from time import perf_counter
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Response, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import or_, select, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from .config import get_settings
from .db import engine, get_db
from .models import (
    Cart,
    CartItem,
    Customer,
    Favorite,
    Order,
    OrderItem,
    OrderStatusHistory,
    Product,
)
from .schemas import (
    CartItemRead,
    CartRead,
    CheckoutCartRequest,
    CheckoutCartResponse,
    CreateOrderRequest,
    FavoriteToggleResponse,
    HealthResponse,
    MessageResponse,
    OrderRead,
    ProductRead,
    UpdateCartItemRequest,
)

settings = get_settings()
logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger(settings.service_name)

app = FastAPI(
    title="智选 Agent · Mall Service",
    description="Mock commerce API backed by MySQL.",
    version=settings.version,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


def probe_database() -> tuple[str, str]:
    """Return (MySQL version, database name); raises SQLAlchemyError on failure."""
    with engine.connect() as connection:
        version = str(connection.execute(text("SELECT VERSION()")).scalar_one())
        database = str(connection.execute(text("SELECT DATABASE()")).scalar_one())
    return version, database


@app.get("/health", response_model=HealthResponse, tags=["system"])
def health(response: Response) -> HealthResponse:
    started = perf_counter()
    checks = {"api": "ok"}
    try:
        version, database = probe_database()
        checks["database"] = "ok"
        return HealthResponse(
            status="ok",
            service=settings.service_name,
            version=settings.version,
            environment=settings.app_env,
            database="up",
            database_version=version,
            latency_ms=round((perf_counter() - started) * 1000, 2),
            checks=checks,
            detail=f"MySQL database: {database}",
        )
    except SQLAlchemyError as exc:
        logger.exception("MySQL health check failed")
        checks["database"] = "error"
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return HealthResponse(
            status="degraded",
            service=settings.service_name,
            version=settings.version,
            environment=settings.app_env,
            database="down",
            latency_ms=round((perf_counter() - started) * 1000, 2),
            checks=checks,
            detail=exc.__class__.__name__,
        )


@app.get("/v1/products", response_model=list[ProductRead], tags=["catalog"])
def list_products(
    keyword: str | None = Query(default=None, max_length=100),
    max_price: Decimal | None = Query(default=None, ge=0),
    min_memory_gb: int | None = Query(default=None, ge=1, le=1024),
    sort_by: Literal["recommended", "price_asc", "price_desc"] = "recommended",
    db: Session = Depends(get_db),
) -> list[Product]:
    statement = (
        select(Product)
        .options(selectinload(Product.images))
        .where(Product.status == "active")
    )
    if keyword and keyword.strip():
        pattern = f"%{keyword.strip()}%"
        statement = statement.where(
            or_(
                Product.name.ilike(pattern),
                Product.brand.ilike(pattern),
                Product.summary.ilike(pattern),
                Product.cpu.ilike(pattern),
                Product.gpu.ilike(pattern),
                Product.recommendation_label.ilike(pattern),
                Product.recommendation_reason.ilike(pattern),
            )
        )
    if max_price is not None:
        statement = statement.where(Product.price <= max_price)
    if min_memory_gb is not None:
        statement = statement.where(Product.memory_gb >= min_memory_gb)

    if sort_by == "price_desc":
        statement = statement.order_by(Product.price.desc(), Product.id.asc())
    elif sort_by == "price_asc":
        statement = statement.order_by(Product.price.asc(), Product.id.asc())
    else:
        statement = statement.order_by(Product.id.asc())
    return list(db.scalars(statement).all())


@app.get("/v1/products/{product_id}", response_model=ProductRead, tags=["catalog"])
def get_product(product_id: int, db: Session = Depends(get_db)) -> Product:
    statement = (
        select(Product)
        .options(selectinload(Product.images))
        .where(Product.id == product_id, Product.status == "active")
    )
    product = db.scalar(statement)
    if product is None:
        raise HTTPException(status_code=404, detail="商品不存在")
    return product


@app.get("/v1/favorites", response_model=list[ProductRead], tags=["favorites"])
def list_favorites(
    customer_id: int = Query(default=1, gt=0),
    db: Session = Depends(get_db),
) -> list[Product]:
    statement = (
        select(Product)
        .join(Favorite, Favorite.product_id == Product.id)
        .options(selectinload(Product.images))
        .where(
            Favorite.customer_id == customer_id,
            Product.status == "active",
        )
        .order_by(Favorite.created_at.desc(), Favorite.id.desc())
    )
    return list(db.scalars(statement).all())


@app.post(
    "/v1/favorites/{product_id}",
    response_model=FavoriteToggleResponse,
    tags=["favorites"],
)
def add_favorite(
    product_id: int,
    customer_id: int = Query(default=1, gt=0),
    db: Session = Depends(get_db),
) -> FavoriteToggleResponse:
    product = db.scalar(
        select(Product).where(
            Product.id == product_id,
            Product.status == "active",
        )
    )
    if product is None:
        raise HTTPException(status_code=404, detail="商品不存在或已下架")
    if db.get(Customer, customer_id) is None:
        raise HTTPException(status_code=404, detail="用户不存在")

    existing = db.scalar(
        select(Favorite).where(
            Favorite.customer_id == customer_id,
            Favorite.product_id == product_id,
        )
    )
    if existing is None:
        db.add(Favorite(customer_id=customer_id, product_id=product_id))
        try:
            db.commit()
        except SQLAlchemyError as exc:
            db.rollback()
            logger.exception("Favorite insert failed")
            raise HTTPException(status_code=409, detail="收藏失败，请稍后重试") from exc
    return FavoriteToggleResponse(
        product_id=product_id,
        customer_id=customer_id,
        favorited=True,
    )


@app.delete(
    "/v1/favorites/{product_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["favorites"],
)
def remove_favorite(
    product_id: int,
    customer_id: int = Query(default=1, gt=0),
    db: Session = Depends(get_db),
) -> Response:
    favorite = db.scalar(
        select(Favorite).where(
            Favorite.customer_id == customer_id,
            Favorite.product_id == product_id,
        )
    )
    if favorite is not None:
        db.delete(favorite)
        try:
            db.commit()
        except SQLAlchemyError as exc:
            db.rollback()
            logger.exception("Favorite delete failed")
            raise HTTPException(status_code=409, detail="取消收藏失败，请稍后重试") from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _cart_statement():
    return (
        select(Cart)
        .options(
            selectinload(Cart.items)
            .selectinload(CartItem.product)
            .selectinload(Product.images)
        )
    )


def _serialize_cart(
    cart: Cart | None,
    *,
    customer_id: int,
) -> CartRead:
    if cart is None:
        return CartRead(
            id=None,
            customer_id=customer_id,
            currency="CNY",
            version=0,
            items=[],
            item_count=0,
            total_amount=Decimal("0.00"),
            selected_item_count=0,
            selected_amount=Decimal("0.00"),
            updated_at=None,
        )
    items: list[CartItemRead] = []
    item_count = 0
    selected_item_count = 0
    total_amount = Decimal("0.00")
    selected_amount = Decimal("0.00")
    for item in cart.items:
        line_total = item.product.price * item.quantity
        item_count += item.quantity
        total_amount += line_total
        if item.is_selected:
            selected_item_count += item.quantity
            selected_amount += line_total
        items.append(
            CartItemRead(
                product=ProductRead.model_validate(item.product),
                quantity=item.quantity,
                is_selected=item.is_selected,
                line_total=line_total,
            )
        )
    return CartRead(
        id=cart.id,
        customer_id=cart.customer_id,
        currency=cart.currency,
        version=cart.version,
        items=items,
        item_count=item_count,
        total_amount=total_amount,
        selected_item_count=selected_item_count,
        selected_amount=selected_amount,
        updated_at=cart.updated_at,
    )


def _get_or_create_cart(db: Session, customer_id: int) -> Cart:
    cart = db.scalar(select(Cart).where(Cart.customer_id == customer_id))
    if cart is not None:
        return cart
    if db.get(Customer, customer_id) is None:
        raise HTTPException(status_code=404, detail="用户不存在")
    cart = Cart(customer_id=customer_id, currency="CNY")
    db.add(cart)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(
            select(Cart).where(Cart.customer_id == customer_id)
        )
        if existing is None:
            raise
        return existing
    return cart


@app.get("/v1/cart", response_model=CartRead, tags=["cart"])
def get_cart(
    customer_id: int = Query(default=1, gt=0),
    db: Session = Depends(get_db),
) -> CartRead:
    cart = db.scalar(
        _cart_statement().where(Cart.customer_id == customer_id)
    )
    return _serialize_cart(cart, customer_id=customer_id)


@app.put(
    "/v1/cart/items/{product_id}",
    response_model=CartRead,
    tags=["cart"],
)
def update_cart_item(
    product_id: int,
    payload: UpdateCartItemRequest,
    customer_id: int = Query(default=1, gt=0),
    db: Session = Depends(get_db),
) -> CartRead:
    product = db.scalar(
        select(Product).where(
            Product.id == product_id,
            Product.status == "active",
        )
    )
    if product is None:
        raise HTTPException(status_code=404, detail="商品不存在或已下架")
    cart = _get_or_create_cart(db, customer_id)
    item = db.scalar(
        select(CartItem).where(
            CartItem.cart_id == cart.id,
            CartItem.product_id == product_id,
        )
    )
    if item is None:
        db.add(
            CartItem(
                cart_id=cart.id,
                product_id=product_id,
                quantity=payload.quantity,
                is_selected=payload.is_selected,
            )
        )
    else:
        item.quantity = payload.quantity
        item.is_selected = payload.is_selected
    cart.version += 1
    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Cart item update failed")
        raise HTTPException(status_code=409, detail="购物车更新失败，请稍后重试") from exc
    updated = db.scalar(
        _cart_statement().where(Cart.id == cart.id)
    )
    assert updated is not None
    return _serialize_cart(updated, customer_id=customer_id)


@app.delete(
    "/v1/cart/items/{product_id}",
    response_model=CartRead,
    tags=["cart"],
)
def remove_cart_item(
    product_id: int,
    customer_id: int = Query(default=1, gt=0),
    db: Session = Depends(get_db),
) -> CartRead:
    cart = db.scalar(select(Cart).where(Cart.customer_id == customer_id))
    if cart is None:
        return _serialize_cart(None, customer_id=customer_id)
    item = db.scalar(
        select(CartItem).where(
            CartItem.cart_id == cart.id,
            CartItem.product_id == product_id,
        )
    )
    if item is not None:
        db.delete(item)
        cart.version += 1
        try:
            db.commit()
        except SQLAlchemyError as exc:
            db.rollback()
            logger.exception("Cart item delete failed")
            raise HTTPException(status_code=409, detail="购物车删除失败，请稍后重试") from exc
    updated = db.scalar(
        _cart_statement().where(Cart.id == cart.id)
    )
    return _serialize_cart(updated, customer_id=customer_id)


@app.delete(
    "/v1/cart",
    response_model=CartRead,
    tags=["cart"],
)
def clear_cart(
    customer_id: int = Query(default=1, gt=0),
    db: Session = Depends(get_db),
) -> CartRead:
    cart = db.scalar(
        _cart_statement().where(Cart.customer_id == customer_id)
    )
    if cart is not None:
        db.delete(cart)
        try:
            db.commit()
        except SQLAlchemyError as exc:
            db.rollback()
            logger.exception("Cart clear failed")
            raise HTTPException(status_code=409, detail="购物车清空失败，请稍后重试") from exc
    return _serialize_cart(None, customer_id=customer_id)


@app.post(
    "/v1/cart/checkout",
    response_model=CheckoutCartResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["cart"],
)
def checkout_cart(
    payload: CheckoutCartRequest,
    customer_id: int = Query(default=1, gt=0),
    db: Session = Depends(get_db),
) -> CheckoutCartResponse:
    if payload.idempotency_key:
        existing = db.scalar(
            select(Order)
            .options(selectinload(Order.items))
            .where(
                Order.customer_id == customer_id,
                Order.idempotency_key == payload.idempotency_key,
            )
        )
        if existing is not None:
            current_cart = db.scalar(
                _cart_statement().where(Cart.customer_id == customer_id)
            )
            return CheckoutCartResponse(
                order=OrderRead.model_validate(existing),
                cart=_serialize_cart(
                    current_cart,
                    customer_id=customer_id,
                ),
            )
    cart = db.scalar(
        _cart_statement().where(Cart.customer_id == customer_id)
    )
    if cart is None:
        raise HTTPException(status_code=409, detail="购物车为空")
    selected = [item for item in cart.items if item.is_selected]
    if not selected:
        raise HTTPException(status_code=409, detail="请先选择要结算的商品")
    unavailable = [
        item.product.name
        for item in selected
        if item.product.status != "active"
    ]
    if unavailable:
        raise HTTPException(
            status_code=409,
            detail=f"以下商品已下架：{'、'.join(unavailable)}",
        )

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    order_no = "MM" + now.strftime("%Y%m%d%H%M%S%f") + secrets.token_hex(2).upper()
    total = sum(
        (item.product.price * item.quantity for item in selected),
        Decimal("0.00"),
    )
    order = Order(
        order_no=order_no,
        customer_id=customer_id,
        status="unpaid",
        currency=cart.currency,
        total_amount=total,
        submitted_at=now,
        idempotency_key=payload.idempotency_key,
    )
    for item in selected:
        order.items.append(
            OrderItem(
                product_id=item.product.id,
                sku=item.product.sku,
                product_name=item.product.name,
                unit_price=item.product.price,
                quantity=item.quantity,
                currency=item.product.currency,
            )
        )
    db.add(order)
    db.flush()
    db.add(
        OrderStatusHistory(
            order_id=order.id,
            from_status=None,
            to_status="unpaid",
            changed_by_customer_id=customer_id,
            note="Cart checkout created the order.",
        )
    )
    for item in selected:
        db.delete(item)
    cart.version += 1
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if payload.idempotency_key:
            existing = db.scalar(
                select(Order)
                .options(selectinload(Order.items))
                .where(
                    Order.customer_id == customer_id,
                    Order.idempotency_key == payload.idempotency_key,
                )
            )
            if existing is not None:
                current_cart = db.scalar(
                    _cart_statement().where(
                        Cart.customer_id == customer_id
                    )
                )
                return CheckoutCartResponse(
                    order=OrderRead.model_validate(existing),
                    cart=_serialize_cart(
                        current_cart,
                        customer_id=customer_id,
                    ),
                )
        raise HTTPException(
            status_code=409,
            detail="购物车结算冲突，请刷新后重试",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Cart checkout failed")
        raise HTTPException(status_code=409, detail="购物车结算失败，请稍后重试") from exc

    db.expire_all()
    created_order = db.scalar(
        select(Order)
        .options(selectinload(Order.items))
        .where(Order.id == order.id)
    )
    updated_cart = db.scalar(
        _cart_statement().where(Cart.id == cart.id)
    )
    assert created_order is not None
    return CheckoutCartResponse(
        order=OrderRead.model_validate(created_order),
        cart=_serialize_cart(updated_cart, customer_id=customer_id),
    )


@app.get("/v1/orders", response_model=list[OrderRead], tags=["orders"])
def list_orders(
    customer_id: int = 1,
    db: Session = Depends(get_db),
) -> list[Order]:
    statement = (
        select(Order)
        .options(selectinload(Order.items))
        .where(Order.customer_id == customer_id)
        .order_by(Order.created_at.desc(), Order.id.desc())
    )
    return list(db.scalars(statement).all())


@app.post(
    "/v1/orders",
    response_model=OrderRead,
    status_code=status.HTTP_201_CREATED,
    tags=["orders"],
)
def create_order(
    payload: CreateOrderRequest,
    db: Session = Depends(get_db),
) -> Order:
    product = db.scalar(
        select(Product).where(
            Product.id == payload.product_id,
            Product.status == "active",
        )
    )
    if product is None:
        raise HTTPException(status_code=404, detail="商品不存在或已下架")

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    order_no = "MM" + now.strftime("%Y%m%d%H%M%S%f") + secrets.token_hex(2).upper()
    total = product.price * payload.quantity
    order = Order(
        order_no=order_no,
        customer_id=payload.customer_id,
        status="unpaid",
        currency=product.currency,
        total_amount=total,
        submitted_at=now,
    )
    order.items.append(
        OrderItem(
            product_id=product.id,
            sku=product.sku,
            product_name=product.name,
            unit_price=product.price,
            quantity=payload.quantity,
            currency=product.currency,
        )
    )
    db.add(order)
    db.flush()
    db.add(
        OrderStatusHistory(
            order_id=order.id,
            from_status=None,
            to_status="unpaid",
            changed_by_customer_id=payload.customer_id,
            note="Mock checkout created the order.",
        )
    )
    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Order insert failed")
        raise HTTPException(status_code=409, detail="订单创建失败，请稍后重试") from exc

    statement = (
        select(Order)
        .options(selectinload(Order.items))
        .where(Order.id == order.id)
    )
    created = db.scalar(statement)
    assert created is not None
    return created


@app.post(
    "/v1/orders/{order_id}/pay",
    response_model=OrderRead,
    tags=["orders"],
)
def pay_order(order_id: int, db: Session = Depends(get_db)) -> Order:
    order = db.scalar(
        select(Order)
        .options(selectinload(Order.items))
        .where(Order.id == order_id)
    )
    if order is None:
        raise HTTPException(status_code=404, detail="订单不存在")
    if order.status != "unpaid":
        raise HTTPException(
            status_code=409,
            detail=f"当前订单状态为 {order.status}，不能重复付款",
        )

    order.status = "paid"
    db.add(
        OrderStatusHistory(
            order_id=order.id,
            from_status="unpaid",
            to_status="paid",
            changed_by_customer_id=order.customer_id,
            note="Mock payment completed.",
        )
    )
    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Mock payment failed")
        raise HTTPException(status_code=409, detail="模拟支付失败") from exc
    db.refresh(order)
    return order


@app.delete(
    "/v1/orders/{order_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["orders"],
)
def delete_order(order_id: int, db: Session = Depends(get_db)) -> Response:
    """Remove an order from the mock workbench; production orders should be cancelled."""
    order = db.get(Order, order_id)
    if order is not None:
        db.delete(order)
        try:
            db.commit()
        except SQLAlchemyError as exc:
            db.rollback()
            logger.exception("Mock order delete failed")
            raise HTTPException(status_code=409, detail="删除订单失败，请稍后重试") from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get("/v1", response_model=MessageResponse, include_in_schema=False)
def api_root() -> MessageResponse:
    return MessageResponse(message="mall-service API is running")

