"""集中定义角色代码与数据范围。"""

from app.models.entities import User


ROLE_ADMIN = "admin"
ROLE_USER = "user"


def is_admin(user: User) -> bool:
    """判断用户是否为管理员。"""
    return user.role_code == ROLE_ADMIN


def owner_scope(user: User) -> int | None:
    """返回查询数据范围，管理员返回 None 表示可查看全部。"""
    return None if is_admin(user) else user.id
