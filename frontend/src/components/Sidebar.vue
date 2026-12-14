<script setup lang="ts">
import { onMounted, ref } from 'vue'
import {
  DatabaseOutlined,
  DeleteOutlined,
  EditOutlined,
  LogoutOutlined,
  MenuOutlined,
  PlusOutlined,
  ReloadOutlined,
  UserOutlined,
} from '@ant-design/icons-vue'
import type { KnowledgeBase } from '../types'

interface HealthResponse {
  status: string
  checks: Record<string, string>
}

defineProps<{
  knowledgeBases: KnowledgeBase[]
  filtered: KnowledgeBase[]
  selectedId: string
  loading: boolean
  creating: boolean
  updating: boolean
  kbSearch: string
  username: string
}>()

const emit = defineEmits<{
  'update:kbSearch': [value: string]
  select: [id: string]
  create: [name: string, description: string]
  edit: [id: string, name: string, description: string]
  remove: [item: KnowledgeBase]
  refresh: []
  logout: []
}>()

const createModalOpen = ref(false)
const formName = ref('')
const formDesc = ref('')

const editModalOpen = ref(false)
const editTargetId = ref('')
const editName = ref('')
const editDesc = ref('')

const sidebarOpen = ref(false)

const health = ref<HealthResponse | null>(null)
const healthLoading = ref(false)

const loadHealth = async () => {
  healthLoading.value = true
  try {
    const resp = await fetch('/health')
    if (resp.ok) {
      health.value = await resp.json()
    } else {
      health.value = { status: 'degraded', checks: { server: `HTTP ${resp.status}` } }
    }
  } catch {
    health.value = { status: 'degraded', checks: { server: 'unreachable' } }
  } finally {
    healthLoading.value = false
  }
}

onMounted(() => {
  loadHealth()
})

const openCreate = () => {
  formName.value = ''
  formDesc.value = ''
  createModalOpen.value = true
}

const handleCreate = () => {
  if (!formName.value.trim()) return
  emit('create', formName.value.trim(), formDesc.value.trim())
  createModalOpen.value = false
}

const openEdit = (item: KnowledgeBase) => {
  editTargetId.value = item.id
  editName.value = item.name
  editDesc.value = item.description || ''
  editModalOpen.value = true
}

const handleEdit = () => {
  if (!editTargetId.value || !editName.value.trim()) return
  emit('edit', editTargetId.value, editName.value.trim(), editDesc.value.trim())
  editModalOpen.value = false
}

const selectKb = (id: string) => {
  emit('select', id)
  sidebarOpen.value = false
}

const checkLabelMap: Record<string, string> = {
  database: '数据库',
  chromadb: '向量库',
  llm: '模型服务',
  server: '后端服务',
}
</script>

