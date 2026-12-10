"""给已上架的旧版本补填 README，用于详情接口展示。

加 readme 列之前提交的版本，库里这个字段是 NULL，详情弹窗看不到说明。
这个脚本从包目录里的 README.md 读出来回填，跑完即可，不用常驻。

默认只预览不写库；确认无误后加 --apply 才真正更新。

用法（本机有源码时）：
    python tools/backfill_readmes.py              # 预览
    python tools/backfill_readmes.py --apply      # 写入（会先问确认）
    BACKFILL_CONFIRM=yes python tools/backfill_readmes.py --apply   # 非交互写入

Docker 部署（镜像不含 tools 目录，把本文件从宿主机喂进容器 stdin）：
    docker exec -i pluginhub-backend python - < tools/backfill_readmes.py
    BACKFILL_CONFIRM=yes docker exec -i pluginhub-backend \
        python - --apply < tools/backfill_readmes.py

写入前请先备份数据库。脚本幂等：已有 README 的版本会跳过，重复跑不会覆盖。
只读包根目录的 README.md，不递归；超过大小上限的按空处理，与提交时口径一致。
"""

import os
import sys
from pathlib import Path

# 两种跑法都要支持：
# 1. 本机直接跑脚本文件：从仓库结构推导 backend 路径；
# 2. docker exec -i 容器 python - < 本文件：stdin 里没有 __file__，
#    这时用镜像里的 PYTHONPATH=/app（backend/app 已被 COPY 到 /app/app）。
# stdin 模式下 __file__ 可能是"<stdin>"，不是真实文件，要按当前目录找。
if "__file__" in globals() and Path(__file__).is_file():
    backend_path = Path(__file__).resolve().parent.parent / "backend"
else:
    # 容器里靠 PYTHONPATH=/app；本机从当前目录找 backend。
    backend_path = Path.cwd() / "backend"
if backend_path.is_dir() and str(backend_path) not in sys.path:
    sys.path.insert(0, str(backend_path))

import asyncio

from sqlalchemy import select, update

from app.common.config import Settings
from app.models.plugin import Plugin, PluginVersion
from app.services.plugin_source_service import PluginSourceService


async def main(apply: bool) -> int:
    settings = Settings.from_env()
    from app.common.database import Database

    db = Database(settings)
    await db.initialize()
    read_readme = PluginSourceService.read_package_readme
    filled = 0
    skipped = 0
    missing = 0
    if apply:
        # 单列更新虽然影响小，但要先让用户确认已备份，避免误操作。
        # 非交互环境（脚本/automation）用 BACKFILL_CONFIRM=yes 跳过提问。
        if os.getenv("BACKFILL_CONFIRM") != "yes" and sys.stdin.isatty():
            try:
                answer = input(
                    "写入前请确认已备份数据库。输入 yes 继续："
                ).strip().lower()
            except EOFError:
                answer = ""
            if answer != "yes":
                print("已取消，没有写库。")
                await db.close()
                return 1
    try:
        async with db.session_factory() as session:
            rows = (
                await session.execute(
                    select(PluginVersion, Plugin)
                    .join(Plugin, Plugin.plugin_id == PluginVersion.plugin_id)
                    .where(
                        PluginVersion.is_deleted.is_(False),
                        Plugin.is_deleted.is_(False),
                        Plugin.is_published.is_(True),
                        PluginVersion.review_status == "approved",
                    )
                    .order_by(Plugin.plugin_id, PluginVersion.version)
                )
            ).all()
            print(f"共 {len(rows)} 个已上架版本待检查\n")

            for version, plugin in rows:
                label = f"{version.plugin_id} {version.version}"
                if (version.readme or "").strip():
                    skipped += 1
                    continue
                package_dir = Path(str(version.package_path or ""))
                if not package_dir.is_dir():
                    print(f"  [跳过] {label}：包目录不存在 {package_dir}")
                    missing += 1
                    continue
                readme = read_readme(package_dir)
                if not readme:
                    print(f"  [跳过] {label}：包内没有可用 README")
                    missing += 1
                    continue
                preview = readme.splitlines()[0][:60]
                if apply:
                    await session.execute(
                        update(PluginVersion)
                        .where(PluginVersion.id == version.id)
                        .values(readme=readme)
                    )
                    await session.commit()
                    print(f"  [已回填] {label}：{preview}")
                else:
                    print(f"  [可回填] {label}：{preview}")
                filled += 1
    finally:
        await db.close()

    print(
        f"\n汇总：可回填 {filled}，已有 README 跳过 {skipped}，"
        f"无 README 或包缺失 {missing}"
    )
    if not apply:
        print("当前是预览，没有写库。确认后加 --apply 真正回填（先备份数据库）。")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main("--apply" in sys.argv)))
