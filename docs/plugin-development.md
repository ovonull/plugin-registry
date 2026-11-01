<!--
本文件同步自 NapCatQQ Service 仓库的 docs/plugin-development.md（私有仓库），
放在这里是为了让插件作者与 AI 都能通过公开链接读到这份规范。

同步时做了两处调整：
1. license 长度上限按实际校验改为 50（原文写 100，是文档笔误）；
2. 文首补充本段归属说明，正文其余内容保持原样。

两份规范出现差异时：清单字段以本插件库的校验规则为准（见 /develop 页面），
插件运行期 API 以 NapCatQQ Service 的源码为准。
-->

> **文档归属**：这份《NapCatQQ Service 插件开发说明》讲的是插件在宿主侧怎么跑
> （SDK、事件、能力闸门、AI 工具），清单字段以本插件库 `/develop` 页面的校验规则为准。
> 文中的 `backend/app/services/...` 路径指 NapCatQQ Service 仓库，不是本仓库。

# NapCatQQ Service 插件开发说明

面向要写 NapCat 生态插件的开发者。从零写一个能装、能上架、能用的插件，完整流程在这份文档里。

本文档基于 `feature` 分支的源码整理，对应的关键实现：

| 模块 | 位置 | 作用 |
| --- | --- | --- |
| 清单校验 | `backend/app/services/plugin_manifest.py` | 决定 manifest 能不能过 |
| 能力目录 | `backend/app/services/plugin_capability.py` | 插件能申请什么 |
| 插件 SDK | `backend/app/services/plugin_sdk.py` | 插件侧唯一入口 |
| 能力闸门 | `backend/app/services/plugin_gate_runtime.py` | 运行期放行与拒绝 |
| 加载器 | `backend/app/services/plugin_runner_main.py` | 插件代码怎么被跑起来 |
| 事件钩子 | `backend/app/services/plugin_hooks.py` | 消息怎么进到插件 |
| 配置服务 | `backend/app/services/plugin_config_service.py` | 面板配置怎么存 |
| 工具登记表 | `backend/app/services/agent_tool_registry.py` | 内置/插件 AI 工具统一清单与授权 |
| 协议帧 | `backend/app/services/plugin_protocol.py` | `tool_call` / `tool_result` 两帧 |
| 分发平台 | `ovonull/plugin-registry`（PlugHub） | 提交、审核、上架 |

---

## 目录

