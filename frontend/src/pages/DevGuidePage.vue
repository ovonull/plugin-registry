<script setup lang="ts">
/**
 * 插件开发指南（公开页面 /develop）。
 *
 * 面向准备提交插件的作者，讲清「包怎么打、清单怎么写、能力怎么声明、提交后怎么审核」。
 * 规则与后端 plugin_manifest / plugin_source_service 的校验保持一致；
 * 能力清单从 /api/registry/capabilities 拉取，前端不硬编码能力码与中文名。
 * 独立成页而不是塞在首页底部，是为了能把全套规则铺开又不影响市场浏览。
 */
import { computed, onMounted, ref } from 'vue'
import {
  Bot,
  Code2,
  Copy,
  Download,
  ExternalLink,
  FileJson,
  KeyRound,
  SlidersHorizontal,
  TriangleAlert,
  UploadCloud,
} from 'lucide-vue-next'
import PublicHeader from '../components/home/PublicHeader.vue'
import { registryApi } from '../api'
import type { PluginCapabilityItem } from '../types'
import { useAuth } from '../composables/useAuth'
import { useClipboard } from '../composables/useClipboard'

/**
 * 宿主侧插件开发说明：讲 SDK、事件、能力闸门与 AI 工具，是本生态插件运行期 API 的唯一依据。
 * 原文在 NapCatQQ Service 私有仓库，这里托管了一份公开副本，AI 与访客都能直接读取。
 */
const HOST_DOC_BLOB = 'https://github.com/ovonull/plugin-registry/blob/main/docs/plugin-development.md'
const HOST_DOC_RAW = 'https://raw.githubusercontent.com/ovonull/plugin-registry/main/docs/plugin-development.md'

/**
 * 交给 AI 的初始提示词。
 *
 * 要点：先让它读宿主侧开发说明（否则会凭印象编 SDK 与 API），再补上本平台的清单硬性规则，
 * 最后留一个功能描述占位符由作者自己填。
 */
const AI_PROMPT = `请先完整阅读这份《NapCatQQ Service 插件开发说明》，它是本生态插件开发的唯一依据：
${HOST_DOC_RAW}

要求：
1. 严格按文档里的插件目录结构、SDK 装饰器（例如 on_message / on_tool）、host 调用方式与事件模型实现，
   不要自造 API、字段名或生命周期函数；
2. manifest.json 按文档第三节填写，同时满足插件库的分发校验：
   - manifest_version 固定为 1；
   - id 只能用小写字母、数字、点、下划线、连字符，且必须含点或连字符，例如 com.example.weather；
   - version 严格三段式 x.y.z；
   - entry 指向包内的 .py 入口文件；
   - license 不超过 50 个字符；
   - capabilities 只声明实际用到的能力，优先选文档能力体系里已有的；
   - 需要访问外网时必须声明 http.outbound，并在 allowed_domains 里列出域名；
   - 配置项写进 config_schema，凭证类字段标 sensitive: true。
3. 最后输出可直接打包的目录结构，以及一份 manifest.json 完整内容。

要做的插件是：<在这里描述插件功能、触发方式与期望效果>`

/** 清单示例：一份能直接通过校验的最小合法清单。 */
const MANIFEST_SAMPLE = `{
  "manifest_version": 1,
  "id": "com.example.weather",
  "name": "天气查询",
  "version": "1.0.0",
  "description": "查询城市天气并发送到群聊",
  "author": { "name": "your-name", "url": "https://github.com/your-name" },
  "license": "MIT",
  "homepage": "https://github.com/your-name/weather",
  "entry": "plugin.py",
  "icon": "icon.png",
  "capabilities": ["msg.send", "group.info"],
  "dependencies": ["httpx>=0.27"],
  "config_schema": [
    {
      "key": "default_city",
      "label": "默认城市",
      "type": "text",
      "required": true,
      "sensitive": false,
      "default": "北京"
    }
  ]
}`

/** 配置项示例：下拉与开关两种常见形态。 */
const CONFIG_SAMPLE = `"config_schema": [
  { "key": "api_token", "label": "接口令牌", "type": "text", "sensitive": true },
  { "key": "mode", "label": "播报模式", "type": "select", "options": ["简洁", "详细"] },
  { "key": "enabled", "label": "启用播报", "type": "switch", "default": true }
]`

/** 页内目录，点击跳到对应分组。 */
const sections = [
  { id: 'pack', label: '打包与结构' },
  { id: 'manifest', label: '清单字段' },
  { id: 'capabilities', label: '能力声明' },
  { id: 'config', label: '配置项' },
  { id: 'submit', label: '提交与审核' },
  { id: 'errors', label: '常见错误' },
]