<template>
  <!-- 移动端汉堡按钮 -->
  <button class="sidebar-toggle" @click="sidebarOpen = !sidebarOpen" aria-label="菜单">
    <MenuOutlined />
  </button>

  <!-- 移动端遮罩 -->
  <div v-if="sidebarOpen" class="sidebar-overlay" @click="sidebarOpen = false" />

  <aside class="sidebar" :class="{ open: sidebarOpen }">
    <div class="brand">
      <div class="brand-mark"><DatabaseOutlined /></div>
      <div class="brand-text">
        <h1>Knowledge Agent</h1>
      </div>
    </div>

    <section class="kb-list">
      <div class="section-line">
        <span>知识库</span>
        <div class="section-line-actions">
          <a-tooltip title="新建知识库">
            <a-button type="text" size="small" @click="openCreate">
              <template #icon><PlusOutlined /></template>
            </a-button>
          </a-tooltip>
          <a-tooltip title="刷新列表">
            <a-button type="text" size="small" @click="emit('refresh')">
              <template #icon><ReloadOutlined /></template>
            </a-button>
          </a-tooltip>
        </div>
      </div>

      <a-input
        v-if="knowledgeBases.length > 3"
        :value="kbSearch"
        placeholder="搜索知识库…"
        allow-clear
        size="small"
        class="kb-search"
        @update:value="emit('update:kbSearch', $event)"
      />

      <a-spin :spinning="loading">
        <div
          v-for="item in filtered"
          :key="item.id"
          class="kb-item"
          :class="{ active: item.id === selectedId }"
          @click="selectKb(item.id)"
        >
          <div class="kb-item-main">
            <span>{{ item.name }}</span>
            <small v-if="item.description">{{ item.description }}</small>
          </div>
          <div class="kb-item-actions" @click.stop>
            <a-tooltip title="编辑">
              <a-button
                size="small"
                type="text"
                class="kb-action-btn"
                @click="openEdit(item)"
              >
                <template #icon><EditOutlined /></template>
              </a-button>
            </a-tooltip>
            <a-popconfirm
              title="删除这个知识库？所有文档和索引数据都会被清除。"
              ok-text="确认删除"
              cancel-text="取消"
              ok-type="danger"
              @confirm.stop="emit('remove', item)"
              @cancel.stop
            >
              <a-button size="small" type="text" danger class="kb-action-btn kb-delete-btn" @click.stop>
                <template #icon><DeleteOutlined /></template>
              </a-button>
            </a-popconfirm>
          </div>
        </div>
        <a-empty v-if="!knowledgeBases.length" description="暂无知识库" />
        <a-empty v-else-if="!filtered.length" description="无匹配结果" />
      </a-spin>
    </section>

    <footer class="sidebar-footer">
      <a-popover trigger="click" placement="topLeft" @openChange="(open: boolean) => open && loadHealth()">
        <template #content>
          <div class="health-popover">
            <div class="health-popover-head">
              <span>系统状态</span>
              <a-button type="text" size="small" :loading="healthLoading" @click="loadHealth">
                <template #icon><ReloadOutlined /></template>
              </a-button>
            </div>
            <div v-if="health" class="health-checks">
              <div v-for="(val, key) in health.checks" :key="key" class="health-check-row">
                <span class="health-check-name">{{ checkLabelMap[key] || key }}</span>
                <span class="health-check-val" :class="{ ok: val === 'ok', err: val !== 'ok' }">
                  {{ val === 'ok' ? '正常' : val }}
                </span>
              </div>
            </div>
            <div v-else class="health-empty">检测中…</div>
          </div>
        </template>
        <button type="button" class="sidebar-health-btn">
          <span
            class="health-dot"
            :class="{
              ok: health?.status === 'ok',
              degraded: health && health.status !== 'ok',
            }"
          />
          <span>
            {{ !health ? '状态检测中' : health.status === 'ok' ? '系统正常' : '部分服务异常' }}
          </span>
        </button>
      </a-popover>

      <div class="sidebar-account">
        <div class="sidebar-user">
          <UserOutlined />
          <span>{{ username || 'admin' }}</span>
        </div>
        <a-tooltip title="退出登录">
          <a-button type="text" size="small" class="sidebar-logout-btn" @click="emit('logout')">
            <template #icon><LogoutOutlined /></template>
          </a-button>
        </a-tooltip>
      </div>
    </footer>

    <a-modal
      v-model:open="createModalOpen"
      title="新建知识库"
      ok-text="新建"
      cancel-text="取消"
      :confirm-loading="creating"
      @ok="handleCreate"
    >
      <a-input
        v-model:value="formName"
        placeholder="知识库名称"
        style="margin-bottom: 12px"
        @press-enter="handleCreate"
      />
      <a-textarea
        v-model:value="formDesc"
        placeholder="描述（可选）"
        :rows="2"
      />
    </a-modal>

    <a-modal
      v-model:open="editModalOpen"
      title="编辑知识库"
      ok-text="保存"
      cancel-text="取消"
      :confirm-loading="updating"
      @ok="handleEdit"
    >
      <a-input
        v-model:value="editName"
        placeholder="知识库名称"
        style="margin-bottom: 12px"
        @press-enter="handleEdit"
      />
      <a-textarea
        v-model:value="editDesc"
        placeholder="描述（可选）"
        :rows="2"
      />
    </a-modal>
  </aside>
</template>
