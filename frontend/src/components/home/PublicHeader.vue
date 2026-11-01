<script setup lang="ts">
/**
 * 公开页顶栏：插件库首页与开发文档页共用。
 *
 * 两页在同一个公开站点里，顶栏必须完全一致，所以抽成组件而不是各写一份。
 * active 决定当前高亮项：首页用页内锚点（#plugins / #about），
 * 文档页则退回首页链接，避免在没有对应锚点的页面里点出 404。
 */
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { Boxes, LogIn, Moon, Sun } from 'lucide-vue-next'
import { useAuth } from '../../composables/useAuth'
import { useTheme } from '../../composables/useTheme'

withDefaults(defineProps<{ active?: 'market' | 'develop' }>(), { active: 'market' })

const router = useRouter()
const auth = useAuth()
const theme = useTheme()

const loggedIn = computed(() => Boolean(auth.state.user))

function enterConsole() {
  router.push(loggedIn.value ? '/dashboard' : '/login')
}
</script>

<template>
  <header class="home-nav">
    <div class="home-nav-inner">
      <RouterLink class="home-brand" to="/">
        <img src="/napcat-logo.png" alt="PlugHub 插件库" />
        <div>
          <strong>PlugHub 插件库</strong>
          <span>PLUGHUB</span>
        </div>
      </RouterLink>

      <nav class="home-nav-links">
        <a v-if="active === 'market'" class="active" href="#plugins">插件市场</a>
        <RouterLink v-else to="/">插件市场</RouterLink>
        <a v-if="active === 'market'" href="#about">关于</a>
        <RouterLink v-else to="/#about">关于</RouterLink>
        <RouterLink to="/develop" :class="{ active: active === 'develop' }">开发文档</RouterLink>
      </nav>

      <div class="home-nav-actions">
        <button
          type="button"
          class="home-icon-button"
          :title="theme.state.dark ? '切换亮色模式' : '切换暗色模式'"
          @click="theme.toggleDark"
        >
          <Sun v-if="theme.state.dark" :size="18" />
          <Moon v-else :size="18" />
        </button>
        <button type="button" class="home-cta" @click="enterConsole">
          <LogIn v-if="!loggedIn" :size="16" />
          <Boxes v-else :size="16" />
          {{ loggedIn ? '进入控制台' : '登录 / 注册' }}
        </button>
      </div>
    </div>
  </header>
</template>
