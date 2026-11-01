"""后端请求参数模型与输入校验。"""

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator


USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_]{3,30}$")
BOT_QQ_PATTERN = re.compile(r"^[1-9][0-9]{4,19}$")


def validate_username_value(value: str) -> str:
    """校验并规范化用户名。"""
    value = value.strip()
    if not USERNAME_PATTERN.fullmatch(value):
        raise ValueError("用户名只能包含字母、数字和下划线")
    return value


def validate_password_strength_value(value: str) -> str:
    """校验密码必须同时包含字母和数字。"""
    if not any(char.isalpha() for char in value) or not any(
        char.isdigit() for char in value
    ):
        raise ValueError("密码必须同时包含字母和数字")
    return value


class LoginRequest(BaseModel):
    """账号密码、邮箱密码和邮箱验证码三种登录方式。"""

    login_type: Literal["username_password", "email_password", "email_code"]
    username: str | None = Field(default=None, max_length=30)
    email: EmailStr | None = None
    password: str | None = Field(default=None, max_length=128)
    email_code: str | None = Field(default=None, pattern=r"^\d{6}$")
    geetest_challenge: str = Field(min_length=16, max_length=128)


class RegisterRequest(BaseModel):
    """邮箱验证后的普通用户注册参数。"""

    username: str = Field(min_length=3, max_length=30)
    nickname: str | None = Field(default=None, max_length=50)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    email_code: str = Field(pattern=r"^\d{6}$")
    geetest_challenge: str = Field(min_length=16, max_length=128)

    @field_validator("username")
    @classmethod
    def validate_username(cls, value: str) -> str:
        """限制用户名仅包含字母、数字和下划线。"""
        return validate_username_value(value)

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, value: str) -> str:
        """注册密码必须同时包含字母和数字。"""
        return validate_password_strength_value(value)


class AdminUserCreateRequest(BaseModel):
    """管理员在后台直接创建普通用户的参数。"""

    model_config = ConfigDict(str_strip_whitespace=True)

    username: str = Field(min_length=3, max_length=30)
    nickname: str | None = Field(default=None, max_length=50)
    email: EmailStr | None = None
    password: str = Field(min_length=8, max_length=128)

    @field_validator("username")
    @classmethod
    def validate_username(cls, value: str) -> str:
        """限制后台创建的用户名格式。"""
        return validate_username_value(value)

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, value: str) -> str:
        """限制后台创建的密码强度。"""
        return validate_password_strength_value(value)


class AdminUserUpdateRequest(BaseModel):
    """管理员修改用户资料的参数，所有字段均可选，只更新提交的字段。"""

    model_config = ConfigDict(str_strip_whitespace=True)

    nickname: str | None = Field(default=None, min_length=1, max_length=50)
    email: EmailStr | None = None
    role_code: Literal["admin", "user"] | None = None
    is_active: bool | None = None


class AdminPasswordResetRequest(BaseModel):
    """管理员重置指定用户登录密码的参数。"""

    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def validate_new_password_strength(cls, value: str) -> str:
        """重置密码必须同时包含字母和数字。"""
        return validate_password_strength_value(value)


class GeetestValidateRequest(BaseModel):
    """极验 GT3 二次校验参数。"""

    model_config = ConfigDict(populate_by_name=True)

    challenge: str = Field(min_length=16, max_length=128)
    geetest_validate: str = Field(
        validation_alias="validate", min_length=1, max_length=256
    )
    seccode: str = Field(min_length=1, max_length=256)


class SendEmailCodeRequest(BaseModel):
    """发送登录、注册或绑定邮箱验证码。"""

    email: EmailStr
    purpose: Literal["login", "register", "bind"]
    geetest_challenge: str = Field(min_length=16, max_length=128)


class ProfileUpdateRequest(BaseModel):
    """个人资料修改参数。"""

    nickname: str = Field(min_length=1, max_length=50)


class EmailBindRequest(BaseModel):
    """当前用户绑定或更换邮箱。"""

    email: EmailStr
    email_code: str = Field(pattern=r"^\d{6}$")
    geetest_challenge: str = Field(min_length=16, max_length=128)


class PasswordUpdateRequest(BaseModel):
    """登录密码修改参数。"""

    current_password: str = Field(min_length=6, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def validate_new_password_strength(cls, value: str) -> str:
        if not any(char.isalpha() for char in value) or not any(
            char.isdigit() for char in value
        ):
            raise ValueError("新密码必须同时包含字母和数字")
        return value


class EmailSettingsRequest(BaseModel):
    """SMTP 发件人设置。"""

    host: str = Field(min_length=1, max_length=255)
    port: int = Field(ge=1, le=65535)
    username: str = Field(min_length=1, max_length=255)
    password: str = Field(default="", max_length=512)
    sender_name: str = Field(min_length=1, max_length=128)
    use_ssl: bool = True


class AppearanceSettingsRequest(BaseModel):
    """系统默认主题设置。"""

    color: Literal[
        "ocean", "emerald", "violet", "indigo", "amber",
        "sunset", "aurora", "rose", "ruby",
    ]
    font: Literal[
        "system", "yahei", "heiti", "songti", "kaiti",
        "fangsong", "xingkai", "rounded", "mono",
    ]
    effect: Literal["solid", "gradient"] = "solid"


class IntroductionSettingsRequest(BaseModel):
    """系统名称与说明设置。"""

    name: str = Field(min_length=1, max_length=64)
    description: str = Field(min_length=1, max_length=500)


class GithubSettingsRequest(BaseModel):
    """GitHub 仓库接口设置参数。"""

    model_config = ConfigDict(str_strip_whitespace=True)

    plugin_repo_token: str = Field(default="", max_length=512)


class PluginSyncSettingsRequest(BaseModel):
    """仓库插件自动同步设置参数。"""

    enabled: bool = True
    # 最短 5 分钟，避免配置成 0 后把 GitHub 配额瞬间打满。
    interval_seconds: int = Field(default=21600, ge=300, le=604800)
    batch: int = Field(default=20, ge=1, le=100)


class RegistrySettingsRequest(BaseModel):
    """插件库接入令牌设置参数。"""

    model_config = ConfigDict(str_strip_whitespace=True)

    # 允许留空：留空表示只有已登录账号能访问分发接口。
    token: str = Field(default="", max_length=128)


class RegistryTokenCreateRequest(BaseModel):
    """新建接入令牌参数。"""

    model_config = ConfigDict(str_strip_whitespace=True)

    # 用途标注，例如「NapCatQQ Service 生产」，方便区分是谁在用。
    name: str = Field(default="", max_length=100)
