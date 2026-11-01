"""插件审核流转与信任名单测试。"""

from pathlib import Path

from fastapi.testclient import TestClient

from app.application import create_app
from test_plugins import (
    VALID_MANIFEST,
    build_package,
    build_plugin_settings,
    submit_package,
)
from test_service import login, register_user


HIGH_RISK_MANIFEST: dict = {
    **VALID_MANIFEST,
    "id": "com.example.moderator",
    "name": "群管助手",
    "capabilities": ["msg.send", "group.kick"],
    "allowed_domains": [],
}


def _headers(token: str) -> dict[str, str]:
    """构造带令牌的请求头。"""
    return {"Authorization": f"Bearer {token}"}


def _submit_review_publish(
    client: TestClient,
    admin_token: str,
    submitter_token: str,
    manifest: dict,
    granted=None,
) -> dict:
    """普通作者提交插件包、管理员审核通过并上架，返回审核后的版本信息。

    提交必须走非信任名单账号，否则会命中「免审核直接上架」，走不到审核分支。
    """
    submitted = submit_package(client, submitter_token, build_package(manifest))
    assert submitted["success"] is True, submitted
    assert submitted["data"]["version"]["review_status"] == "pending", submitted
    approved = client.post(
        "/api/plugin_admin/versions/approve",
        headers=_headers(admin_token),
        json={
            "plugin_id": manifest["id"],
            "version": manifest["version"],
            "granted_capabilities": granted,
            "comment": "测试审核",
        },
    ).json()
    assert approved["success"] is True, approved
    published = client.post(
        "/api/plugin_admin/publish",
        headers=_headers(admin_token),
        json={"plugin_id": manifest["id"]},
    ).json()
    assert published["success"] is True, published
    return approved["data"]["version"]


def _register_author(client: TestClient) -> str:
    """注册一个不在信任名单内的普通作者，返回其登录令牌。"""
    register_user(
        client, "review_author", "author-pass1", "review@example.com", "审核作者"
    )
    return login(client, "review_author", "author-pass1")


def _user_id(client: TestClient, token: str, username: str) -> int:
    """按用户名查出用户编号。"""
    listed = client.get("/api/users", headers=_headers(token)).json()
    assert listed["success"] is True, listed
    return next(item["id"] for item in listed["data"]["items"] if item["username"] == username)


def test_review_approve_publish_flow(tmp_path: Path) -> None:
    """审核通过只批准非高风险能力，上架后插件对外可见。"""
    with TestClient(create_app(build_plugin_settings(tmp_path))) as client:
        token = login(client, "admin", "admin-password")
        headers = _headers(token)
        author_token = _register_author(client)
        version = _submit_review_publish(
            client, token, author_token, VALID_MANIFEST
        )
        # 清单声明 msg.send 与 http.outbound，其中 http.outbound 属高风险，默认不批准。
        assert version["granted_capabilities"] == ["msg.send"]
        assert version["is_current"] is True

        detail = client.get("/api/plugins/com.example.weather", headers=headers).json()
        assert detail["data"]["plugin"]["is_published"] is True
        assert detail["data"]["plugin"]["current_version"]["version"] == "1.0.0"

        logs = client.get("/api/plugin_admin/review-logs", headers=headers).json()
        actions = [item["action"] for item in logs["data"]["items"]]
        assert actions[:3] == ["publish", "approve", "submit"]
        assert "批准能力：msg.send；未批准：http.outbound" in logs["data"]["items"][1]["comment"]

        unpublished = client.post(
            "/api/plugin_admin/unpublish",
            headers=headers,
            json={"plugin_id": "com.example.weather"},
        ).json()
        assert unpublished["success"] is True
        after = client.get("/api/plugins/com.example.weather", headers=headers).json()
        assert after["data"]["plugin"]["is_published"] is False


