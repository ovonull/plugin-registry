"""用户、会话、验证码、系统设置与数据字典模型。"""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    Base,
    IntegerPrimaryKeyMixin,
    SoftDeleteMixin,
    TimestampMixin,
)


class User(Base, IntegerPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    """系统登录用户。"""

    __tablename__ = "users"

    username: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    email: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True, index=True)
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    nickname: Mapped[str] = mapped_column(String(50), nullable=False)
    role_code: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class AuthSession(Base, IntegerPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    """可撤销的用户登录会话。"""

    __tablename__ = "auth_sessions"

    owner_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)


class GeetestChallenge(Base, IntegerPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    """极验初始化与验证状态，支持多进程部署下的一次性消费。"""

    __tablename__ = "geetest_challenges"
    __table_args__ = (UniqueConstraint("challenge", name="uq_geetest_challenge"),)

    challenge: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)


class EmailCode(Base, IntegerPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    """邮箱验证码记录，只持久化摘要并支持一次性使用。"""

    __tablename__ = "email_codes"
    __table_args__ = (
        Index("ix_email_code_lookup", "email", "purpose", "used_at"),
        Index("ix_email_code_owner", "owner_id"),
    )

    owner_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    purpose: Mapped[str] = mapped_column(String(30), nullable=False)
    challenge: Mapped[str] = mapped_column(String(128), nullable=False)
    code_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    request_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)


class SystemSetting(Base, IntegerPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    """按功能分组存储全局系统设置。"""

    __tablename__ = "system_settings"
    __table_args__ = (
        UniqueConstraint("setting_key", name="uq_system_setting_key"),
        Index("ix_system_setting_group", "group_name"),
    )

    group_name: Mapped[str] = mapped_column(String(32), nullable=False)
    setting_key: Mapped[str] = mapped_column(String(128), nullable=False)
    setting_value: Mapped[str] = mapped_column(Text, nullable=False, default="")
    description: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    is_sensitive: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class DataDictionary(Base, IntegerPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    """集中维护角色等枚举的中文显示值。"""

    __tablename__ = "data_dictionaries"
    __table_args__ = (
        UniqueConstraint("dict_type", "item_code", name="uq_dictionary_type_code"),
    )

    dict_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    item_code: Mapped[str] = mapped_column(String(50), nullable=False)
    item_name: Mapped[str] = mapped_column(String(100), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
