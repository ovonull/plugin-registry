"""账号、认证与系统设置接口测试。"""

import hashlib
from datetime import timedelta
from pathlib import Path
import secrets

import httpx
from fastapi.testclient import TestClient

from app.application import create_app
from app.common.config import GEETEST_PRIVATE_KEY, Settings
from app.common.time_utils import beijing_now
from app.models.entities import EmailCode, GeetestChallenge
from app.services.email_service import EmailService


def build_settings(tmp_path: Path) -> Settings:
    """构造隔离测试数据库配置。"""
    return Settings(
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'test.db'}",
        admin_username="admin",
        admin_password="admin-password",
        database_retry_count=2,
        database_retry_interval=1,
        # 本机 SQLite 建库偶发超过默认的 10 秒，放宽超时避免测试出现假失败。
        database_connect_timeout=30,
        session_hours=2,
    )


def login(client: TestClient, username: str, password: str) -> str:
    """登录并返回 Bearer 令牌。"""
    challenge = seed_challenge(client)
    response = client.post(
        "/api/auth/login",
        json={
            "login_type": "username_password",
            "username": username,
            "password": password,
            "geetest_challenge": challenge,
        },
    )
    assert response.json()["success"] is True
    return response.json()["data"]["token"]


def seed_challenge(client: TestClient, consumed: bool = False) -> str:
    """直接写入已通过的 challenge，避免自动化测试访问极验上游。"""
    challenge = secrets.token_hex(16)

    async def seed() -> None:
        async with client.app.state.container.database.session_factory() as session:
            session.add(
                GeetestChallenge(
                    challenge=challenge,
                    is_verified=True,
                    verified_at=beijing_now(),
                    consumed_at=beijing_now() if consumed else None,
                    expires_at=beijing_now() + timedelta(minutes=5),
                )
            )
            await session.commit()

    client.portal.call(seed)
    return challenge


def register_user(
    client: TestClient,
    username: str,
    password: str,
    email: str,
    nickname: str,
) -> dict:
    """写入注册验证码后调用真实注册接口。"""
    challenge = secrets.token_hex(16)
    code = "123456"

    async def seed() -> None:
        async with client.app.state.container.database.session_factory() as session:
            session.add(
                EmailCode(
                    email=email,
                    purpose="register",
                    challenge=challenge,
                    code_hash=EmailService._code_hash(email, "register", code),
                    expires_at=beijing_now() + timedelta(minutes=10),
                )
            )
            await session.commit()

    client.portal.call(seed)
    return client.post(
        "/api/auth/register",
        json={
            "username": username,
            "nickname": nickname,
            "email": email,
            "password": password,
            "email_code": code,
            "geetest_challenge": challenge,
        },
    ).json()


def test_email_password_and_code_login(tmp_path: Path) -> None:
    """注册后支持邮箱密码和一次性邮箱验证码登录。"""
    with TestClient(create_app(build_settings(tmp_path))) as client:
        registered = register_user(
            client, "email_user", "email-pass1", "user@example.com", "邮箱用户"
        )
        assert registered["success"] is True

        password_challenge = seed_challenge(client)
        password_login = client.post(
            "/api/auth/login",
            json={
                "login_type": "email_password",
                "email": "user@example.com",
                "password": "email-pass1",
                "geetest_challenge": password_challenge,
            },
        ).json()
        assert password_login["success"] is True

        code_challenge = secrets.token_hex(16)
        code = "654321"

        async def seed_login_code() -> None:
            async with client.app.state.container.database.session_factory() as session:
                session.add(
                    EmailCode(
                        owner_id=registered["data"]["user"]["id"],
                        email="user@example.com",
                        purpose="login",
                        challenge=code_challenge,
                        code_hash=EmailService._code_hash(
                            "user@example.com", "login", code
                        ),
                        expires_at=beijing_now() + timedelta(minutes=10),
                    )
                )
                await session.commit()

        client.portal.call(seed_login_code)
        payload = {
            "login_type": "email_code",
            "email": "user@example.com",
            "email_code": code,
            "geetest_challenge": code_challenge,
        }
        first = client.post("/api/auth/login", json=payload).json()
        second = client.post("/api/auth/login", json=payload).json()
        assert first["success"] is True
        assert second["success"] is False
        assert second["code"] == 40051


