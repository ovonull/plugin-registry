import { request } from './client'
import type {
  AppearanceSettings,
  CreateUserPayload,
  DictionaryOption,
  EmailLogRecord,
  EmailSettings,
  GeetestResult,
  GithubSettings,
  IntroductionSettings,
  LoginLogRecord,
  LoginPayload,
  ManagedUser,
  MyPluginItem,
  Pagination,
  PluginCapabilityItem,
  PluginDeleteResult,
  PluginDetail,
  PluginItem,
  PluginRepoProbeResult,
  PluginRepoSubmitPayload,
  PluginReviewLog,
  PluginReviewVersion,
  PluginSyncSettings,
  PluginTrustedAuthor,
  PluginVersionInfo,
  PublicSettings,
  RegisterPayload,
  RegistryPlugin,
  RegistrySettings,
  RegistryStats,
  RegistryTokenItem,
  UpdateUserPayload,
  UserInfo,
} from '../types'

export const authApi = {
  login: (payload: LoginPayload) =>
    request<{ token: string; expires_in: number; user: UserInfo }>({
      url: '/auth/login', method: 'POST', data: payload,
    }),
  register: (payload: RegisterPayload) =>
    request<{ token: string; expires_in: number; user: UserInfo }>({ url: '/auth/register', method: 'POST', data: payload }),
  sendEmailCode: (email: string, purpose: 'login' | 'register' | 'bind', challenge: string) =>
    request({
      url: '/auth/email-code', method: 'POST',
      data: { email, purpose, geetest_challenge: challenge },
    }),
  me: () => request<UserInfo>({ url: '/auth/me' }),
  logout: () => request({ url: '/auth/logout', method: 'POST' }),
  updateProfile: (nickname: string) =>
    request<UserInfo>({ url: '/auth/profile', method: 'PUT', data: { nickname } }),
  updatePassword: (currentPassword: string, newPassword: string) =>
    request({
      url: '/auth/password', method: 'PUT',
      data: { current_password: currentPassword, new_password: newPassword },
    }),
  bindEmail: (email: string, emailCode: string, challenge: string) =>
    request<UserInfo>({
      url: '/auth/email', method: 'PUT',
      data: { email, email_code: emailCode, geetest_challenge: challenge },
    }),
}

/**
 * 个人中心接口：普通账号管理自己的插件库接入令牌。
 *
 * 与 settingsApi 上那组管理员接口的区别是「只看得到自己创建的令牌」，
 * 列表里额外返回下游应使用的服务地址，供页面展示成「API 调用地址」。
 */
export const profileApi = {
  listRegistryTokens: () =>
    request<{ items: RegistryTokenItem[]; endpoint: string }>({
      url: '/profile/registry-tokens',
    }),
  createRegistryToken: (payload: { name: string }) =>
    request<{ token: string; item: RegistryTokenItem }>({
      url: '/profile/registry-tokens', method: 'POST', data: payload,
    }),
  revokeRegistryToken: (id: number) =>
    request<{ id: number }>({ url: `/profile/registry-tokens/${id}`, method: 'DELETE' }),
}

export const userApi = {
  list: (params: {
    page: number
    page_size: number
    keyword?: string
    role_code?: string
    is_active?: boolean
  }) => request<Pagination<ManagedUser>>({ url: '/users', params }),
  create: (payload: CreateUserPayload) =>
    request<ManagedUser>({ url: '/users', method: 'POST', data: payload }),
  update: (id: number, payload: UpdateUserPayload) =>
    request<ManagedUser>({ url: `/users/${id}`, method: 'PUT', data: payload }),
  resetPassword: (id: number, newPassword: string) =>
    request({ url: `/users/${id}/reset-password`, method: 'POST', data: { new_password: newPassword } }),
  remove: (id: number) =>
    request({ url: `/users/${id}`, method: 'DELETE' }),
}

export interface LoginLogQuery {
  page: number
  page_size: number
  keyword?: string
  login_type?: string
  start_time?: string
  end_time?: string
}

export const loginLogApi = {
  list: (params: LoginLogQuery) =>
    request<Pagination<LoginLogRecord>>({ url: '/login-logs', params }),
}