/** 清单字段：required 决定分组展示，rule 是提交时真正会校验的内容。 */
const manifestFields = [
  { name: 'manifest_version', required: true, rule: '固定为数字 1，用于区分清单格式版本。' },
  { name: 'id', required: true, rule: '插件唯一标识，3–100 个字符，只能用小写字母、数字、点、下划线、连字符，且必须含点或连字符，例如 com.example.weather。' },
  { name: 'name', required: true, rule: '插件显示名称，≤ 100 个字符。' },
  { name: 'version', required: true, rule: '严格三段式 x.y.z，不接受 1.0、v1.0.0 这类写法。' },
  { name: 'description', required: true, rule: '功能说明，≤ 2000 个字符；首行会自动作为列表页简介。' },
  { name: 'author', required: true, rule: '对象，name 必填（≤ 100），url 选填且必须是 http(s) 地址。' },
  { name: 'license', required: true, rule: '开源协议名称，例如 MIT、Apache-2.0，≤ 50 个字符。' },
  { name: 'entry', required: true, rule: '入口文件，包内相对路径且必须是 .py 文件，例如 plugin.py。' },
  { name: 'capabilities', required: true, rule: '能力声明，非空数组且不能重复；写清插件实际需要的能力。' },
  { name: 'homepage', required: false, rule: '项目主页，必须是 http(s) 地址。' },
  { name: 'icon', required: false, rule: '包内相对路径，只支持 png / jpg / jpeg / svg / webp。' },
  { name: 'allowed_domains', required: false, rule: '出网域名白名单，只有声明了 http.outbound 才能填，且声明了就必填，支持 *.example.com 通配。' },
  { name: 'min_host_version', required: false, rule: '最低宿主版本，x.y.z 格式。' },
  { name: 'max_host_version', required: false, rule: '最高宿主版本，x.y.z 格式。' },
  { name: 'dependencies', required: false, rule: '依赖声明数组，最多 30 条，只允许包名加版本约束，例如 httpx>=0.27。' },
  { name: 'config_schema', required: false, rule: '配置项定义数组，最多 50 项，key 不能重复。' },
]

const configFields = [
  { name: 'key', rule: '配置项标识，小写字母开头，只能用小写字母、数字与下划线，≤ 50 个字符。' },
  { name: 'label', rule: '面板上显示的字段名，必填。' },
  { name: 'type', rule: '常用 text / number / switch / select，缺省按 text 处理；其他值原样保留，面板按文本处理。' },
  { name: 'required', rule: '是否必填，用户未填写时面板会拦截。' },
  { name: 'sensitive', rule: '标记为敏感后，面板回显时默认不展示明文。' },
  { name: 'options', rule: 'type 为 select 时必填，提供一个非空的可选项数组。' },
  { name: 'default', rule: '默认值，会按类型收敛；select 的默认值必须在 options 内。' },
]

const failureCases = [
  { code: '40090', rule: '清单字段不合法：缺必填字段、类型不对、id 命名不合规、入口文件或图标路径不合法。' },
  { code: '40091', rule: '能力声明不合法：空数组、重复出现同一条能力，或批准了插件未申请的能力。' },
  { code: '40092', rule: '出网白名单不合法：声明 http.outbound 却没写域名，没声明却写了域名，或域名格式错误。' },
  { code: '40093', rule: '版本号不是 x.y.z 三段式（含宿主版本区间字段）。' },
  { code: '40094', rule: '插件包结构不合法：缺 manifest.json、内有目录穿越路径、缺声明的入口文件、仓库来源用了分支名。' },
  { code: '40095', rule: '插件包体积超限：超过 10 MB、单文件超过 5 MB，或解压后总体积超过 50 MB。' },
  { code: '40096', rule: '仓库来源获取失败：仓库地址只支持 https://github.com/所有者/仓库名，引用的 tag / commit 必须真实存在，且 GitHub 接口可访问。' },
  { code: '40097', rule: '同版本号已提交过：版本提交后不可覆盖，请改版本号后重新提交（仓库来源请打新 tag）。' },
  { code: '40098', rule: '插件标识已被其他作者占用：换一个包含点或连字符的新标识。' },
]

const auth = useAuth()
const { copyText } = useClipboard()
const catalog = ref<PluginCapabilityItem[]>([])
const catalogError = ref('')

/** 默认批准：非高风险能力随审核通过一并生效。 */
const defaultGranted = computed(() =>
  catalog.value.filter((item) => item.risk_level !== 'high'),
)
/** 需逐项确认：高风险能力必须在审核台手动勾选。 */
const explicitOnly = computed(() => catalog.value.filter((item) => item.risk_level === 'high'))

