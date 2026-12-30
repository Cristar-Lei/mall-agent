import logging
import secrets
from datetime import datetime, timezone
from time import perf_counter

from fastapi import Depends, FastAPI, HTTPException, Response, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from .config import get_settings
from .db import engine, get_db
from .models import Order, OrderItem, OrderStatusHistory, Product
from .schemas import (
    CreateOrderRequest,
    HealthResponse,
    MessageResponse,
    OrderRead,
    ProductRead,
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
    allow_methods=["GET", "POST", "OPTIONS"],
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
def list_products(db: Session = Depends(get_db)) -> list[Product]:
    statement = (
        select(Product)
        .options(selectinload(Product.images))
        .where(Product.status == "active")
        .order_by(Product.price.asc(), Product.id.asc())
    )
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


@app.get("/v1", response_model=MessageResponse, include_in_schema=False)
def api_root() -> MessageResponse:
    return MessageResponse(message="mall-service API is running")

