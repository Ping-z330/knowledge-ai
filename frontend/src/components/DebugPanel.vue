<script setup lang="ts">
import { computed, defineAsyncComponent, ref, watch } from 'vue'
import { FileTextOutlined, PlusOutlined } from '@ant-design/icons-vue'
import type { AnswerSource, Conversation, ConversationMessage, RagStrategy, SubQueryTrace } from '../types'
import { extractCitedIds } from '../utils/citations'
import SourceDrawer from './SourceDrawer.vue'

const HistoryPanel = defineAsyncComponent(() => import('./HistoryPanel.vue'))
const ConversationPanel = defineAsyncComponent(() => import('./ConversationPanel.vue'))

const props = defineProps<{
  selectedKnowledgeBaseId: string
  indexedCount: number
  qaActiveTab: string
  conversation: ConversationMessage[]
  convInput: string
  convAsking: boolean
  convStreaming: boolean
  convStreamingAnswer: string
  convQuestionError: string
  convMessagesRef: HTMLElement | null
  topK: number
  strategy: RagStrategy
  strategyUsed: 'standard' | 'agentic' | ''
  enableWebSearch: boolean
  agenticStatus: string
  agenticRounds: number
  agenticScore: number | null
  agenticSubQueries: string[]
  agenticSubQueryTraces: SubQueryTrace[]
  conversations: Conversation[]
  conversationId: string
  loadingConversations: boolean
}>()

const emit = defineEmits<{
  'update:qaActiveTab': [value: string]
  'update:strategy': [value: RagStrategy]
  'update:enableWebSearch': [value: boolean]
  selectConversation: [item: Conversation]
  renameConversation: [convId: string, title: string]
  deleteConversation: [item: Conversation]
  refreshConversations: []
  'update:convInput': [value: string]
  'update:topK': [value: number]
  convAsk: []
  convStop: []
  convRegenerate: [messageId: string]
  convClear: []
  convSubmitRating: [answerId: string, rating: number]
  convSwitchConversation: [convId: string]
  convNewConversation: []
  convDeleteConversation: [convId: string]
  goDocuments: []
}>()

// 右侧引用来源抽屉状态
const drawerOpen = ref(false)
const drawerSources = ref<AnswerSource[]>([])
const drawerCitedIds = ref<Set<number>>(new Set())
const drawerActiveCitation = ref<number | null>(null)

const latestSourcesMessage = computed(() => {
  for (let i = props.conversation.length - 1; i >= 0; i--) {
    const msg = props.conversation[i]
    if (msg.role === 'assistant' && msg.sources.length > 0) return msg
  }
  return null
})

const openSources = (msg: ConversationMessage, citation: number | null) => {
  drawerSources.value = msg.sources
  drawerCitedIds.value = extractCitedIds(msg.content || '')
  drawerActiveCitation.value = citation
  drawerOpen.value = true
}

const toggleLatestSources = () => {
  if (drawerOpen.value) {
    drawerOpen.value = false
    return
  }
  if (latestSourcesMessage.value) {
    openSources(latestSourcesMessage.value, null)
  }
}

// 切换知识库或清空对话时自动关闭抽屉
watch(
  () => [props.selectedKnowledgeBaseId, props.conversationId],
  () => {
    drawerOpen.value = false
    drawerSources.value = []
    drawerActiveCitation.value = null
  },
)
</script>

<template>
  <div class="qa-shell" :class="{ 'has-drawer': drawerOpen }">
    <section class="panel qa-panel">
      <a-tabs
        :activeKey="qaActiveTab"
        class="qa-tabs"
        @update:activeKey="emit('update:qaActiveTab', $event)"
      >
        <template #rightExtra>
          <div class="qa-tabs-extra">
            <a-button
              v-if="latestSourcesMessage"
              size="small"
              :type="drawerOpen ? 'primary' : 'default'"
              @click="toggleLatestSources"
            >
              <template #icon><FileTextOutlined /></template>
              来源
            </a-button>
            <a-button size="small" @click="emit('convNewConversation')">
              <template #icon><PlusOutlined /></template>
              新对话
            </a-button>
          </div>
        </template>

        <a-tab-pane key="conversation" tab="对话">
          <ConversationPanel
            :selectedKnowledgeBaseId="selectedKnowledgeBaseId"
            :indexedCount="indexedCount"
            :conversation="conversation"
            :input="convInput"
            :asking="convAsking"
            :streaming="convStreaming"
            :streamingAnswer="convStreamingAnswer"
            :questionError="convQuestionError"
            :messagesRef="convMessagesRef"
            :topK="topK"
            :strategy="strategy"
            :strategyUsed="strategyUsed"
            :enableWebSearch="enableWebSearch"
            :agenticStatus="agenticStatus"
            :agenticRounds="agenticRounds"
            :agenticScore="agenticScore"
            :agenticSubQueries="agenticSubQueries"
            :agenticSubQueryTraces="agenticSubQueryTraces"
            @update:input="(v: string) => emit('update:convInput', v)"
            @update:topK="(v: number) => emit('update:topK', v)"
            @update:strategy="(v: RagStrategy) => emit('update:strategy', v)"
            @update:enableWebSearch="(v: boolean) => emit('update:enableWebSearch', v)"
            @ask="emit('convAsk')"
            @stop="emit('convStop')"
            @regenerate="(id: string) => emit('convRegenerate', id)"
            @clear="emit('convClear')"
            @submitRating="(id: string, r: number) => emit('convSubmitRating', id, r)"
            @openSources="openSources"
            @goDocuments="emit('goDocuments')"
          />
        </a-tab-pane>

        <a-tab-pane key="history" tab="对话记录">
          <HistoryPanel
            :conversations="conversations"
            :loading="loadingConversations"
            :conversationId="conversationId"
            @select="(conv: Conversation) => emit('selectConversation', conv)"
            @rename="(id: string, title: string) => emit('renameConversation', id, title)"
            @delete="(conv: Conversation) => emit('deleteConversation', conv)"
            @refresh="emit('refreshConversations')"
            @newConversation="emit('convNewConversation')"
          />
        </a-tab-pane>
      </a-tabs>
    </section>

    <SourceDrawer
      :open="drawerOpen"
      :sources="drawerSources"
      :citedIds="drawerCitedIds"
      :activeCitation="drawerActiveCitation"
      @close="drawerOpen = false"
    />
  </div>
</template>