async function loadCatalog() {
  const result = await registryApi.capabilities()
  if (!result.success || !result.data) {
    catalogError.value = result.message || '能力目录加载失败'
    return
  }
  catalogError.value = ''
  catalog.value = result.data
}

/** 复制给 AI 的提示词；剪贴板在 http + 局域网 IP 下不可用，统一走 useClipboard 兜底。 */
function copyPrompt() {
  copyText(AI_PROMPT, '提示词已复制，粘贴给 AI 即可')
}

onMounted(() => {
  auth.initialize()
  loadCatalog()
})</script>

<template>
  <div class="home-page dev-page">
    <PublicHeader active="develop" />

    <main class="dev-main">
      <section class="dev-hero">
        <span class="home-doc-badge"><Code2 :size="13" />插件开发指南</span>
        <h1>写一个能上架的插件</h1>
        <p>
          平台只做收录、审核与分发，不执行插件代码。按下面的规范准备清单和插件包，
          提交后通过校验与审核即可上架；仓库来源之后每次打 tag 会自动收录新版本。
          页面上的每条规则都是提交时真实会执行的校验，照着写就不会被打回。
        </p>
        <div class="dev-anchors">
          <a v-for="item in sections" :key="item.id" :href="`#${item.id}`">{{ item.label }}</a>
        </div>
      </section>

      <section class="dev-ai">
        <div class="dev-ai-main">
          <span class="dev-ai-icon"><Bot :size="17" /></span>
          <div>
            <h2>用 AI 开发插件？先把这份文档发给它</h2>
            <p>
              本页只讲清单格式与提交规则，<b>不涉及宿主 API</b>。插件的项目结构、SDK 装饰器
              （如 <code>on_message</code> / <code>on_tool</code>）、上下文对象、能力闸门与 AI 工具调用，
              都在《NapCatQQ Service 插件开发说明》里——AI 没读过它，多半会凭空编 API。
              这份说明在本仓库托管了一份公开副本，让 AI 直接以它为准开发，
              再按本页规范打包提交。
            </p>
            <div class="dev-ai-links">
              <a :href="HOST_DOC_BLOB" target="_blank" rel="noreferrer">
                在线阅读<ExternalLink :size="13" />
              </a>
              <a :href="HOST_DOC_RAW" target="_blank" rel="noreferrer">
                源文件 plugin-development.md<Download :size="13" />
              </a>
            </div>
          </div>
        </div>
        <div class="dev-ai-prompt">
          <div class="dev-ai-prompt-head">
            <span>复制下面这段发给 AI，把最后一行换成你的需求</span>
            <button type="button" @click="copyPrompt"><Copy :size="13" />复制提示词</button>
          </div>
          <pre><code>{{ AI_PROMPT }}</code></pre>
        </div>
      </section>

      <div class="home-doc-list">
        <details id="pack" class="home-doc-item" open>
          <summary>
            <UploadCloud :size="16" />
            <span class="home-doc-title">打包与目录结构</span>
            <span class="home-doc-sub">zip 根目录放清单与入口文件</span>
          </summary>
          <div class="home-doc-body">
            <pre class="home-doc-code"><code>my-plugin/
