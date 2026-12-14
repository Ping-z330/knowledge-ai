import { nextTick, ref, watch, type Ref } from 'vue'
import { message } from 'ant-design-vue'
import type { Conversation, ConversationMessage, RagStrategy } from '../types'
import { api } from '../utils/api'
import { useQA } from './useQA'

let convIdCounter = 0
function nextConvId() {
  convIdCounter++
  return `conv-${Date.now()}-${convIdCounter}`
}

export function useConversation(
  selectedKnowledgeBaseId: Ref<string>,
  indexedCount: Ref<number>,
  topK: Ref<number>,
  strategy: Ref<RagStrategy>,
  enableWebSearch: Ref<boolean>,
) {
  const qa = useQA(selectedKnowledgeBaseId, indexedCount)

  watch(topK, (v) => { qa.topK.value = v }, { immediate: true })
  watch(strategy, (v) => { qa.strategy.value = v }, { immediate: true })
  watch(enableWebSearch, (v) => { qa.enableWebSearch.value = v }, { immediate: true })

  const conversation = ref<ConversationMessage[]>([])
  const input = ref('')
  const messagesRef = ref<HTMLElement | null>(null)
  const conversationId = ref('')
  const conversations = ref<Conversation[]>([])
  const loadingConversations = ref(false)

  function scrollToBottom() {
    nextTick(() => {
      const el = messagesRef.value
      if (el) el.scrollTop = el.scrollHeight
    })
  }

  watch([conversation, qa.streamingAnswer], () => scrollToBottom(), { deep: true })

  function buildHistory(messages: ConversationMessage[] = conversation.value): { role: string; content: string }[] {
    return messages.slice(-10).map((m) => ({ role: m.role, content: m.content }))
  }

  const loadConversations = async () => {
    const kbId = selectedKnowledgeBaseId.value
    if (!kbId) return
    loadingConversations.value = true
    try {
      const { data } = await api.get<Conversation[]>(
        `/knowledge-bases/${kbId}/conversations`,
      )
      conversations.value = data
    } catch {
      conversations.value = []
    } finally {
      loadingConversations.value = false
    }
  }

  const loadConversation = async (convId: string) => {
    const kbId = selectedKnowledgeBaseId.value
    if (!kbId || !convId) return
    try {
      const { data } = await api.get<Conversation>(
        `/knowledge-bases/${kbId}/conversations/${convId}`,
      )
      conversationId.value = convId
      const interleaved: ConversationMessage[] = []
      for (const qaItem of data.messages || []) {
        interleaved.push({
          id: qaItem.id + '_q',
          role: 'user',
          content: qaItem.question,
          sources: [],
          rating: null,
          answerId: '',
          created_at: qaItem.created_at,
        })
        interleaved.push({
          id: qaItem.id,
          role: 'assistant',
          content: qaItem.answer,
          sources: qaItem.sources,
          rating: qaItem.rating,
          answerId: qaItem.id,
          created_at: qaItem.created_at,
        })
      }
      conversation.value = interleaved
    } catch {
      // conversation not found — start fresh
    }
  }

  // KB 切换时重置并自动恢复最近对话
  watch(
    selectedKnowledgeBaseId,
    async (kbId) => {
      qa.stopStreaming()
      conversation.value = []
      conversationId.value = ''
      if (!kbId) return
      await loadConversations()
      const latest = conversations.value[0]
      if (latest) {
        await loadConversation(latest.id)
      }
    },
    { immediate: true },
  )

  const ensureConversation = async () => {
    if (conversationId.value) return
    const kbId = selectedKnowledgeBaseId.value
    if (!kbId) return
    try {
      const { data } = await api.post<Conversation>(
        `/knowledge-bases/${kbId}/conversations`,
      )
      conversationId.value = data.id
    } catch {
      // ignore
    }
  }

  const _runQuestion = async (question: string, historyForCall: { role: string; content: string }[], isFirstTurn: boolean) => {
    qa.question.value = question
    const convId = conversationId.value
    await qa.askQuestion(historyForCall, convId)

    const answerText = qa.answer.value?.answer || qa.streamingAnswer.value || ''
    const sources =
      qa.answer.value?.sources ||
      qa.retrievalResults.value.map((r, i) => ({
        citation: i + 1,
        vector_id: r.vector_id,
        text: r.text,
        score: r.score,
        metadata: r.metadata,
      }))

    if (answerText) {
      const assistantMsg: ConversationMessage = {
        id: nextConvId(),
        role: 'assistant',
        content: answerText,
        sources,
        answerId: qa.currentAnswerId.value,
        rating: null,
        created_at: new Date().toISOString(),
      }
      conversation.value = [...conversation.value, assistantMsg]
    }

    if (conversationId.value) {
      const kbId = selectedKnowledgeBaseId.value
      const currentConv = conversations.value.find((c) => c.id === conversationId.value)
      if (isFirstTurn || !currentConv?.title) {
        try {
          await api.patch(`/knowledge-bases/${kbId}/conversations/${conversationId.value}`, {
            title: question.slice(0, 40),
          })
        } catch {
          // ignore
        }
      }
      await loadConversations()
    }
  }

  const ask = async () => {
    const question = input.value.trim()
    if (!selectedKnowledgeBaseId.value || !question) return
    if (indexedCount.value === 0) return

    const isFirstTurn = conversation.value.length === 0
    await ensureConversation()

    const userMsg: ConversationMessage = {
      id: nextConvId(),
      role: 'user',
      content: question,
      sources: [],
      rating: null,
      answerId: '',
      created_at: new Date().toISOString(),
    }
    conversation.value = [...conversation.value, userMsg]
    input.value = ''

    await _runQuestion(question, buildHistory(), isFirstTurn)
  }

  const regenerate = async (assistantMessageId: string) => {
    if (qa.asking.value || !selectedKnowledgeBaseId.value || indexedCount.value === 0) return
    const idx = conversation.value.findIndex((m) => m.id === assistantMessageId)
    if (idx <= 0) return
    // 找到紧邻该回答之前的用户问题
    let userIdx = idx - 1
    while (userIdx >= 0 && conversation.value[userIdx].role !== 'user') {
      userIdx--
    }
    if (userIdx < 0) return
    const question = conversation.value[userIdx].content
    // 截断至该用户问题（移除旧回答），重新生成
    const truncated = conversation.value.slice(0, userIdx + 1)
    conversation.value = truncated
    await ensureConversation()
    await _runQuestion(question, buildHistory(truncated), userIdx === 0)
  }

  const renameConversation = async (convId: string, title: string) => {
    const kbId = selectedKnowledgeBaseId.value
    const cleanTitle = title.trim()
    if (!kbId || !convId || !cleanTitle) return
    try {
      await api.patch(`/knowledge-bases/${kbId}/conversations/${convId}`, {
        title: cleanTitle,
      })
      conversations.value = conversations.value.map((c) =>
        c.id === convId ? { ...c, title: cleanTitle } : c,
      )
      message.success('已重命名对话')
    } catch {
      message.error('重命名失败')
    }
  }

  const clear = () => {
    qa.stopStreaming()
    conversation.value = []
    conversationId.value = ''
    qa.questionError.value = ''
    loadConversations()
  }

  const updateLocalRating = (answerId: string, rating: number) => {
    const msg = conversation.value.find((m) => m.answerId === answerId)
    if (msg) msg.rating = rating
  }

  return {
    conversation,
    input,
    messagesRef,
    asking: qa.asking,
    streaming: qa.streaming,
    streamingAnswer: qa.streamingAnswer,
    questionError: qa.questionError,
    strategyUsed: qa.strategyUsed,
    agenticStatus: qa.agenticStatus,
    agenticRounds: qa.agenticRounds,
    agenticScore: qa.agenticScore,
    agenticSubQueries: qa.agenticSubQueries,
    agenticSubQueryTraces: qa.agenticSubQueryTraces,
    conversationId,
    conversations,
    loadingConversations,
    loadConversations,
    loadConversation,
    ask,
    stop: qa.stopStreaming,
    regenerate,
    renameConversation,
    clear,
    updateLocalRating,
  }
}
