"""
插件系统的数据库模型。

功能：
1. 维护插件身份、版本与审核状态（审核状态机只落在 plugin_versions 上）；
2. 维护免审核作者的信任名单（所有注册用户都能提交，名单内提交后免审核）；
3. 以「只追加」方式记录审核流水，供事后追责；
4. 维护对外分发接口的接入令牌。

设计约定：
- 表之间不使用外键约束，关联关系全部由代码维护（与项目既有规范一致）；
- plugin_reviews 只追加，不提供 UPDATE / DELETE 入口；
- 审核状态只存在于 plugin_versions，plugins.is_published 是管理员的上架总闸，两者独立。
"""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    Base,
    IntegerPrimaryKeyMixin,
    SoftDeleteMixin,
    TimestampMixin,
)


class Plugin(Base, IntegerPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    """插件主表：保存插件身份信息与上架总闸。"""

    __tablename__ = "plugins"
    __table_args__ = (
        UniqueConstraint("plugin_id", name="uq_plugin_identifier"),
        Index("ix_plugin_published", "is_published"),
        Index("ix_plugin_owner_published", "owner_id", "is_published"),
    )

    # 清单中的插件标识，一经入库禁止修改，改名视为新插件，防止绕过审核换内容。
    plugin_id: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    summary: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    author_name: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    author_url: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    homepage: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    license: Mapped[str] = mapped_column(String(50), nullable=False, default="")
    # 取值 repo（代码仓库）或 zip（上传压缩包），中文名称由 plugin_source_type 数据字典提供。
    source_type: Mapped[str] = mapped_column(String(20), nullable=False, default="zip")
    repo_url: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    icon_path: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    owner_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # 当前生效版本，指向 plugin_versions.id；由审核通过时更新，不使用外键约束。
    current_version_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 管理员上架总闸，默认关闭，只有上架后的插件才能被安装启用。
    is_published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # 插件包被下游下载的次数。插件库自身不安装插件，只能以下载量反映热度；
    # 老数据补列后为 NULL，读取时统一按 0 处理。
    download_count: Mapped[int | None] = mapped_column(Integer, nullable=True, default=0)


class PluginVersion(Base, IntegerPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    """插件版本表：审核状态机的唯一载体。"""

    __tablename__ = "plugin_versions"
    __table_args__ = (
        UniqueConstraint("plugin_id", "version", name="uq_plugin_version"),
        Index("ix_plugin_version_review", "review_status", "is_deleted"),
    )

    plugin_id: Mapped[str] = mapped_column(String(100), nullable=False)
    version: Mapped[str] = mapped_column(String(30), nullable=False)
    manifest_json: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # 插件在清单中申请的能力
    capabilities_json: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # 管理员实际批准的能力，允许小于申请，运行期以本字段为准
    granted_capabilities_json: Mapped[str] = mapped_column(
        Text, nullable=False, default=""
    )
    entry: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    package_path: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    # 包内 README.md 的正文，提交版本时读取并入库。详情接口直接返回它，
    # 不依赖运行时包目录还在不在；没有 README 的插件留空。
    readme: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # 归一化后包内容的 sha256，用于发现提交后内容被偷改
    checksum: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    # 仓库来源的 git tag 或 commit，压缩包来源为空
    source_ref: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    # 取值 pending / approved / rejected，中文名称由 plugin_review_status 数据字典提供。
    review_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pending"
    )
    reviewed_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    review_comment: Mapped[str] = mapped_column(Text, nullable=False, default="")
    min_host_version: Mapped[str] = mapped_column(String(30), nullable=False, default="")
    max_host_version: Mapped[str] = mapped_column(String(30), nullable=False, default="")
    owner_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)


class PluginTrustedAuthor(Base, IntegerPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    """信任名单：提交插件版本后免审核直接上架的作者。"""

    __tablename__ = "plugin_trusted_authors"
    __table_args__ = (
        UniqueConstraint("user_id", name="uq_plugin_trusted_author"),
    )

    user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    granted_by: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    reason: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    # 撤销授权时置为 False，保留历史授权记录，不做物理删除。
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class PluginReview(Base, IntegerPrimaryKeyMixin, TimestampMixin):
    """插件审核流水，只追加，禁止 UPDATE / DELETE。"""

    __tablename__ = "plugin_reviews"
    __table_args__ = (
        Index("ix_plugin_review_plugin", "plugin_id", "created_at"),
        Index("ix_plugin_review_reviewer", "reviewer_id", "created_at"),
    )

    plugin_id: Mapped[str] = mapped_column(String(100), nullable=False)
    version: Mapped[str] = mapped_column(String(30), nullable=False, default="")
    # 取值 submit / approve / reject / publish / unpublish / delete，中文名称由 plugin_review_action 字典提供。
    action: Mapped[str] = mapped_column(String(30), nullable=False)
    from_status: Mapped[str] = mapped_column(String(20), nullable=False, default="")
    to_status: Mapped[str] = mapped_column(String(20), nullable=False, default="")
    reviewer_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    comment: Mapped[str] = mapped_column(Text, nullable=False, default="")


class RegistryToken(Base, IntegerPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    """插件库分发接口的接入令牌。

    只保存摘要与前缀：明文仅创建时返回一次，之后无法再读取，
    与「单条 settings 加密保存」相比更适合发给多个下游并逐个吊销。

    令牌分两种归属，鉴权时一视同仁，只是「谁能在哪里看到、谁能吊销」不同：

    - ``owner_id`` 为空：系统级令牌，由管理员在「系统设置 → 接入令牌」发放，
      通常发给机房里的下游服务共用；
    - ``owner_id`` 为某个账号：个人令牌，账号在「个人设置 → 接入令牌」自行创建，
      账号之间互相看不见，也吊销不了对方的。
    """

    __tablename__ = "registry_tokens"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_registry_token_hash"),
        Index("ix_registry_token_active", "is_deleted"),
        Index("ix_registry_token_owner", "owner_id", "is_deleted"),
    )

    # 用途标注，例如「NapCatQQ Service 生产」，方便区分是谁在用。
    name: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    # 归属账号；老数据与系统级令牌为 NULL，表示「不属于任何个人」。
    owner_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # sha256 摘要，用于等值比对；不存明文。
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    # 明文前缀（reg_ 加前 8 位），仅用于列表展示与人工核对。
    token_prefix: Mapped[str] = mapped_column(String(24), nullable=False, default="")
    # 最近一次通过鉴权的时间，用于判断某个下游是否还在用。
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
