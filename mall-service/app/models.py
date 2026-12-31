from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.mysql import BIGINT
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def bigint_unsigned() -> BIGINT:
    return BIGINT(unsigned=True)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=func.current_timestamp(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=func.current_timestamp(),
        server_onupdate=func.current_timestamp(),
    )


class Category(TimestampMixin, Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(bigint_unsigned(), primary_key=True, autoincrement=True)
    parent_id: Mapped[int | None] = mapped_column(
        bigint_unsigned(),
        ForeignKey("categories.id", name="fk_categories_parent", ondelete="SET NULL"),
        nullable=True,
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")


class Product(TimestampMixin, Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("price >= 0", name="ck_products_price_non_negative"),
        CheckConstraint(
            "status IN ('draft', 'active', 'archived')",
            name="ck_products_status",
        ),
        Index("idx_products_category_status", "category_id", "status"),
        Index("idx_products_status_price", "status", "price"),
    )

    id: Mapped[int] = mapped_column(bigint_unsigned(), primary_key=True, autoincrement=True)
    category_id: Mapped[int] = mapped_column(
        bigint_unsigned(),
        ForeignKey("categories.id", name="fk_products_category", ondelete="RESTRICT"),
        nullable=False,
    )
    sku: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    brand: Mapped[str] = mapped_column(String(80), nullable=False)
    summary: Mapped[str | None] = mapped_column(String(500), nullable=True)
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="CNY")
    cpu: Mapped[str | None] = mapped_column(String(80), nullable=True)
    gpu: Mapped[str | None] = mapped_column(String(80), nullable=True)
    memory_gb: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    storage_gb: Mapped[int | None] = mapped_column(Integer, nullable=True)
    screen_description: Mapped[str | None] = mapped_column(String(120), nullable=True)
    recommendation_label: Mapped[str | None] = mapped_column(String(40), nullable=True)
    recommendation_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    attributes: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")

    category: Mapped[Category] = relationship()
    images: Mapped[list[ProductImage]] = relationship(
        back_populates="product",
        order_by="ProductImage.sort_order",
    )


class ProductImage(TimestampMixin, Base):
    __tablename__ = "product_images"
    __table_args__ = (
        UniqueConstraint("product_id", "sort_order", name="uq_product_images_order"),
        CheckConstraint("sort_order >= 0", name="ck_product_images_sort_order"),
    )

    id: Mapped[int] = mapped_column(bigint_unsigned(), primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(
        bigint_unsigned(),
        ForeignKey("products.id", name="fk_product_images_product", ondelete="CASCADE"),
        nullable=False,
    )
    url: Mapped[str] = mapped_column(String(500), nullable=False)
    alt_text: Mapped[str] = mapped_column(String(200), nullable=False)
    sort_order: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    product: Mapped[Product] = relationship(back_populates="images")


class Customer(TimestampMixin, Base):
    __tablename__ = "customers"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'disabled')",
            name="ck_customers_status",
        ),
    )

    id: Mapped[int] = mapped_column(bigint_unsigned(), primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")


class Favorite(TimestampMixin, Base):
    __tablename__ = "favorites"
    __table_args__ = (
        UniqueConstraint("customer_id", "product_id", name="uq_favorites_customer_product"),
        Index("idx_favorites_product_id", "product_id"),
    )

    id: Mapped[int] = mapped_column(bigint_unsigned(), primary_key=True, autoincrement=True)
    customer_id: Mapped[int] = mapped_column(
        bigint_unsigned(),
        ForeignKey("customers.id", name="fk_favorites_customer", ondelete="CASCADE"),
        nullable=False,
    )
    product_id: Mapped[int] = mapped_column(
        bigint_unsigned(),
        ForeignKey("products.id", name="fk_favorites_product", ondelete="CASCADE"),
        nullable=False,
    )


class Cart(TimestampMixin, Base):
    __tablename__ = "carts"
    __table_args__ = (
        UniqueConstraint("customer_id", name="uq_carts_customer"),
        CheckConstraint("version >= 1", name="ck_carts_version_positive"),
    )

    id: Mapped[int] = mapped_column(
        bigint_unsigned(),
        primary_key=True,
        autoincrement=True,
    )
    customer_id: Mapped[int] = mapped_column(
        bigint_unsigned(),
        ForeignKey("customers.id", name="fk_carts_customer", ondelete="CASCADE"),
        nullable=False,
    )
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="CNY")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    items: Mapped[list[CartItem]] = relationship(
        back_populates="cart",
        order_by="CartItem.id",
        cascade="all, delete-orphan",
    )


