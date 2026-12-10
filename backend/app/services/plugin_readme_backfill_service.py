"""给已上架版本补填包内 README，供插件详情展示。

加 readme 列之前提交的版本没有正文，详情弹窗看不到说明。本服务在启动时
扫一遍缺失的行，从包目录的 README.md 读出来回填；之后每次启动只查缺失行，
补齐后是空查询，成本可忽略。

只处理已上架且未软删除的版本；已有正文的跳过，重复跑不会覆盖。
README 是锦上添花：包目录不存在、文件过大或读取失败都跳过，不抛异常，
绝不能因为回填失败挡住应用启动。

读取口径与提交版本时一致（PluginSourceService.read_package_readme），
两处共用同一个方法，避免规则漂移。
"""

import logging
from pathlib import Path

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.plugin import Plugin, PluginVersion
from app.services.plugin_source_service import PluginSourceService


logger = logging.getLogger("uvicorn.error")


async def backfill_missing_readmes(session: AsyncSession) -> dict[str, int]:
    """回填缺失的 README 正文。

    Args:
        session: 数据库会话，调用方负责在事务中传入。
    Returns:
        统计字典：filled 本次回填数，missing 包或 README 缺失数。
    """
    rows = (
        await session.execute(
            select(PluginVersion, Plugin)
            .join(Plugin, Plugin.plugin_id == PluginVersion.plugin_id)
            .where(
                PluginVersion.is_deleted.is_(False),
                Plugin.is_deleted.is_(False),
                Plugin.is_published.is_(True),
                PluginVersion.review_status == "approved",
                # 只查缺失行：补齐后就是空查询，不必每次扫全表。
                or_(
                    PluginVersion.readme.is_(None),
                    PluginVersion.readme == "",
                ),
            )
        )
    ).all()

    filled = 0
    missing = 0
    read_readme = PluginSourceService.read_package_readme
    for version, _plugin in rows:
        label = f"{version.plugin_id} {version.version}"
        package_dir = Path(str(version.package_path or ""))
        if not package_dir.is_dir():
            logger.info("回填 README 跳过：%s，包目录不存在", label)
            missing += 1
            continue
        readme = read_readme(package_dir)
        if not readme:
            missing += 1
            continue
        await session.execute(
            update(PluginVersion)
            .where(PluginVersion.id == version.id)
            .values(readme=readme)
        )
        filled += 1

    if filled:
        await session.commit()
        logger.info("已回填 %s 个版本的 README", filled)
    return {"filled": filled, "missing": missing}