export interface EmailLogQuery {
  page: number
  page_size: number
  keyword?: string
  action?: string
  result?: string
  start_time?: string
  end_time?: string
}

export const emailLogApi = {
  list: (params: EmailLogQuery) =>
    request<Pagination<EmailLogRecord>>({ url: '/email-logs', params }),
}

export const publicApi = {
  geetestRegister: () => request<Record<string, unknown>>({ url: '/geetest/register' }),
  geetestValidate: (payload: GeetestResult) =>
    request({ url: '/geetest/validate', method: 'POST', data: payload }),
  settings: () => request<PublicSettings>({ url: '/settings/public' }),
  dictionaries: (types: string[]) =>
    request<Record<string, DictionaryOption[]>>({
      url: '/dictionaries', params: { types: types.join(',') },
    }),
}

export const settingsApi = {
  group: <T>(group: string) => request<T>({ url: `/settings/${group}` }),
  // 只在小眼睛点开时调用，按需取回敏感项明文。
  revealGroup: (group: string) =>
    request<Record<string, unknown>>({ url: `/settings/${group}/reveal` }),
  saveEmail: (payload: EmailSettings) =>
    request<EmailSettings>({ url: '/settings/email/save', method: 'PUT', data: payload }),
  saveAppearance: (payload: AppearanceSettings) =>
    request<AppearanceSettings>({ url: '/settings/appearance/save', method: 'PUT', data: payload }),
  saveIntroduction: (payload: IntroductionSettings) =>
    request<IntroductionSettings>({ url: '/settings/introduction/save', method: 'PUT', data: payload }),
  saveGithub: (payload: GithubSettings) =>
    request<GithubSettings>({ url: '/settings/github/save', method: 'PUT', data: payload }),
  savePluginSync: (payload: PluginSyncSettings) =>
    request<PluginSyncSettings>({ url: '/settings/plugin-sync/save', method: 'PUT', data: payload }),
  saveRegistry: (payload: RegistrySettings) =>
    request<RegistrySettings>({ url: '/settings/registry/save', method: 'PUT', data: payload }),
  listRegistryTokens: () =>
    request<{ items: RegistryTokenItem[] }>({ url: '/settings/registry/tokens' }),
  createRegistryToken: (payload: { name: string }) =>
    request<{ token: string; item: RegistryTokenItem }>({
      url: '/settings/registry/tokens',
      method: 'POST',
      data: payload,
    }),
  revokeRegistryToken: (id: number) =>
    request<{ id: number }>({ url: `/settings/registry/tokens/${id}`, method: 'DELETE' }),
}

export interface PluginQuery {
  page: number
  page_size: number
  keyword?: string
  source_type?: string
  published?: boolean
}

/** 公开插件首页查询参数，无需登录。 */
export interface RegistryPluginQuery {
  page: number
  page_size: number
  keyword?: string
  sort?: 'all' | 'latest' | 'popular' | 'name'
}

export const registryApi = {
  plugins: (params: RegistryPluginQuery) =>
    request<Pagination<RegistryPlugin>>({ url: '/registry/plugins', params }),
  detail: (pluginId: string) =>
    request<RegistryPlugin | null>({ url: `/registry/plugins/${pluginId}` }),
  stats: () => request<RegistryStats>({ url: '/registry/stats' }),
  // 首页开发文档用：能力目录对匿名访客开放，含中文名、风险等级与说明。
  capabilities: () =>
    request<PluginCapabilityItem[]>({ url: '/registry/capabilities' }),
}

export interface PluginSubmitResult {
  plugin: PluginItem
  version: PluginVersionInfo
}