def test_high_risk_capability_requires_explicit_selection(tmp_path: Path) -> None:
    """高风险能力默认不批准，管理员显式勾选后生效，未申请的能力不能批准。"""
    with TestClient(create_app(build_plugin_settings(tmp_path))) as client:
        token = login(client, "admin", "admin-password")
        headers = _headers(token)
        author_token = _register_author(client)
        first = _submit_review_publish(
            client, token, author_token, HIGH_RISK_MANIFEST
        )
        assert first["granted_capabilities"] == ["msg.send"]

        second_manifest = {**HIGH_RISK_MANIFEST, "version": "1.0.1"}
        submit_package(client, author_token, build_package(second_manifest))
        second = client.post(
            "/api/plugin_admin/versions/approve",
            headers=headers,
            json={
                "plugin_id": "com.example.moderator",
                "version": "1.0.1",
                "granted_capabilities": ["msg.send", "group.kick"],
            },
        ).json()
        assert second["success"] is True, second
        assert second["data"]["version"]["granted_capabilities"] == [
            "msg.send",
            "group.kick",
        ]
        # 已上架插件换版本需要显式上架，未上架时当前生效版本保持不变。
        assert second["data"]["version"]["is_current"] is False

        third_manifest = {**HIGH_RISK_MANIFEST, "version": "1.0.2"}
        submit_package(client, author_token, build_package(third_manifest))
        illegal = client.post(
            "/api/plugin_admin/versions/approve",
            headers=headers,
            json={
                "plugin_id": "com.example.moderator",
                "version": "1.0.2",
                "granted_capabilities": ["group.mute"],
            },
        ).json()
        assert illegal["success"] is False
        assert illegal["code"] == 40091

        switched = client.post(
            "/api/plugin_admin/publish",
            headers=headers,
            json={"plugin_id": "com.example.moderator", "version": "1.0.1"},
        ).json()
        assert switched["success"] is True
        detail = client.get("/api/plugins/com.example.moderator", headers=headers).json()
        assert detail["data"]["plugin"]["current_version"]["version"] == "1.0.1"


def test_reject_requires_reason_and_can_be_reapproved(tmp_path: Path) -> None:
    """驳回必须填写原因，驳回后仍可重新审核通过。"""
    with TestClient(create_app(build_plugin_settings(tmp_path))) as client:
        token = login(client, "admin", "admin-password")
        headers = _headers(token)
        submitted = submit_package(client, token, build_package(VALID_MANIFEST))
        assert submitted["success"] is True

        missing = client.post(
            "/api/plugin_admin/versions/reject",
            headers=headers,
            json={
                "plugin_id": "com.example.weather",
                "version": "1.0.0",
                "comment": "",
            },
        ).json()
        assert missing["success"] is False
        assert missing["code"] == 40002

        rejected = client.post(
            "/api/plugin_admin/versions/reject",
            headers=headers,
            json={
                "plugin_id": "com.example.weather",
                "version": "1.0.0",
                "comment": "请补充出网域名说明",
            },
        ).json()
        assert rejected["success"] is True, rejected
        assert rejected["data"]["version"]["review_status"] == "rejected"
        assert rejected["data"]["version"]["granted_capabilities"] == []

        again = client.post(
            "/api/plugin_admin/versions/reject",
            headers=headers,
            json={
                "plugin_id": "com.example.weather",
                "version": "1.0.0",
                "comment": "重复驳回",
            },
        ).json()
        assert again["success"] is False
        assert again["code"] == 40121

        approved = client.post(
            "/api/plugin_admin/versions/approve",
            headers=headers,
            json={"plugin_id": "com.example.weather", "version": "1.0.0"},
        ).json()
        assert approved["success"] is True
        assert approved["data"]["version"]["review_status"] == "approved"

        unknown = client.post(
            "/api/plugin_admin/versions/approve",
            headers=headers,
            json={"plugin_id": "com.example.weather", "version": "9.9.9"},
        ).json()
        assert unknown["success"] is False
        assert unknown["code"] == 40482


def test_review_and_trust_endpoints_require_admin(tmp_path: Path) -> None:
    """非管理员不能进入审核台与信任名单。"""
    with TestClient(create_app(build_plugin_settings(tmp_path))) as client:
        register_user(client, "plain_user", "plain-pass1", "plain@example.com", "普通用户")
        token = login(client, "plain_user", "plain-pass1")
        headers = _headers(token)
        for path in ("/api/plugin_admin/versions", "/api/plugin_admin/review-logs", "/api/plugin_admin/trusted-authors"):
            denied = client.get(path, headers=headers).json()
            assert denied["success"] is False
            assert denied["code"] == 40384
        denied = client.post(
            "/api/plugin_admin/publish",
            headers=headers,
            json={"plugin_id": "com.example.weather"},
        ).json()
        assert denied["code"] == 40384