def test_system_settings_admin_permission_and_mask(tmp_path: Path) -> None:
    """系统设置仅管理员可写，SMTP 密码返回时必须脱敏。"""
    with TestClient(create_app(build_settings(tmp_path))) as client:
        admin_headers = {
            "Authorization": f"Bearer {login(client, 'admin', 'admin-password')}"
        }
        saved = client.put(
            "/api/settings/email/save",
            headers=admin_headers,
            json={
                "host": "smtp.example.com",
                "port": 465,
                "username": "sender@example.com",
                "password": "smtp-secret",
                "sender_name": "PlugHub Test",
                "use_ssl": True,
            },
        ).json()
        assert saved["success"] is True
        assert saved["data"]["password"] == "******"
        loaded = client.get("/api/settings/email", headers=admin_headers).json()
        assert loaded["data"]["password"] == "******"

        user = register_user(
            client, "normal_user", "normal-pass1", "normal@example.com", "普通用户"
        )
        denied = client.get(
            "/api/settings/email",
            headers={"Authorization": f"Bearer {user['data']['token']}"},
        ).json()
        assert denied["success"] is False
        assert denied["code"] == 40310

        public = client.get("/api/settings/public").json()
        assert public["success"] is True
        assert set(public["data"]) == {"appearance", "introduction"}


def test_verified_email_code_registration_flow(
    tmp_path: Path, monkeypatch
) -> None:
    """极验结果只能发信一次，发送的验证码可完成真实注册流程。"""

    async def fake_send_smtp(
        _service: EmailService, _email: str, _code: str, _purpose: str
    ) -> None:
        return None

    monkeypatch.setattr(EmailService, "_send_smtp", fake_send_smtp)
    monkeypatch.setattr(
        "app.services.email_service.secrets.randbelow", lambda _upper: 123456
    )
    with TestClient(create_app(build_settings(tmp_path))) as client:
        challenge = seed_challenge(client)
        send_payload = {
            "email": "flow@example.com",
            "purpose": "register",
            "geetest_challenge": challenge,
        }
        sent = client.post("/api/auth/email-code", json=send_payload).json()
        reused = client.post("/api/auth/email-code", json=send_payload).json()
        assert sent["success"] is True
        assert reused["success"] is False
        assert reused["code"] == 40033

        registered = client.post(
            "/api/auth/register",
            json={
                "username": "flow_user",
                "email": "flow@example.com",
                "password": "flow-pass1",
                "email_code": "123456",
                "geetest_challenge": challenge,
            },
        ).json()
        assert registered["success"] is True
        assert registered["data"]["user"]["email_verified"] is True


def test_geetest_validate_accepts_sdk_challenge_without_register_row(
    tmp_path: Path,
) -> None:
    """二次校验以 GT3 SDK 返回值为准，不强制匹配初始化登记记录。"""

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"seccode": "validated"})

    with TestClient(create_app(build_settings(tmp_path))) as client:
        geetest = client.app.state.container.geetest_service
        client.portal.call(geetest.http_client.aclose)
        geetest.http_client = httpx.AsyncClient(
            transport=httpx.MockTransport(handler), timeout=2
        )
        challenge = secrets.token_hex(16)
        validate = hashlib.md5(
            (GEETEST_PRIVATE_KEY + "geetest" + challenge).encode("utf-8")
        ).hexdigest()
        payload = {
            "challenge": challenge,
            "validate": validate,
            "seccode": "sdk-seccode",
        }
        first = client.post("/api/geetest/validate", json=payload).json()
        second = client.post("/api/geetest/validate", json=payload).json()
        assert first["success"] is True
        assert second["success"] is False
        assert second["code"] == 40034
