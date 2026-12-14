<script setup lang="ts">
import { computed, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import type { KnowledgeBase } from './types'
import { useAuth } from './composables/useAuth'
import { provideKnowledgeBasesStore, useKnowledgeBases } from './composables/useKnowledgeBases'
import Sidebar from './components/Sidebar.vue'
import ErrorToast from './components/ErrorToast.vue'

const LAST_KB_KEY = 'ka_last_kb_id'

const route = useRoute()
const router = useRouter()
const auth = useAuth()
const kb = useKnowledgeBases()
provideKnowledgeBasesStore(kb)

// 登录页等 public 路由绕过 shell，不加载侧栏
const isPublic = computed(() => !!route.meta.public)

// 侧栏高亮从 URL 读取，并同步到 store 与 localStorage
const selectedId = computed(() => (route.params.kbId as string) || '')

watch(
  selectedId,
  (id) => {
    kb.selectedId.value = id
    if (id) {
      try {
        localStorage.setItem(LAST_KB_KEY, id)
      } catch {
        // ignore storage quota errors
      }
    }
  },
  { immediate: true },
)

// 进入受保护页面（含登录后跳转）时自动加载知识库与当前用户信息
watch(
  isPublic,
  (pub) => {
    if (!pub) {
      kb.load()
      auth.fetchMe()
    }
  },
  { immediate: true },
)

const selectKb = (id: string) => {
  if (id && id !== selectedId.value) {
    router.push(`/${id}`)
  }
}

const createKb = async (name: string, description: string) => {
  kb.createForm.value = { name, description }
  const data = await kb.create()
  if (data) {
    router.push(`/${data.id}`)
  }
}

const editKb = async (id: string, name: string, description: string) => {
  await kb.update(id, name, description)
}

const removeKb = async (item: KnowledgeBase) => {
  await kb.remove(item)
  try {
    if (localStorage.getItem(LAST_KB_KEY) === item.id) {
      localStorage.removeItem(LAST_KB_KEY)
    }
  } catch {
    // ignore
  }
  if (selectedId.value === item.id) {
    const nextKb = kb.knowledgeBases.value[0]
    router.replace(nextKb ? `/${nextKb.id}` : '/')
  }
}

const handleLogout = () => {
  auth.logout()
  router.replace('/login')
}
</script>

<template>
  <a-config-provider
    :theme="{
      token: {
        colorPrimary: '#161615',
        colorPrimaryHover: '#343431',
        colorPrimaryActive: '#000000',
        colorLink: '#161615',
        colorLinkHover: '#575652',
        colorTextBase: '#161615',
        colorBgContainer: '#ffffff',
        colorBorder: '#e2e1dc',
        colorBorderSecondary: '#ecebe6',
        borderRadius: 6,
        fontFamily:
          '\'IBM Plex Sans\', -apple-system, BlinkMacSystemFont, \'PingFang SC\', \'Hiragino Sans GB\', \'Noto Sans SC\', \'Microsoft YaHei\', sans-serif',
      },
    }"
  >
    <ErrorToast />
    <main v-if="isPublic" class="public-view">
      <router-view />
    </main>
    <main v-else class="shell">
      <Sidebar
        :knowledgeBases="kb.knowledgeBases.value"
        :filtered="kb.filtered.value"
        :selectedId="selectedId"
        :loading="kb.loading.value"
        :creating="kb.creating.value"
        :updating="kb.updating.value"
        :kbSearch="kb.kbSearch.value"
        :username="auth.username.value"
        @update:kbSearch="(v: string) => (kb.kbSearch.value = v)"
        @select="selectKb"
        @create="createKb"
        @edit="editKb"
        @remove="removeKb"
        @refresh="kb.load"
        @logout="handleLogout"
      />

      <section class="workspace" :class="{ 'workspace-qa': $route.name === 'workspace' }">
        <router-view />
      </section>
    </main>
  </a-config-provider>
</template>

<style scoped>
.public-view {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
  background: var(--paper-bg);
}
</style>
