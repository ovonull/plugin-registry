/** 插件 README 的 Markdown 渲染。

README 来自插件作者，属于不可信内容：先转 HTML，再用 DOMPurify 按白名单过滤，
去掉 script、事件属性、javascript:/data: 链接等，避免详情弹窗里执行作者塞进来的代码。
安全协议只放行 http(s)、mailto 和相对路径；外链统一补 noopener noreferrer。

hook 在模块初始化时挂一次，不在每次渲染时增删，避免并发渲染互相干扰。
 */

import { marked } from 'marked'
import DOMPurify from 'dompurify'

const SAFE_URI = /^(https?:|mailto:|\/|\.\/|\.\.\/|#)/i

DOMPurify.addHook('uponSanitizeAttribute', (_node, data) => {
  if (
    (data.attrName === 'src' || data.attrName === 'href') &&
    data.attrValue &&
    !SAFE_URI.test(data.attrValue.trim())
  ) {
    data.keepAttr = false
  }
})

/** 把 Markdown 正文转成可以安全放进 v-html 的 HTML。 */
export function renderMarkdown(source: string): string {
  if (!source.trim()) return ''
  const rawHtml = marked.parse(source, { async: false }) as string
  const clean = DOMPurify.sanitize(rawHtml, {
    USE_PROFILES: { html: true },
    FORBID_TAGS: ['style', 'iframe', 'form', 'input', 'svg', 'math'],
    FORBID_ATTR: ['style', 'srcset'],
  })
  // 过滤后再补链接属性，避免作者自带的 target/rel 被放行。
  return clean.replace(/<a\s/gi, '<a target="_blank" rel="noopener noreferrer" ')
}