export const pluginApi = {
  list: (params: PluginQuery) =>
    request<Pagination<PluginItem>>({ url: '/plugins', params }),
  // 我提交过的插件及其最新审核进度。
  mine: (params: { page: number; page_size: number; keyword?: string; review_status?: string }) =>
    request<Pagination<MyPluginItem>>({ url: '/plugins/mine', params }),
  detail: (pluginId: string) =>
    request<PluginDetail>({ url: `/plugins/${pluginId}` }),
  capabilities: () =>
    request<PluginCapabilityItem[]>({ url: '/plugins/capabilities' }),
  submitFromRepo: (payload: PluginRepoSubmitPayload) =>
    request<PluginSubmitResult>({ url: '/plugins/repo', method: 'POST', data: payload }),
  // 探测仓库最新版本：只读清单，不登记、不落库，用于上传前确认。
  probeRepoLatest: (payload: PluginRepoSubmitPayload) =>
    request<PluginRepoProbeResult>({ url: '/plugins/repo/probe', method: 'POST', data: payload }),
  // 检查已登记插件的仓库里是否有新版本，只探测、不提交。
  checkPluginUpdate: (pluginId: string) =>
    request<PluginRepoProbeResult>({ url: `/plugins/${pluginId}/check-update`, method: 'POST' }),
  // 压缩包以原始字节上传，后端按 content-type 识别，不使用表单编码。
  submitPackage: (file: File) =>
    request<PluginSubmitResult>({
      url: '/plugins/package',
      method: 'POST',
      data: file,
      headers: { 'Content-Type': 'application/zip' },
    }),
  // 删除插件：管理员可删任意插件，作者只能删自己提交的。
  deletePlugin: (pluginId: string) =>
    request<PluginDeleteResult>({ url: `/plugins/${pluginId}/delete`, method: 'POST' }),
}

export interface PluginReviewQuery {
  page: number
  page_size: number
  plugin_id?: string
  review_status?: string
  keyword?: string
}

export interface PluginReviewLogQuery {
  page: number
  page_size: number
  plugin_id?: string
  action?: string
}

export const pluginAdminApi = {
  versions: (params: PluginReviewQuery) =>
    request<Pagination<PluginReviewVersion>>({ url: '/plugin_admin/versions', params }),
  approve: (payload: {
    plugin_id: string
    version: string
    granted_capabilities?: string[]
    comment?: string
  }) =>
    request<{ version: PluginReviewVersion; plugin: Record<string, unknown> }>({
      url: '/plugin_admin/versions/approve', method: 'POST', data: payload,
    }),
  reject: (payload: { plugin_id: string; version: string; comment: string }) =>
    request<{ version: PluginReviewVersion; plugin: Record<string, unknown> }>({
      url: '/plugin_admin/versions/reject', method: 'POST', data: payload,
    }),
  publish: (payload: { plugin_id: string; version?: string }) =>
    request<Record<string, unknown>>({
      url: '/plugin_admin/publish', method: 'POST', data: payload,
    }),
  unpublish: (pluginId: string) =>
    request<Record<string, unknown>>({
      url: '/plugin_admin/unpublish', method: 'POST', data: { plugin_id: pluginId },
    }),
  reviewLogs: (params: PluginReviewLogQuery) =>
    request<Pagination<PluginReviewLog>>({ url: '/plugin_admin/review-logs', params }),
  trustedAuthors: (params: {
    page: number
    page_size: number
    keyword?: string
    active?: boolean
  }) =>
    request<Pagination<PluginTrustedAuthor>>({
      url: '/plugin_admin/trusted-authors', params,
    }),
  grantTrust: (payload: { user_id: number; reason?: string }) =>
    request<PluginTrustedAuthor>({
      url: '/plugin_admin/trusted-authors', method: 'POST', data: payload,
    }),
  revokeTrust: (id: number) =>
    request({ url: `/plugin_admin/trusted-authors/${id}/revoke`, method: 'POST' }),
  // 仓库来源插件自动同步：定时任务之外的手动触发入口。
  syncRepos: () =>
    request<{
      scanned: number
      submitted: number
      auto_published: number
      up_to_date: number
      failed: string[]
      checked_at: string
    }>({ url: '/plugin_admin/sync-repos', method: 'POST' }),
  syncStatus: () =>
    request<{
      enabled: boolean
      interval_seconds: number
      batch: number
      last_run_at: string
      result: Record<string, unknown>
    }>({ url: '/plugin_admin/sync-status' }),
}