1. [整体架构](#一整体架构)
2. [五分钟跑通一个插件](#二五分钟跑通一个插件)
3. [manifest.json 完整规格](#三manifestjson-完整规格)
4. [能力体系](#四能力体系)
5. [SDK 完整接口](#五sdk-完整接口)
6. [AI 工具（模型可调用）](#六ai-工具模型可调用)
7. [事件模型](#七事件模型)
8. [与 AI 回复的避让](#八与-ai-回复的避让)
9. [配置项与面板](#九配置项与面板)
10. [持久化与定时任务](#十持久化与定时任务)
11. [发布与上架](#十一发布与上架)
12. [调试与排障](#十二调试与排障)
13. [常见坑](#十三常见坑)

---

## 一、整体架构

### 1.1 两个系统各管一段

```text
插件库 PlugHub（ovonull/plugin-registry）   ← 你在这里提交、审核、上架
        │  索引 index.json + 插件包 zip
        ▼
NapCatQQ Service（本机）                     ← 你的用户在这里安装、配置、运行
```

**插件库不运行机器人、不执行插件代码**，只做收录、审核、版本分发。本机不接收上传，插件包统一从插件库索引拉取。

未配置插件库时，本机退回「本机已上架插件」的旧行为，只适合单机调试。

### 1.2 插件是怎么被跑起来的

插件**不是**跑在宿主主进程里，而是**每个机器人一个独立子进程**：

```text
宿主主进程
  │  OneBot 事件（message / notice / request / schedule）
  ▼
PluginHooks.dispatch_event
  │  按机器人查启用中的安装记录
  ▼
PluginRuntime → PluginRunner
  │  以子进程方式拉起：python -m app.services.plugin_runner_main
  │  cwd = 后端根目录，PYTHONPATH 含后端根目录
  ▼
子进程内：importlib 加载 entry 文件 → 执行模块级代码 → 装饰器登记处理函数
  │
  │  插件调 host.xxx() → 转成 JSON 报文 → 写进 stdout 管道
  ▼
主进程 PluginGateRuntime 校验能力 → 放行或拒绝 → 结果回传子进程
```

这套设计带来三个直接后果，插件作者必须知道：

1. **插件跑在自己的进程里**，崩了只影响自己，宿主会重启子进程。
2. **事件处理超时 10 秒**（`PLUGIN_EVENT_TIMEOUT`），超时直接杀子进程重建 —— 慢操作必须放后台。
3. **所有对外动作都要过能力闸门**，绕过 `host` 直接调 OneBot 不会被放行，也不留审计记录。

### 1.3 插件能碰什么、不能碰什么

| | 能 | 不能 |
| --- | --- | --- |
| 消息 | 通过 `host.send_*` 发 | 直接调 OneBot |
| 出网 | 通过 `host.http_request`，域名受白名单约束 | 自己起 socket |
| 数据库 | 无 | 任何直连 |
| 凭据 | 插件自己的 `storage.json` | 读宿主数据库、读 `.env` |

插件**不持有任何凭据**：令牌与数据库连接始终留在主进程，插件只能通过动作请求间接使用。

---

## 二、五分钟跑通一个插件

### 2.1 建目录

```text
my-plugin/
├── manifest.json      # 必需，清单
├── plugin.py          # 入口
└── helpers/           # 可选，你的其它模块
    └── __init__.py
```

**根目录必须有 `manifest.json`**。子目录会作为包被 `sys.path` 插入，插件内部可以直接 `from helpers import xxx` 导入。

### 2.2 写 manifest.json

最小可用版本：

```json
{
  "manifest_version": 1,
  "id": "com.example.hello",
  "name": "打个招呼",
  "version": "1.0.0",
  "description": "在群里发「你好」时回一句问候，用来验证插件链路通不通。",
  "author": { "name": "你的名字" },
  "license": "MIT",
  "entry": "plugin.py",
  "capabilities": ["msg.send"]
}
```

注意 `id` **必须包含点或连字符**（`com.example.hello` 可以，`myplugin` 不行），且**入库后不可修改**。

### 2.3 写 plugin.py

```python
"""打个招呼插件。"""

from __future__ import annotations

from app.services.plugin_sdk import on_message


@on_message
async def handle(event: dict, host) -> None:
    if event.get("post_type") != "message":
        return
    if str(event.get("user_id")) == str(event.get("self_id")):
        return          # 别回自己发的消息

    text = str(event.get("message") or "")
    if "你好" not in text:
        return

    await host.send_group_msg(event.get("group_id"), "你好呀！")
```

### 2.4 本地装上去

最省事的办法是打包成 zip，在插件库提交；单机调试可以直接把目录塞进本机：

```bash
# 后端容器内
cd /app/data/plugins/packages/com.example.hello/1.0.0/manual/
# 把 manifest.json 与 plugin.py 放进来
```

但更正规的做法是走插件库（见[第十一节](#十一发布与上架)）。

调试期想快速迭代，推荐**直接在插件目录里改文件 + 重启宿主**：

```bash
# 插件目录（已装好的）
vim plugin.py
# 重启后端容器，宿主会重新加载插件
docker compose restart backend
```

---

## 三、manifest.json 完整规格

### 3.1 字段总表

| 字段 | 必填 | 类型 | 约束 |
| --- | --- | --- | --- |
| `manifest_version` | ✅ | int | 固定为 `1` |
| `id` | ✅ | string | `^[a-z0-9][a-z0-9._-]{2,99}$`，**必须含 `.` 或 `-`**，入库后不可改 |
| `name` | ✅ | string | ≤ 100 字符 |
| `version` | ✅ | string | 严格 `x.y.z` 三段式 |
| `description` | ✅ | string | ≤ 2000 字符，**首行会被截为列表页简介**（≤ 255） |
| `author` | ✅ | object | 只能有 `name`（必填，≤ 100）与 `url`（可选，http/https） |
| `license` | ✅ | string | ≤ 50 字符 |
| `entry` | ✅ | string | 包内相对 `.py` 路径，禁止绝对路径与 `..` |
| `capabilities` | ✅ | array | 非空，全部在能力白名单内，不重复 |
| `homepage` | ➖ | string | http/https，≤ 500 |
| `icon` | ➖ | string | 包内相对路径，`png/jpg/jpeg/svg/webp` |
| `allowed_domains` | ➖ | array | 裸域名或 `*.` 通配，**≤ 20 条** |
| `min_host_version` | ➖ | string | 三段式 |
| `max_host_version` | ➖ | string | 三段式 |
| `dependencies` | ➖ | array | 包名 + 版本约束，≤ 30 条 |
| `config_schema` | ➖ | array | 配置项定义，≤ 50 条 |
| `ai_tools` | ➖ | array | AI 工具声明，**≤ 20 个**，详见[第六节](#六ai-工具模型可调用) |

**校验是严格模式**：出现任何未知字段一律拒收。清单里不要写注释、不要加自定义字段。

### 3.2 完整示例

```json
{
  "manifest_version": 1,
  "id": "com.example.weather",
  "name": "天气查询",
  "version": "1.2.0",
  "description": "查询城市天气并发送到群聊。\n\n用法：发送「天气 北京」即可。",
  "author": { "name": "作者名", "url": "https://example.com" },
  "license": "MIT",
  "homepage": "https://example.com/weather",
  "entry": "plugin.py",
  "icon": "icon.png",
  "capabilities": ["msg.send", "http.outbound", "plugin.storage"],
  "allowed_domains": ["api.weather.com"],
  "min_host_version": "1.0.0",
  "dependencies": ["httpx>=0.27"],
  "config_schema": [
    {
      "key": "city",
      "label": "默认城市",
      "type": "text",
      "required": true,
      "sensitive": false
    },
    {
      "key": "api_key",
      "label": "API Key",
      "type": "password",
      "required": false,
      "sensitive": true
    }
  ]
}
```

### 3.3 description 的用法

`description` 有两处作用：

- **详情页显示全文**（`\n` 会渲染成换行）；
- **列表页摘要**取它的**第一行**，截 255 字符。

所以第一行要写成「一句话说清这个插件干什么」，后面再分段写用法：

```text
群里贴抖音链接就解析出视频并发回群里。
支持抖音、B站、小红书等平台。

用法：
1. 默认「粘贴链接即解析」，不需要 @ 机器人；
2. 也可以改成「仅指令触发」…
```

### 3.4 config_schema 的字段

只允许 6 个字段，多一个就拒收：

| 字段 | 说明 |
| --- | --- |
| `key` | 必填，`^[a-z][a-z0-9_]{0,49}$`，小写字母开头 |
| `label` | 必填，面板上显示的标题，≤ 100 字符 |
| `type` | `text` / `password` / `number` / `switch` / `select` |
| `required` | 必填项不能为空才让保存 |
| `sensitive` | 敏感项加密保存、面板上以密码框显示、**不回显** |
| `options` | `select` 专用，候选值列表 |

**没有**多行文本、字段说明、分组、默认值这些字段 —— 面板是通用扁平表单，渲染逻辑见 `frontend/src/pages/PluginInstalledPage.vue` 里的 `config_schema` 渲染段。

---

## 四、能力体系

### 4.1 完整能力清单

插件能申请什么由系统白名单决定，**不存在「可调任意动作」的万能能力**。

| 风险 | 能力码 | 名称 | 用途 |
| --- | --- | --- | --- |
| 低 | `plugin.storage` | 插件数据目录 | 读写自己的 `data/plugins/users/{owner_id}/bots/{bot_qq}/{id}/storage.json` |
| 低 | `cache.kv` | 键值缓存 | 按用户、机器人和插件隔离的进程内键值缓存 |
| 低 | `bot.info` | 机器人自身信息 | 登录信息、运行状态、版本 |
| 中 | `bot.admin.read` | 读取机器人管理员 | 仅返回当前机器人在系统中配置的管理员 QQ |
| 低 | `group.info` | 读取群信息 | 群资料、群列表、成员列表 |
| 中 | `friend.info` | 读取好友信息 | 好友列表、陌生人资料 |
| 中 | `msg.send` | 发送消息 | 私聊、群消息、合并转发 |
| 中 | `msg.recall` | 撤回消息 | 撤回自己发的消息 |
| 中 | `msg.history` | 读取历史消息 | 读取会话历史 |
| 中 | `msg.media` | 消息媒体处理 | 获取下载图片、语音、文件 |
| 中 | `media.share` | 发布本地文件 | 把本地文件换成临时下载链接，用于发送文件/视频 |
| 中 | `llm.generate` | 调用机器人 AI | 用机器人当前 AI 配置生成文本 |
| 中 | `scheduler.register` | 注册定时任务 | 登记周期任务，宿主统一调度 |
| 高 | `group.mute` | 群成员禁言 | 禁言成员、全员禁言 |
| 高 | `group.kick` | 踢出群成员 | 移出群聊 |
| 高 | `group.settings` | 修改群设置 | 群名、成员名片、公告、退群 |
| 高 | `friend.handle` | 好友与加群请求处理 | 通过或拒绝请求 |
| 高 | `http.outbound` | 访问外网 | 主动发起外部 HTTP 请求 |

### 4.2 审核与授权

- 清单里 `capabilities` 是**申请值**；
- 管理员审核时勾选的是**已批准能力**；
- **高风险能力必须由管理员显式勾选**才写入「已批准能力」；
- 索引 `index.json` 下发的是**已批准能力**，不是申请值 —— 下游按这个字段授权。

插件运行时能用的能力 = 本次安装记录里「已批准能力」∩ 管理员给这个账号批准的。**安装时还能再收窄**，但不能超出。

### 4.3 出网域名白名单

声明 `http.outbound` 就**必须**同时给 `allowed_domains`，否则清单直接拒收；反过来不声明该能力时也不允许填白名单。

| 规则 | 说明 |
| --- | --- |
| 格式 | 裸域名或 `*.` 通配前缀，**不带协议、端口、路径** |
| 数量 | **最多 20 条** |
| 匹配 | 完全相等，或通配前缀匹配（`*.a.com` 匹配 `x.a.com`，**不匹配 `a.com` 本身**） |

```json
"allowed_domains": ["api.github.com", "*.githubusercontent.com"]
```

**只有 `host.http_request` 的目标域名需要进白名单**：

- 图片、视频的 CDN 域名 —— 由 NapCat 自己去拉，不占名额；
- `Referer` 头里的域名 —— 不算出网，不需要。

> 域名不够用时的压缩办法：通配合并（`*.kuaishou.com` 一条顶四个）、删掉「只拼地址不请求」的图片域名。

---

## 五、SDK 完整接口

插件侧唯一入口是 `app.services.plugin_sdk`。

### 5.1 导入

```python
from app.services.plugin_sdk import (
    PluginCallError,
    on_message,
    on_notice,
    on_request,
    on_event,
    on_schedule,
    on_tool,
)
```

### 5.2 事件装饰器

| 装饰器 | 触发时机 |
| --- | --- |
| `@on_message` | 收到消息 |
| `@on_notice` | 收到通知 |
| `@on_request` | 收到请求 |
| `@on_event` | 其它 OneBot 事件 |
| `@on_schedule("名字")` | 定时任务到点 |
| `@on_tool("名字")` | 模型调用 AI 工具（见[第六节](#六ai-工具模型可调用)） |

处理函数签名统一是 `async def handler(event, host)`。**第二个参数 `host` 是绑定到本插件的视图**，比模块级 `host` 更安全（模块级 `host` 每次事件都会切换上下文）。

`@on_schedule` 的名字必须与 `host.schedule()` 登记的名字一致，否则收不到。

### 5.3 PluginHost 全部方法

```python
class PluginHost:
    plugin_id: str          # 本插件标识
    bot_qq: str             # 当前机器人
    config: dict            # 本次安装的配置（敏感项已解密）
    granted: list[str]      # 本次生效的能力码
    domains: list[str]      # 出网域名白名单

    def has(self, capability: str) -> bool: ...
    def log(self, message: Any, level: str = "info") -> None: ...

    async def action(self, name, params=None, *, timeout=30.0, **kwargs) -> dict: ...
    async def send_group_msg(self, group_id, message, auto_escape=False) -> dict: ...
    async def send_private_msg(self, user_id, message, auto_escape=False) -> dict: ...
    async def delete_msg(self, message_id) -> dict: ...
    async def http_request(self, method, url, *, headers=None, json_body=None,
                           query=None, timeout=10.0, max_chars=None) -> dict: ...
    async def llm_generate(self, prompt, system="") -> str: ...
    async def share_file(self, path: str, name: str = "") -> dict: ...
    async def get_bot_admin_qq(self) -> str: ...
    async def claim_message(self) -> bool: ...
    async def schedule(self, event, interval_seconds=0, payload=None) -> None: ...
    async def storage_read(self) -> Any: ...
    async def storage_write(self, data: Any) -> None: ...
    async def cache_get(self, key) -> Any: ...
    async def cache_set(self, key, value, ttl=300) -> None: ...
    async def cache_delete(self, key) -> None: ...
```

### 5.4 几个关键细节

**`host.action()` 是透传口**。`send_group_msg` 这些便利方法内部都走它。调用任意 OneBot 动作时，主进程按**动作名反查所需能力**，没批就抛 `PluginCallError`。

**发文件要先 `share_file`**。消息段的 `file` 若是本地路径，只有接入端和本服务在同一台机器上才读得到；跨机、容器部署时路径根本不存在。`share_file()` 把文件发布进媒体仓，返回带不透明 token 的链接，接入端按链接回源取文件：

```python
share = await host.share_file("/tmp/clip.mp4")
await host.send_group_msg(group_id, [
    {"type": "video", "data": {"file": share["url"]}}
])
```

只允许发布临时目录、插件数据目录和 `data/` 下的文件；其它路径会被拒（插件与宿主同权限，放开任意路径等于给了「把配置文件发布成公网链接」的出口）。链接主机部分取「系统设置 → 媒体与文件」的回源基址，留空时按接入端连进来的地址推断；两者都拿不到时报错而不是发死链。视频段请单独发一条消息，和 `text` 段混在一起部分 NapCat 版本会丢文本。

**`http_request` 的参数**：

| 参数 | 说明 |
| --- | --- |
| `method` | `GET` / `POST` … |
| `url` | 完整地址，域名必须在白名单内 |
| `headers` | 请求头 |
| `json_body` | JSON 请求体 |
| `query` | 查询参数 |
| `timeout` | 超时秒数，**主进程上限 30 秒** |
| `max_chars` | 期望拿到的响应字符数，默认 20000，最大 200000 |

**返回值**是 `{"status": int, "headers": dict, "text": str, "json": Any}`。取 JSON 用 `result.get("json")`，取不到再退回解析 `text`。

**出网客户端不自动跟随跳转**。短链要自己逐跳跟：

```python
result = await host.http_request("GET", url, headers=headers, timeout=8.0)
if result.get("status") in (301, 302, 303, 307, 308):
    target = (result.get("headers") or {}).get("location") or ""
```

**`llm_generate` 会消耗机器人账号的模型额度**，单次生成最长等待 100 秒，且可能耗时较长 —— 必须放 `asyncio.create_task`。

### 5.5 PluginCallError

所有被拒绝或失败的动作都抛这个异常。**捕获它降级，不要让它冒到事件处理外面**：

```python
try:
    await host.send_group_msg(gid, text)
except PluginCallError as error:
    host.log(f"发送失败：{error}", "warning")
```

---

## 六、AI 工具（模型可调用）

插件除了被动响应事件，还可以把能力**暴露成 AI 可调用的工具**：机器人的大模型在对话中会自己决定「该查一下天气」，然后直接调用你注册的工具、把结果作为回复依据。

### 6.1 两步声明：清单 + 注册

**第 1 步：在 `manifest.json` 里声明 `ai_tools`** —— 这一步决定「模型能看到什么」：

```json
{
  "id": "com.example.weather",
  "name": "天气查询",
  "entry": "plugin.py",
  "capabilities": ["msg.send", "http.outbound"],
  "allowed_domains": ["api.weather.com"],
  "ai_tools": [
    {
      "name": "weather_query",
      "description": "查询城市实时天气，参数 city 是城市名。用户问天气时才调用。",
      "parameters": {
        "type": "object",
        "properties": {
          "city": { "type": "string", "description": "城市名，如「北京」" }
        },
        "required": ["city"]
      },
      "timeout": 15,
      "result_limit": 3000
    }
  ]
}
```

**第 2 步：在插件代码里 `@on_tool` 注册同名处理函数** —— 这一步决定「模型调了之后能不能执行」：

```python
from app.services.plugin_sdk import on_tool

@on_tool("weather_query")
async def weather_query(arguments: dict, host) -> str:
    city = str(arguments.get("city") or "")
    result = await host.http_request(
        "GET", f"https://api.weather.com/weather?city={city}", timeout=8.0
    )
    # 返回值会原样交给模型，尽量用文本或 JSON，别返回不可序列化的对象
    return result.get("text", "")
```

三个要点：

1. **`manifest` 里的 `name` 必须和 `@on_tool("名字")` 完全一致**（插件内部不用加前缀）。
2. **处理函数签名固定是 `async def handler(arguments: dict, host)`**——第二个参数是本插件的 host 视图，用法和事件回调里的 host 一样。
3. **返回值、抛出的异常都会被送回对话循环**：模型看到返回值会接着往下思考；抛异常时这一轮工具调用记失败，模型自己兜底，**不会中断对话**。

### 6.2 ai_tools 字段规格

| 字段 | 必填 | 类型 | 约束 |
| --- | --- | --- | --- |
| `name` | ✅ | string | `^[a-z][a-z0-9_]{0,47}$`：小写字母开头，小写字母/数字/下划线，≤ 48 字符 |
| `description` | ✅ | string | ≤ 400 字符，**写清楚什么时候该用**，模型靠它决定调不调 |
| `parameters` | ➖ | object | 必须 `{"type": "object", ...}`（JSON Schema）；缺省为空对象 |
| `timeout` | ➖ | number | 单次执行上限 1~120 秒，默认 20 秒 |
| `result_limit` | ➖ | int | 返回值裁剪上限 200~8000 字符，默认 3000 |

- 清单里**不允许出现其它未知字段**，多一个就拒收；
- `name` 不许重复；
- 宿主会给你的工具名加 `plugin__<插件id>__` 前缀（防和内置工具重名），**模型看到的名字**是 `plugin__com_example_weather__weather_query` 这种带前缀的完整名。你写代码时不用管前缀，`@on_tool` 里用原始名注册即可。

### 6.3 钩子的位置

勾选了「插件工具」能力码（`plugin.tool`）的机器人，才会把插件工具装进模型可见清单；没勾的机器人看不到、也调不到。工具清单**随插件启停实时变化**，停用/卸载插件的瞬间模型就调不到了。

### 6.4 ⚠️ 只声明不实现会怎样

`ai_tools` 声明和 `@on_tool` 注册是**分开的两件事**——宿主进程不加载插件代码，没法静态检查你「声明了但没写实现」。如果你只写声明、忘写 `@on_tool`，**不会崩，但每次模型调用都会落空**：

```text
模型看到清单里有 plugin__com_example_weather__weather_query
  → 决定调用它
  → 宿主转发给插件子进程
  → 子进程找不到对应的 @on_tool 处理函数
  → 立刻回执失败："插件没有注册工具：plugin__com_example_weather__weather_query"
  → 模型收到失败，自己兜底（道歉、换个工具、或换个说法回答）
```

后果只是**白烧一次模型工具调用**（模型先调、收到失败、再重新组织语言），对话不中断、插件不崩、回复照常发出。所以**写 `ai_tools` 时必须同步写 `@on_tool`**，两者不一致等于给模型提供了一批必失败的空操作。

---

## 七、事件模型

### 7.1 会进来的事件

宿主只分发四种 `post_type`：`message`、`notice`、`request`、`schedule`。

事件体是标准 OneBot 事件，额外带两个字段：

| 字段 | 说明 |
| --- | --- |
| `_bot_qq` | 触发该事件的机器人 |
| `_plugin_schedule` | 定时任务名（非定时事件没有） |

`message` 事件的常用字段：`message_type`（`group` / `private`）、`group_id`、`user_id`、`self_id`、`message`、`raw_message`、`message_id`。

**`message` 可能是字符串，也可能是消息段数组**：

```python
def message_text(event: dict) -> str:
    message = event.get("message")
    if isinstance(message, str):
        return message
    if isinstance(message, list):
        return "".join(
            str(seg.get("data", {}).get("text", ""))
            for seg in message
            if isinstance(seg, dict) and seg.get("type") == "text"
        )
    return str(event.get("raw_message") or "")
```

### 7.2 必须自己过滤的三件事

1. **自己发的消息** —— `str(event.get("user_id")) == str(event.get("self_id"))` 要 return，否则会自己回自己。
2. **非目标事件类型** —— `event.get("post_type") != "message"` 要 return，装饰器注册的是一类事件，不代表只收消息。
3. **生效范围** —— 插件可配置「仅群聊 / 仅私聊」，要在入口判断。

### 7.3 事件处理超时 10 秒

**这是最容易踩的坑。** 宿主对单次事件处理有 10 秒上限（`PLUGIN_EVENT_TIMEOUT`），超时**直接杀掉子进程并重建**。

解析抖音链接要 2-4 秒、调用 AI 要十几秒 —— 都在边缘。所以：

```python
import asyncio

_background_tasks: set[asyncio.Task] = set()

@on_message
async def handle(event, host):
    if not looks_like_target(event):
        return
    # 慢活丢后台，事件立刻结束
    task = asyncio.create_task(_do_work(event, host))
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)
```

**持有 task 引用**（`_background_tasks`）避免被 GC 回收掉。

---

## 八、与 AI 回复的避让

插件和 AI 回复是**两条并行链路**，同一条消息进来会同时触发。宿主提供了两层避让。

### 8.1 第一层：主动抢占（推荐）

```python
@on_message
async def handle(event, host):
    if not looks_like_target(event):
        return
    if not await host.claim_message():   # 抢占，解析之前就声明
        return                           # 已被别的插件接管
    # 解析并发送……（真正的解析逻辑写在这里）
    await host.send_group_msg(event.get("group_id"), "解析结果")
```

**这是抢占，不是标记**：一条消息只归一个插件。先声明成功的拿到处理权，后来的返回 `False` 并**应该直接退出**，否则两个插件各回一遍。

**必须放在解析之前**。插件解析抖音链接要 2-4 秒，比 AI 的意图判断还慢；等消息发出去再让位就来不及了。

声明按「机器人 + 消息 ID」精确生效，同一会话里的其它消息照常走 AI，**60 秒后自动失效**。

### 8.2 第二层：会话级兜底

插件已经向某个会话发过消息后，AI 在 60 秒内不再对该会话回复。这一层用于兜住**没调用 `claim_message()`** 的插件。

两层都由 `PLUGIN_AI_YIELD` 统一控制，默认 `true`。

### 8.3 抢占的实现

见 `backend/app/services/plugin_reply_claims.py`。宿主在 AI 生成回复**之前**查询「这条已被插件接管」，直接放弃 —— 不需要等插件把消息发完。

宿主 SDK 在动作信封中携带原事件编号，消息接管由各机器人 Runner 独立核对当前事件及安装。事件完成、超时或下发失败后上下文立即清除；旧后台任务的接管请求会明确失败，不能接管后来的一条消息，也不能跨机器人串用事件。

---

## 九、配置项与面板

### 9.1 面板怎么渲染

宿主按 `config_schema` 渲染成一张扁平表单：

```text
插件配置
├── <label>  [输入控件]        ← field.key 显示在下方
│   ├── text     → 单行输入框
│   ├── password → 密码框（可切换显示）
│   ├── number   → 数字输入框
│   ├── switch   → 开关按钮
│   └── select   → 下拉框
├── 生效机器人        ← 复选框列表
└── 本安装生效能力    ← 复选框列表（只能收窄管理员批准的范围）
```

配置默认值由插件运行代码自行处理；宿主配置面板只负责展示和保存配置值。

### 9.2 读取配置

```python
def _text_config(host, key: str, default: str) -> str:
    value = host.config.get(key)
    text = str(value).strip() if value is not None else ""
    return text or default
```

### 9.3 ⚠️ 0 与 False 的陷阱

**宿主对配置项的默认值是「空」**：

| 类型 | 宿主默认值 | 陷阱 |
| --- | --- | --- |
| `number` | `0` | `max(low, min(0, high))` 会把 0 夹到下限 |
| `switch` | `False` | 分不清「用户关了」和「用户没填」 |
| `text` / `password` | `""` | 空串通常安全 |

**踩了会怎样**：面板上不填「轮询间隔」，插件读到 0，`max(30, min(0, 3600))` = 30 —— 轮询间隔变成 30 秒而不是 300 秒。

**正确写法**：

```python
def _int_config(host, key, default, low, high) -> int:
    raw = host.config.get(key)
    if raw is None or str(raw).strip() == "":
        return default          # 没填 → 用插件自己的默认值
    try:
        value = int(float(str(raw).strip()))
    except (TypeError, ValueError):
        return default
    if value <= 0:
        return default          # 0 也当没填
    return max(low, min(value, high))


def _switch_config(host, key, default: bool) -> bool:
    raw = host.config.get(key)
    if raw is None:
        return default          # 键不存在 → 插件默认
    if isinstance(raw, bool):
        return raw
    text = str(raw).strip().lower()
    if not text:
        return default          # 空串 → 插件默认
    return text in {"1", "true", "yes", "on", "是"}
```

### 9.4 敏感项

`sensitive: true` 的项：

- 宿主用 `encrypt_secret` 加密入库；
- 面板上以密码框显示，**不回显**（留空或保持 `******` 表示不修改）；
- 传给插件时已解密，`host.config` 里是明文。

适合放 Token、API Key。**不要把密码写进 `description` 或 `label`** —— 那是明文展示的。

---

## 十、持久化与定时任务

### 10.1 存储：`host.storage_read()` / `host.storage_write()`

数据落在 `data/plugins/users/{owner_id}/bots/{bot_qq}/{插件id}/storage.json`，用户及机器人从宿主安装上下文确定，插件参数不能切换归属，**重启后仍在**。宿主仅访问当前隔离路径，文件不存在时返回空对象供插件初始化，不读取或复制旧共享文件。卸载和删除插件保留存储与已有备份。

```python
state = await host.storage_read()
state.setdefault("seen", []).append(event.get("message_id"))
await host.storage_write(state)
```

| 约束 | 说明 |
| --- | --- |
| 上限 | 单文件 **1 MB** |
| 写入方式 | 原 SDK 普通写入整体覆盖；动作接口支持校验和条件写入 |
| 并发 | 同一机器人内的普通读改写需串行化；不同用户、机器人分别存储 |

需要条件写入时，调用 `host.action('storage.read')` 获得 `data` 和 `checksum`，然后 `host.action('storage.write', {'data': 新数据, 'expected_checksum': checksum})`。冲突会抛出带 `storage_conflict=True` 的 `PluginCallError`，重新读取并复核业务操作后有限重试；其它错误反馈失败。条件写入适用于单后端进程部署。

**并发读改写必须自己串行化**：

```python
_lock = asyncio.Lock()

async def _append(host, key, value):
    async with _lock:
        state = await host.storage_read()
        state.setdefault(key, []).append(value)
        await host.storage_write(state)
```

> **不要自己往插件包目录里写数据**。插件升级时宿主会删掉旧版本的包目录（`data/plugins/packages/{id}/{version}/{摘要}/`），放在里面的文件会跟着一起没。

### 10.2 定时任务：`host.schedule()`

```python
from app.services.plugin_sdk import on_schedule

@on_schedule("daily_report")
async def daily_report(event, host):
    payload = event.get("payload") or {}
    await host.send_group_msg(payload["group_id"], "定时提醒")
```

登记（通常在安装或收到指令时执行一次）：

```python
await host.schedule("daily_report", 86400, {"group_id": "123456"})
```

| 规则 | 说明 |
| --- | --- |
| 间隔范围 | **10 秒 - 7 天**；`0` 表示只跑一次，跑完自动停用 |
| 落库 | `plugin_owned_schedules` 表，按用户、机器人、插件和事件名唯一，宿主重启后继续 |
| 节拍 | 宿主每 10 秒扫描一轮，只派发给对应用户、机器人和安装编号 |
| 事件体 | `{"post_type": "schedule", "self_id": ..., "_plugin_schedule": "名字", "payload": {...}}` |

宿主只读取和派发 `plugin_owned_schedules` 中的独立计划，旧 `plugin_schedules` 表及记录保留，但不复制、不执行。尚无独立计划的插件需要调用 `host.schedule()` 重新登记。数据库启动自检自动创建当前模型缺失的表，不删除旧表或字段。

首次登记通过数据库唯一键防止并发创建重复调度，冲突后读取已有记录。SQLite 使用条件插入保持外层事务提交与回滚，其它数据库通过保存点处理唯一键冲突。事件分发前检查版本审核状态、版本所属插件和机器人绑定所属用户；JSON 重复字段或过深嵌套会明确报错并保留原文，损坏调度不阻断其他任务。

**`@on_schedule` 的名字必须与 `host.schedule()` 登记的一致**，否则收不到。

`host.schedule(event, interval_seconds, payload, preserve_next_run=True)` 可幂等登记任意插件的循环任务：同安装、同间隔、同 JSON 参数且仍启用时保留原下次时间，字段或状态变化时重新计时。缺省 `False` 维持旧插件的重新计时行为，单次任务每次登记仍会重新触发。该选项也可通过 `scheduler.register` 动作传入，必须是布尔值。宿主每次动作重新检查安装启用、绑定、版本和授权，停用、卸载或升级后的旧后台动作会返回中文错误。模块级 host 按异步任务保存上下文，仍推荐处理函数显式使用传入的 host。

后台任务可使用 SDK 的 `plugin_task_lock(host, "任务名")` 获取锁，按插件、安装、机器人及任务名隔离，插件重新加载后仍可复用未结束任务持有的锁。插件可用它串行处理相同任务，避免源码重载后重复执行。宿主派发前校验历史调度周期和 JSON 参数，损坏记录保留原值并停用，不影响其他正常调度。

`plugin_task_state(host, "状态名")` 返回同安装、机器人及状态名称的共享临时字典，源码重新加载保留，子进程退出丢失。插件负责限制容量并及时移除完成记录，禁止存入宿主或事件循环等长期引用。它可用于命令去重或暂存待保存结果，不能作为跨重启保证；具体业务恢复规则由插件实现。

通信解析遇到过深 JSON 或无法编码的文本时丢弃该帧，继续处理后续正常报文；SDK 动作请求编码失败也会释放等待记录。插件负责校验自身业务字段并给用户反馈。

### 10.3 缓存：`cache.kv`

使用 `host.cache_get(key)`、`host.cache_set(key, value, ttl=300)`、`host.cache_delete(key)`。缓存按用户、机器人和插件隔离，单值最多 32 KB，TTL 最长 1 小时；仅存在于宿主进程内，重启后失效，持久化数据应使用 `plugin.storage`。

---

## 十一、发布与上架

### 11.1 两种来源

| 来源 | 说明 |
| --- | --- |
| 代码仓库 | 填 GitHub 仓库地址 + 版本引用，平台拉取 |
| 上传压缩包 | 直接传 zip |

**代码仓库方式的版本引用只接受 tag 或 commit**：

```
✅ v1.2.3     1.2.3     a1b2c3d4e5f
❌ main       master     latest
```

**禁止分支名** —— 审核通过后仓库内容还能被继续修改，审核就失去意义了。

`POST /api/plugins/repo/probe` 可以先探测最新版本，不落库。

### 11.2 提交流程

```text
① 本地开发 → 打 tag（v1.2.3）→ 推到 GitHub
② 插件库「插件市场 → 提交插件」→ 填仓库地址 + 版本
③ 平台拉取该 tag、校验清单、登记为待审核
④ 管理员审核（高风险能力要显式勾选）
⑤ 审核通过 → 上架 → 出现在所有人的插件市场
⑥ 用户安装 → 本机从索引拉包、校验 checksum、安装
```

仓库提交时若**不填版本引用**，平台会自动探测最新 release / tag / 默认分支最新提交。

### 11.3 包体积与结构限制

| 限制 | 值 |
| --- | --- |
| 压缩包体积 | 10 MB |
| 解包后总体积 | 50 MB |
| 放大比 | ≤ 10 倍 |
| 单文件体积 | 5 MB |
| 文件数量 | ≤ 500 |
| 自动跳过 | `.git/`、`__pycache__/`、`.idea/`、`.vscode/`、`.venv/` |

压缩包内路径**不允许绝对路径、目录穿越和盘符**。

### 11.4 依赖声明

`dependencies` 目前**只做格式校验，没有安装逻辑**。第三方库要用，得确保它已经在宿主镜像里，或者打进插件包自己的目录。

### 11.5 安装后要做什么

安装后插件**默认停用**。用户需要在插件管理面板里：

1. 勾选「生效机器人」；
2. 填配置；
3. 勾选「本安装生效能力」（只能收窄管理员批准的范围）；
4. 打开启用开关。

**插件标识入库后不可修改** —— 改名等于新建插件。

---

## 十二、调试与排障

### 12.1 看日志

```python
host.log("这条消息我处理了", "info")
host.log("出网失败了", "warning")
host.log("出错了", "error")
```

日志由主进程落到统一日志文件，带插件标识。

### 12.2 看审计

插件每次调动作都会写一条只追加的审计记录：插件、版本、机器人、群、用户、动作名、能力、脱敏参数、结果、耗时。

后台接口：`GET /api/plugin_admin/action-logs`（仅管理员）。

**「插件装了却没反应」先查这里** —— 能看到动作到底有没有被调用、是不是被能力闸门拒了。

### 12.3 常见问题对照表

| 现象 | 大概率原因 |
| --- | --- |
| 插件不出现 | 清单校验没过；`id` 少了点或连字符；版本号不是三段式 |
| 装不上 | 插件未上架；版本未审核通过；机器人无权限 |
| 装了没反应 | 没启用；没勾「生效机器人」；能力没批；`post_type` 判断漏了 |
| 消息发了但没回复 | 被 AI 抢先了（没调 `claim_message()`）；能力没批 |
| 出网被拒 | 域名不在白名单；没声明 `http.outbound` |
| 403 限流 | 匿名 API 60 次/小时；配置 Token |
| 子进程反复重启 | 事件处理超过 10 秒；插件抛了未捕获异常 |
| 定时任务不跑 | `@on_schedule` 名字与 `host.schedule()` 不一致；没批 `scheduler.register` |
| 模型调 AI 工具总失败 | 清单 `ai_tools` 声明了但没写 `@on_tool`（见[6.4](#64-只声明不实现会怎样)） |
| 升级后数据没了 | 数据写在了插件包目录里（升级会删） |
| 面板数字是 0 | 宿主对 number 的默认值就是 0，插件要自己当「没填」处理 |

---

## 十三、常见坑

### 13.1 事件处理超时（最常见）

**现象**：插件跑着跑着就不响应了，日志里有「事件处理超时」。

**原因**：单次事件处理超过 10 秒，宿主直接杀子进程。

**解法**：慢活放后台。

```python
@on_message
async def handle(event, host):
    if not is_target(event):
        return
    task = asyncio.create_task(_work(event, host))
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)
```

### 13.2 参数拼在 URL 上被清空

**现象**：出网请求发出去少了参数，对面接口报「参数为空」。

**原因**：httpx 的 `params={}` 语义是**「清空查询串」**，不是「不传参数」。宿主网关早期直接传 `params=query`，插件没传 query 时就变成 `{}`，于是 URL 上原有的查询串被抹掉。

**解法**：宿主侧已修为 `params=query or None`（`9a82f88`）。**插件侧仍建议统一用 `query=` 传参**：

```python
# ✅ 推荐
await host.http_request("GET", "https://api.example.com/x", query={"a": 1, "b": 2})

# ⚠️ 能用但依赖宿主修复
await host.http_request("GET", "https://api.example.com/x?a=1&b=2")
```

### 13.3 升级丢数据

**现象**：插件升级后订阅、游标、配置全没了。

**原因**：数据写在了插件包目录，宿主升级时删掉旧版本目录。

**解法**：用 `host.storage_read/write`，路径由宿主按「用户 + 机器人」决定，插件不用关心具体目录。

### 13.4 两个插件各回一遍

**现象**：群里贴个链接，两个插件都响应了。

**原因**：没调 `host.claim_message()`，或者调晚了（解析完才调）。

**解法**：在判断出「这条我要处理」时**立刻**抢占，拿到 `False` 就直接 return。

### 13.5 依赖装不上

**现象**：`dependencies` 写了但没用上。

**原因**：宿主只校验格式，**不装依赖**。

**解法**：确认库已在镜像里，或打进插件包自己的目录。

### 13.6 域名白名单超 20 条

**现象**：安装时提示「出网域名白名单最多 20 条」。

**解法**：

- 通配合并（`*.kuaishou.com` 一条顶四个）；
- 删掉「只拼地址不请求」的图片/视频域名 —— 那些由 NapCat 自己去拉，不算出网。

---

## 附：完整清单模板

```json
{
  "manifest_version": 1,
  "id": "com.example.myplugin",
  "name": "我的插件",
  "version": "1.0.0",
  "description": "一句话说清这个插件干什么。\n\n用法：\n1. ……",
  "author": {
    "name": "作者名",
    "url": "https://example.com"
  },
  "license": "MIT",
  "homepage": "https://example.com/myplugin",
  "entry": "plugin.py",
  "icon": "icon.png",
  "capabilities": [
    "msg.send",
    "http.outbound",
    "plugin.storage"
  ],
  "allowed_domains": [
    "api.example.com"
  ],
  "min_host_version": "1.0.0",
  "max_host_version": "2.0.0",
  "dependencies": [],
  "config_schema": [
    {
      "key": "api_key",
      "label": "API Key（可选）",
      "type": "password",
      "required": false,
      "sensitive": true
    }
  ]
}
```