def test_trust_grant_skips_review_and_revoke_restores_queue(tmp_path: Path) -> None:
    """信任名单只决定是否免审：授权后提交直接上架，撤销后回到待审核队列。"""
    with TestClient(create_app(build_plugin_settings(tmp_path))) as client:
        admin_token = login(client, "admin", "admin-password")
        admin_headers = _headers(admin_token)
        register_user(client, "author_one", "author-pass1", "author@example.com", "插件作者")
        user_token = login(client, "author_one", "author-pass1")

        # 未授权：能提交，但版本停在待审核、不对外上架。
        pending = submit_package(client, user_token, build_package(VALID_MANIFEST))
        assert pending["success"] is True, pending
        assert pending["data"]["version"]["review_status"] == "pending"
        assert pending["data"]["version"]["granted_capabilities"] == []
        assert pending["data"]["plugin"]["is_published"] is False

        author_id = _user_id(client, admin_token, "author_one")
        granted = client.post(
            "/api/plugin_admin/trusted-authors",
            headers=admin_headers,
            json={"user_id": author_id, "reason": "完成实名与代码规范确认"},
        ).json()
        assert granted["success"] is True, granted
        assert granted["data"]["is_active"] is True

        # 授权后换个版本号提交，直接免审核通过并上架。
        auto = submit_package(
            client,
            user_token,
            build_package({**VALID_MANIFEST, "version": "1.0.1"}),
        )
        assert auto["success"] is True, auto
        assert auto["data"]["version"]["review_status"] == "approved"
        assert auto["data"]["plugin"]["is_published"] is True

        duplicated = client.post(
            "/api/plugin_admin/trusted-authors",
            headers=admin_headers,
            json={"user_id": author_id, "reason": "重复授权"},
        ).json()
        assert duplicated["success"] is False
        assert duplicated["code"] == 40123

        admin_id = _user_id(client, admin_token, "admin")
        admin_denied = client.post(
            "/api/plugin_admin/trusted-authors",
            headers=admin_headers,
            json={"user_id": admin_id, "reason": "管理员无需授权"},
        ).json()
        assert admin_denied["code"] == 40123

        revoked = client.post(
            f"/api/plugin_admin/trusted-authors/{granted['data']['id']}/revoke",
            headers=admin_headers,
        ).json()
        assert revoked["success"] is True
        # 撤销后仍可提交，但重新进入待审核。
        queued = submit_package(
            client,
            user_token,
            build_package({**VALID_MANIFEST, "version": "1.1.0"}),
        )
        assert queued["success"] is True, queued
        assert queued["data"]["version"]["review_status"] == "pending"
        assert queued["data"]["version"]["granted_capabilities"] == []

        listed = client.get("/api/plugin_admin/trusted-authors", headers=admin_headers).json()
        assert listed["data"]["total"] == 1
        assert listed["data"]["items"][0]["is_active"] is False
        assert listed["data"]["items"][0]["username"] == "author_one"


def test_review_versions_collapse_to_latest_and_filter_by_name(tmp_path: Path) -> None:
    """同一插件只占一行审核条目，且筛选支持插件名称与标识片段。"""
    with TestClient(create_app(build_plugin_settings(tmp_path))) as client:
        token = login(client, "admin", "admin-password")
        headers = _headers(token)

        # 同一插件先后提交两个版本，审核台只应保留最新那条。
        first = submit_package(client, token, build_package(VALID_MANIFEST))
        assert first["success"] is True, first
        second_manifest = {**VALID_MANIFEST, "version": "1.1.0"}
        second = submit_package(client, token, build_package(second_manifest))
        assert second["success"] is True, second

        listed = client.get("/api/plugin_admin/versions", headers=headers).json()
        assert listed["success"] is True, listed
        assert listed["data"]["total"] == 1, listed["data"]["items"]
        assert listed["data"]["items"][0]["version"] == "1.1.0"

        # 名称片段、标识片段、关键词都能筛到同一个插件。
        for query in (
            {"plugin_id": "天气"},
            {"plugin_id": "weather"},
            {"keyword": "天气"},
            {"keyword": "1.1.0"},
        ):
            hit = client.get(
                "/api/plugin_admin/versions", headers=headers, params=query
            ).json()
            assert hit["data"]["total"] == 1, (query, hit["data"]["items"])

        # 不相关的关键字不应命中任何条目。
        miss = client.get(
            "/api/plugin_admin/versions", headers=headers, params={"keyword": "不存在的插件"}
        ).json()
        assert miss["data"]["total"] == 0

        # 审核流水同样支持按名称筛选，并返回插件名称而不是标识。
        log = client.get(
            "/api/plugin_admin/review-logs",
            headers=headers,
            params={"plugin_id": "天气"},
        ).json()
        assert log["data"]["total"] >= 1, log["data"]
        assert log["data"]["items"][0]["plugin_name"] == "天气查询"
