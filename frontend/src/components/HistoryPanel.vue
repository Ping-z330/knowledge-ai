<script setup lang="ts">
import { ref } from 'vue'
import {
  DeleteOutlined,
  EditOutlined,
  MessageOutlined,
  ReloadOutlined,
} from '@ant-design/icons-vue'
import type { Conversation } from '../types'
import { formatDate } from '../utils/format'

defineProps<{
  conversations: Conversation[]
  loading: boolean
  conversationId: string
}>()

const emit = defineEmits<{
  select: [item: Conversation]
  rename: [convId: string, title: string]
  delete: [item: Conversation]
  refresh: []
  newConversation: []
}>()

const renameModalOpen = ref(false)
const renameTargetId = ref('')
const renameTitle = ref('')

const openRename = (conv: Conversation) => {
  renameTargetId.value = conv.id
  renameTitle.value = conv.title || ''
  renameModalOpen.value = true
}

const confirmRename = () => {
  if (!renameTargetId.value || !renameTitle.value.trim()) return
  emit('rename', renameTargetId.value, renameTitle.value.trim())
  renameModalOpen.value = false
}
</script>

<template>
  <div class="history-block history-block-tab">
    <div class="history-head">
      <span class="history-count">{{ conversations.length }} 个对话</span>
      <a-tooltip title="刷新">
        <a-button size="small" type="text" @click="emit('refresh')">
          <template #icon><ReloadOutlined /></template>
        </a-button>
      </a-tooltip>
    </div>

    <a-spin :spinning="loading">
      <div class="history-list">
        <article
          v-for="conv in conversations"
          :key="conv.id"
          class="history-row"
          :class="{ active: conv.id === conversationId }"
          @click="emit('select', conv)"
        >
          <div class="history-main">
            <MessageOutlined />
            <div>
              <h5>{{ conv.title || '新对话' }}</h5>
              <small>{{ formatDate(conv.updated_at || conv.created_at) }}</small>
            </div>
          </div>
          <div class="history-row-actions" @click.stop>
            <a-tooltip title="重命名">
              <a-button size="small" type="text" @click="openRename(conv)">
                <template #icon><EditOutlined /></template>
              </a-button>
            </a-tooltip>
            <a-popconfirm title="删除这段对话？" @confirm.stop="emit('delete', conv)">
              <a-button size="small" type="text" danger @click.stop>
                <template #icon><DeleteOutlined /></template>
              </a-button>
            </a-popconfirm>
          </div>
        </article>

        <a-empty v-if="!conversations.length" description="暂无对话" />
      </div>
    </a-spin>

    <a-modal
      v-model:open="renameModalOpen"
      title="重命名对话"
      ok-text="保存"
      cancel-text="取消"
      @ok="confirmRename"
    >
      <a-input
        v-model:value="renameTitle"
        placeholder="对话标题"
        @press-enter="confirmRename"
      />
    </a-modal>
  </div>
</template>

<style scoped>
.history-count {
  font-family: var(--font-mono);
  font-size: 12px;
  color: var(--ink-muted);
}

.history-row-actions {
  display: flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
}

.history-row.active {
  background: var(--paper-subtle);
  border-color: var(--ink-primary);
}
</style>