├── manifest.json   清单，必须在插件包根目录
├── plugin.py       入口文件，由清单 entry 指定
├── icon.png        图标，由清单 icon 指向（可选）
└── README.md       其余文件原样保留，可自由附带</code></pre>
            <ul class="home-doc-points">
              <li>打包时多套一层文件夹也能识别（会自动剥掉唯一的顶层目录），但建议把 <code>manifest.json</code> 直接放在 zip 根目录。</li>
              <li><code>manifest.json</code> 必须是 UTF-8 编码的合法 JSON，否则直接拒收。</li>
              <li>包内路径不能出现 <code>..</code>、绝对路径或盘符，目录穿越会被拒绝。</li>
              <li>体积限制：压缩包 ≤ 10 MB，单文件 ≤ 5 MB，文件数 ≤ 500，解压后总体积 ≤ 50 MB。</li>
            </ul>
          </div>
        </details>

        <details id="manifest" class="home-doc-item" open>
          <summary>
            <FileJson :size="16" />
            <span class="home-doc-title">manifest.json 字段</span>
            <span class="home-doc-sub">9 个必填，其余选填</span>
          </summary>
          <div class="home-doc-body">
            <pre class="home-doc-code"><code>{{ MANIFEST_SAMPLE }}</code></pre>

            <h4 class="home-doc-subtitle">必填字段</h4>
            <div class="home-doc-fields">
              <div v-for="field in manifestFields.filter((item) => item.required)" :key="field.name" class="home-doc-field">
                <code>{{ field.name }}</code>
                <p>{{ field.rule }}</p>
              </div>
            </div>

            <h4 class="home-doc-subtitle">选填字段</h4>
            <div class="home-doc-fields">
              <div v-for="field in manifestFields.filter((item) => !item.required)" :key="field.name" class="home-doc-field">
                <code>{{ field.name }}</code>
                <p>{{ field.rule }}</p>
              </div>
            </div>

            <p class="home-doc-tip">
              清单允许自由扩展字段：平台不认识的字段会<b>原样保留</b>并随分发接口下发。
              例如加 <code>description_long</code> 写完整说明、加 <code>changelog</code> 写本版更新内容，
              插件详情页与 <code>index.json</code> 会优先使用它们。
            </p>
          </div>
        </details>

        <details id="capabilities" class="home-doc-item" open>
          <summary>
            <KeyRound :size="16" />
            <span class="home-doc-title">能力声明</span>
            <span class="home-doc-sub">按最小必要原则申请</span>
          </summary>
          <div class="home-doc-body">
            <p class="home-doc-tip">
              <code>capabilities</code> 是非空数组，不能重复。平台能力目录里没有的能力同样放行，
              因为能力最终由宿主判定；但仍建议只声明确实会用到的能力，审核会逐项核对。
            </p>
            <p v-if="catalogError" class="home-doc-warn">
              <TriangleAlert :size="14" />{{ catalogError }}，能力清单暂时无法展示。
            </p>
            <template v-else>
              <h4 class="home-doc-subtitle">随审核通过自动批准</h4>
              <div class="home-doc-caps">
                <div v-for="item in defaultGranted" :key="item.code" class="home-doc-cap">
                  <div><code>{{ item.code }}</code><strong>{{ item.name }}</strong></div>
                  <p>{{ item.description }}</p>
                </div>
              </div>
              <h4 class="home-doc-subtitle">需管理员逐项确认</h4>
              <div class="home-doc-caps">
                <div v-for="item in explicitOnly" :key="item.code" class="home-doc-cap strict">
                  <div><code>{{ item.code }}</code><strong>{{ item.name }}</strong></div>
                  <p>{{ item.description }}</p>
                </div>
              </div>
            </template>
          </div>
        </details>

        <details id="config" class="home-doc-item" open>
          <summary>
            <SlidersHorizontal :size="16" />
            <span class="home-doc-title">配置项定义</span>
            <span class="home-doc-sub">安装方在面板里填的参数</span>
          </summary>
          <div class="home-doc-body">
            <pre class="home-doc-code"><code>{{ CONFIG_SAMPLE }}</code></pre>
            <div class="home-doc-fields">
              <div v-for="field in configFields" :key="field.name" class="home-doc-field">
                <code>{{ field.name }}</code>
                <p>{{ field.rule }}</p>
              </div>
            </div>
            <p class="home-doc-tip">
              标了 <code>sensitive</code> 的配置项（令牌、密钥等）在面板回显时会隐藏明文，建议凡是凭证都标上。
            </p>
          </div>
        </details>

        <details id="submit" class="home-doc-item" open>
          <summary>
            <Code2 :size="16" />
            <span class="home-doc-title">提交与审核规则</span>
            <span class="home-doc-sub">首次人工审，之后免审</span>
          </summary>
          <div class="home-doc-body">
            <ul class="home-doc-points">
              <li>提交入口在插件市场右上角，两种来源：上传 zip，或填 GitHub 仓库的 <b>tag / commit</b>（不接受分支名）。</li>
              <li>插件首次入库需要人工审核，审核台会逐项确认申请的能力。</li>
              <li>已有审核通过版本后，新版本自动免审上架。</li>
              <li>信任作者与管理员提交的版本免审直接上架。</li>
              <li>被管理员下架过的插件只免审通过，不会自动重新上架。</li>
              <li>版本提交后不可修改，需要调整请提交新版本号。</li>
              <li>仓库来源会被定时探测新 tag（默认 6 小时一轮），打 tag 后无需再手动上传。</li>
            </ul>
          </div>
        </details>

        <details id="errors" class="home-doc-item" open>
          <summary>
            <TriangleAlert :size="16" />
            <span class="home-doc-title">常见提交失败</span>
            <span class="home-doc-sub">按错误码对照排查</span>
          </summary>
          <div class="home-doc-body">
            <div class="home-doc-errors">
              <div v-for="item in failureCases" :key="item.code" class="home-doc-error">
                <code>{{ item.code }}</code>
                <p>{{ item.rule }}</p>
              </div>
            </div>
          </div>
        </details>
      </div>

      <footer class="home-footer dev-footer">
        <span>PlugHub 插件库 · 插件分发与审核平台</span>
        <RouterLink to="/">返回插件市场</RouterLink>
      </footer>
    </main>
  </div>
</template>
