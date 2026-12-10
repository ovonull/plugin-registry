"""手动触发一次 README 回填。

后端启动时已自动回填老版本缺失的 README，正常无需手动跑。
这个脚本留给特殊情况：启动回填失败后补跑，或在部署环境里立即验证效果。

回填逻辑在 app.services.plugin_readme_backfill_service，本脚本只做
数据库初始化、备份确认和结果打印，不重复实现规则。

用法（本机有源码时）：
    python tools/backfill_readmes.py

Docker 部署（镜像不含 tools 目录，把本文件从宿主机喂进容器 stdin）：
    docker exec -i pluginhub-backend python - < tools/backfill_readmes.py
    BACKFILL_CONFIRM=yes docker exec -i pluginhub-backend python - < tools/backfill_readmes.py

写入前请先备份数据库。脚本幂等：已有 README 的版本会跳过，重复跑不会覆盖。
"""

import os
import sys
from pathlib import Path

# stdin 模式下 __file__ 可能是"<stdin>"，不是真实文件，要按当前目录找。
if "__file__" in globals() and Path(__file__).is_file():
    backend_path = Path(__file__).resolve().parent.parent / "backend"
else:
    # 容器里靠 PYTHONPATH=/app；本机从当前目录找 backend。
    backend_path = Path.cwd() / "backend"
if backend_path.is_dir() and str(backend_path) not in sys.path:
    sys.path.insert(0, str(backend_path))

import asyncio

from app.common.config import Settings
from app.services.plugin_readme_backfill_service import backfill_missing_readmes


async def main() -> int:
    settings = Settings.from_env()
    from app.common.database import Database

    # 单列更新虽然影响小，但要先让用户确认已备份，避免误操作。
    # 非交互环境（docker exec）用 BACKFILL_CONFIRM=yes 跳过提问。
    if os.getenv("BACKFILL_CONFIRM") != "yes" and sys.stdin.isatty():
        try:
            answer = input("写入前请确认已备份数据库。输入 yes 继续：").strip().lower()
        except EOFError:
            answer = ""
        if answer != "yes":
            print("已取消，没有写库。")
            return 1

    db = Database(settings)
    await db.initialize()
    try:
        async with db.session_factory() as session:
            result = await backfill_missing_readmes(session)
    finally:
        await db.close()

    print(
        f"回填完成：新填 {result['filled']} 个，"
        f"无 README 或包缺失 {result['missing']} 个。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
