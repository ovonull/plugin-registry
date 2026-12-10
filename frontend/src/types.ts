export interface ApiResult<T = null> {
  success: boolean
  code: number
  message: string
  data: T
}

export interface UserInfo {
  id: number
  username: string
  email: string | null
  email_verified: boolean
  nickname: string
  role_code: string
  role_name: string
  last_login_at: string | null
  created_at: string
}

export interface ManagedUser {
  id: number
  username: string
  email: string | null
  nickname: string
  role_code: string
  role_name: string
  is_active: boolean
  last_login_at: string | null
  created_at: string
}

export interface CreateUserPayload {
  username: string
  nickname: string
  email: string | null
  password: string
}

/** 管理员修改用户时提交的字段，未填写的字段不会提交。 */
export interface UpdateUserPayload {
  nickname?: string
  email?: string | null
  role_code?: 'admin' | 'user'
  is_active?: boolean
}

export interface LoginLogRecord {
  id: number
  owner_id: number | null
  owner_username: string
  login_account: string | null
  login_type: string
  login_type_name: string
  is_success: boolean
  client_ip: string | null
  result_message: string | null
  created_at: string
}

export interface EmailLogRecord {
  id: number
  owner_id: number | null
  owner_username: string
  email: string
  action: string
  action_name: string
  is_success: boolean
  client_ip: string | null
  result_message: string | null
  created_at: string
}

/** 插件动作审计记录，由插件网关写入，只追加不可修改。 */
export interface GeetestResult {
  challenge: string
  validate: string
  seccode: string
}

export type LoginType = 'username_password' | 'email_password' | 'email_code'

export interface LoginPayload {
  login_type: LoginType
  username?: string
  email?: string
  password?: string
  email_code?: string
  geetest_challenge: string
}

export interface RegisterPayload {
  username: string
  nickname?: string
  email: string
  password: string
  email_code: string
  geetest_challenge: string
}

export interface PublicSettings {
  appearance: { color: string; font: string; effect: string }
  introduction: { name: string; description: string }
}

export interface DictionaryOption {
  value: string
  label: string
}

export interface EmailSettings {
  host: string
  port: number
  username: string
  password: string
  sender_name: string
  use_ssl: boolean
}

export interface AppearanceSettings {
  color: string
  font: string
  effect: string
}

export interface IntroductionSettings {
  name: string
  description: string
}

export interface GithubSettings {
  plugin_repo_token: string
}

/** 仓库插件自动同步设置。 */
export interface PluginSyncSettings {
  enabled: boolean
  interval_seconds: number
  batch: number
}

/** 插件库分发接口的接入令牌设置。 */
export interface RegistrySettings {
  token: string
}

/** 一枚接入令牌的展示信息，明文只在创建时返回。 */
export interface RegistryTokenItem {
  id: number
  name: string
  prefix: string
  created_at: string
  last_used_at: string
}

export interface Pagination<T> {
  items: T[]
  page: number
  page_size: number
  total: number
  pages: number
}

export interface PluginVersionInfo {
  id: number
  plugin_id: string
  version: string
  entry: string
  package_path: string
  checksum: string
  source_ref: string
  review_status: string
  reviewed_by: number | null
  reviewed_at: string | null
  review_comment: string
  min_host_version: string
  max_host_version: string
  capabilities: string[]
  granted_capabilities: string[]
  created_at: string | null
  updated_at: string | null
}

export interface PluginItem {
  plugin_id: string
  name: string
  summary: string
  description: string
  author_name: string
  author_url: string
  homepage: string
  license: string
  source_type: string
  repo_url: string
  icon_path: string
  owner_id: number
  owner_username: string
  is_published: boolean
  current_version: PluginVersionInfo | null
  created_at: string | null
  updated_at: string | null
}

export interface PluginDetail {
  plugin: PluginItem
  versions: PluginVersionInfo[]
}

/** 「我的插件」页：自己提交的插件 + 最新版本审核进度。 */
export interface MyPluginItem extends PluginItem {
  latest_version: PluginVersionInfo | null
  version_count: number
  pending_count: number
}

/** 插件库公开首页的插件条目，字段来自 /api/registry/plugins。 */
export interface RegistryPlugin {
  plugin_id: string
  name: string
  summary: string
  description: string
  author: string
  author_url: string
  homepage: string
  license: string
  source_type: string
  repo_url: string
  source_ref: string
  icon_url: string
  version: string
  capabilities: string[]
  granted_capabilities?: string[]
  requested_capabilities?: string[]
  entry?: string
  install_count: number
  min_host_version: string
  max_host_version: string
  changelog: string
  // 包内 README.md 正文，老插件可能没有这个字段
  readme?: string
  published_at: string
  created_at: string
  updated_at: string
}

/** 公开首页顶部统计。 */
export interface RegistryStats {
  plugin_count: number
  install_count: number
  author_count: number
  updated_at: string
}

export interface PluginDeleteResult {
  plugin_id: string
  name: string
  // 一并物理删除的版本记录数。
  deleted_versions: number
  removed_package_dir: string
}

export interface PluginCapabilityItem {
  code: string
  name: string
  risk_level: string
  description: string
  actions: string[]
}

export interface PluginReviewVersion {
  id: number
  plugin_id: string
  plugin_name: string
  plugin_summary: string
  // 清单声明的作者，与提交人账号 owner_username 是两个不同来源。
  author_name: string
  is_published: boolean
  is_current: boolean
  // 该插件当前生效的版本号，列表按插件收敛后用它说明在线的是哪一版。
  current_version: string
  version: string
  entry: string
  checksum: string
  source_ref: string
  review_status: string
  reviewed_by: number | null
  reviewed_username: string
  reviewed_at: string | null
  review_comment: string
  min_host_version: string
  max_host_version: string
  capabilities: string[]
  granted_capabilities: string[]
  owner_id: number
  owner_username: string
  created_at: string | null
  updated_at: string | null
}

export interface PluginReviewLog {
  id: number
  plugin_id: string
  plugin_name: string
  version: string
  action: string
  from_status: string
  to_status: string
  reviewer_id: number | null
  reviewer_username: string
  comment: string
  created_at: string | null
}

export interface PluginTrustedAuthor {
  id: number
  user_id: number
  username: string
  granted_by: number | null
  granted_by_username: string
  reason: string
  is_active: boolean
  created_at: string | null
  updated_at: string | null
}

export interface PluginRepoSubmitPayload {
  repo_url: string
  // 留空表示自动探测仓库最新的 release / tag / commit。
  source_ref?: string
}

/** 仓库最新版本探测结果：上传前确认用，不落库。 */
export interface PluginRepoProbeResult {
  repo_url: string
  // 实际用于下载压缩包的引用：版本号 tag 或提交哈希。
  ref: string
  // 探测来源：release / tag / commit / ref（显式指定）。
  kind: string
  // 人类可读的 tag 名，来自 commit 时为空串。
  tag: string
  published_at: string
  plugin_id: string
  version: string
  name: string
  // 仅「检查更新」返回：仓库版本是否比已登记版本更新。
  has_new_version?: boolean
  // 仅「检查更新」返回：插件当前生效版本。
  current_version?: string
}
