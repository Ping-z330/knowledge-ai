<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { FolderOpenOutlined } from '@ant-design/icons-vue'
import { useKnowledgeBasesStore } from '../composables/useKnowledgeBases'
import { useDocuments } from '../composables/useDocuments'
import { useQA } from '../composables/useQA'
import { useConversation } from '../composables/useConversation'
import DebugPanel from '../components/DebugPanel.vue'
import { api } from '../utils/api'
import type { Conversation, RagStrategy } from '../types'

const route = useRoute()
const router = useRouter()
const kbStore = useKnowledgeBasesStore()

const kbId = computed(() => (route.params.kbId as string) || '')
const currentKb = computed(() =>
  kbStore.knowledgeBases.value.find((item) => item.id === kbId.value) ?? null,
)

const docs = useDocuments(kbId)
const qa = useQA(kbId, docs.indexedCount)

const topK = ref(5)
const strategy = ref<RagStrategy>('auto')
const enableWebSearch = ref(false)

const conv = useConversation(kbId, docs.indexedCount, topK, strategy, enableWebSearch)

watch(
  () => route.params.kbId,
  async (id) => {
    if (!id) return
    await docs.load()
  },
  { immediate: true },
)

const selectConversation = (item: Conversation) => {
  conv.loadConversation(item.id)
  qa.qaActiveTab.value = 'conversation'
}

const newConversation = () => {
  conv.clear()
  qa.qaActiveTab.value = 'conversation'
}

const deleteConversation = async (item: Conversation) => {
  const kbIdVal = kbId.value
  if (!kbIdVal) return
  try {
    await api.delete(`/knowledge-bases/${kbIdVal}/conversations/${item.id}`)
    if (conv.conversationId.value === item.id) {
      conv.clear()
    } else {
      conv.loadConversations()
    }
  } catch {
    // ignore
  }
}

onUnmounted(() => {
  conv.stop()
  docs.stopPolling()
})
</script>

<template>
  <header class="workspace-nav">
    <div class="workspace-nav-left">
      <strong class="workspace-kb-name">{{ currentKb?.name || '知识库' }}</strong>
      <span class="workspace-nav-sep">/</span>
      <span class="workspace-nav-title">对话</span>
    </div>

    <div class="workspace-nav-right">
      <a-button type="default" size="small" @click="router.push(`/${kbId}/documents`)">
        <template #icon><FolderOpenOutlined /></template>
        文档
        <span v-if="docs.documentTotal.value > 0" class="nav-count-badge">
          {{ docs.documentTotal.value }}
        </span>
      </a-button>
    </div>
  </header>

  <DebugPanel
    :selectedKnowledgeBaseId="kbId"
    :indexedCount="docs.indexedCount.value"
    :qaActiveTab="qa.qaActiveTab.value"
    :conversation="conv.conversation.value"
    :convInput="conv.input.value"
    :convAsking="conv.asking.value"
    :convStreaming="conv.streaming.value"
    :convStreamingAnswer="conv.streamingAnswer.value"
    :convQuestionError="conv.questionError.value"
    :convMessagesRef="conv.messagesRef.value"
    :topK="topK"
    :strategy="strategy"
    :strategyUsed="conv.strategyUsed.value"
    :enableWebSearch="enableWebSearch"
    :agenticStatus="conv.agenticStatus.value"
    :agenticRounds="conv.agenticRounds.value"
    :agenticScore="conv.agenticScore.value"
    :agenticSubQueries="conv.agenticSubQueries.value"
    :agenticSubQueryTraces="conv.agenticSubQueryTraces.value"
    :conversations="conv.conversations.value"
    :conversationId="conv.conversationId.value"
    :loadingConversations="conv.loadingConversations.value"
    @update:qaActiveTab="(v: string) => (qa.qaActiveTab.value = v)"
    @update:strategy="(v: RagStrategy) => (strategy = v)"
    @update:enableWebSearch="(v: boolean) => (enableWebSearch = v)"
    @selectConversation="selectConversation"
    @renameConversation="conv.renameConversation"
    @deleteConversation="deleteConversation"
    @refreshConversations="conv.loadConversations"
    @update:convInput="(v: string) => (conv.input.value = v)"
    @update:topK="(v: number) => (topK = v)"
    @convAsk="conv.ask"
    @convStop="conv.stop"
    @convRegenerate="conv.regenerate"
    @convClear="conv.clear"
    @convSubmitRating="(id: string, r: number) => conv.updateLocalRating(id, r)"
    @convSwitchConversation="(id: string) => conv.loadConversation(id)"
    @convNewConversation="newConversation"
    @convDeleteConversation="(id: string) => deleteConversation({ id } as Conversation)"
    @goDocuments="router.push(`/${kbId}/documents`)"
  />
</template>