class CartItem(TimestampMixin, Base):
    __tablename__ = "cart_items"
    __table_args__ = (
        UniqueConstraint("cart_id", "product_id", name="uq_cart_items_cart_product"),
        CheckConstraint(
            "quantity BETWEEN 1 AND 99",
            name="ck_cart_items_quantity",
        ),
        Index("idx_cart_items_product_id", "product_id"),
    )

    id: Mapped[int] = mapped_column(
        bigint_unsigned(),
        primary_key=True,
        autoincrement=True,
    )
    cart_id: Mapped[int] = mapped_column(
        bigint_unsigned(),
        ForeignKey("carts.id", name="fk_cart_items_cart", ondelete="CASCADE"),
        nullable=False,
    )
    product_id: Mapped[int] = mapped_column(
        bigint_unsigned(),
        ForeignKey(
            "products.id",
            name="fk_cart_items_product",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_selected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    cart: Mapped[Cart] = relationship(back_populates="items")
    product: Mapped[Product] = relationship()


class Order(TimestampMixin, Base):
    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint("total_amount >= 0", name="ck_orders_total_non_negative"),
        CheckConstraint(
            "status IN ('draft', 'unpaid', 'paid', 'shipped', 'completed', 'cancelled', 'refunded')",
            name="ck_orders_status",
        ),
        Index("idx_orders_customer_status", "customer_id", "status", "created_at"),
        UniqueConstraint(
            "customer_id",
            "idempotency_key",
            name="uq_orders_customer_idempotency",
        ),
    )

    id: Mapped[int] = mapped_column(bigint_unsigned(), primary_key=True, autoincrement=True)
    order_no: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    customer_id: Mapped[int] = mapped_column(
        bigint_unsigned(),
        ForeignKey("customers.id", name="fk_orders_customer", ondelete="RESTRICT"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="CNY")
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(
        String(80),
        nullable=True,
    )

    customer: Mapped[Customer] = relationship()
    items: Mapped[list[OrderItem]] = relationship(
        back_populates="order",
        order_by="OrderItem.id",
        cascade="all, delete-orphan",
    )


class OrderItem(TimestampMixin, Base):
    __tablename__ = "order_items"
    __table_args__ = (
        UniqueConstraint("order_id", "product_id", name="uq_order_items_order_product"),
        CheckConstraint("unit_price >= 0", name="ck_order_items_price_non_negative"),
        CheckConstraint("quantity >= 1", name="ck_order_items_quantity_positive"),
        Index("idx_order_items_product_id", "product_id"),
    )

    id: Mapped[int] = mapped_column(bigint_unsigned(), primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(
        bigint_unsigned(),
        ForeignKey("orders.id", name="fk_order_items_order", ondelete="CASCADE"),
        nullable=False,
    )
    product_id: Mapped[int] = mapped_column(
        bigint_unsigned(),
        ForeignKey("products.id", name="fk_order_items_product", ondelete="RESTRICT"),
        nullable=False,
    )
    sku: Mapped[str] = mapped_column(String(40), nullable=False)
    product_name: Mapped[str] = mapped_column(String(200), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="CNY")

    order: Mapped[Order] = relationship(back_populates="items")
    product: Mapped[Product] = relationship()


class OrderStatusHistory(TimestampMixin, Base):
    __tablename__ = "order_status_history"
    __table_args__ = (
        CheckConstraint(
            "from_status IS NULL OR from_status IN "
            "('draft', 'unpaid', 'paid', 'shipped', 'completed', 'cancelled', 'refunded')",
            name="ck_order_status_history_from",
        ),
        CheckConstraint(
            "to_status IN "
            "('draft', 'unpaid', 'paid', 'shipped', 'completed', 'cancelled', 'refunded')",
            name="ck_order_status_history_to",
        ),
        Index("idx_order_status_history_order", "order_id", "created_at"),
        Index("idx_order_status_history_customer", "changed_by_customer_id"),
    )

    id: Mapped[int] = mapped_column(bigint_unsigned(), primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(
        bigint_unsigned(),
        ForeignKey("orders.id", name="fk_order_status_history_order", ondelete="CASCADE"),
        nullable=False,
    )
    from_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    to_status: Mapped[str] = mapped_column(String(20), nullable=False)
    changed_by_customer_id: Mapped[int | None] = mapped_column(
        bigint_unsigned(),
        ForeignKey(
            "customers.id",
            name="fk_order_status_history_customer",
            ondelete="SET NULL",
        ),
        nullable=True,
    )
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)

