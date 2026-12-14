<script setup lang="ts">
import { nextTick, ref, watch } from 'vue'
import { message } from 'ant-design-vue'
import {
  BorderOutlined,
  CheckOutlined,
  CopyOutlined,
  DislikeOutlined,
  FileTextOutlined,
  GlobalOutlined,
  LikeOutlined,
  ReloadOutlined,
  SendOutlined,
  SettingOutlined,
  UploadOutlined,
} from '@ant-design/icons-vue'
import type { ConversationMessage, RagStrategy, SubQueryTrace } from '../types'
import { extractCitedIds, renderAnswerWithCitations } from '../utils/citations'
import { api } from '../utils/api'

const props = defineProps<{
  selectedKnowledgeBaseId: string
  indexedCount: number
  conversation: ConversationMessage[]
  input: string
  asking: boolean
  streaming: boolean
  streamingAnswer: string
  questionError: string
  messagesRef: HTMLElement | null
  topK: number
  strategy: RagStrategy
  strategyUsed: 'standard' | 'agentic' | ''
  enableWebSearch: boolean
  agenticStatus: string
  agenticRounds: number
  agenticScore: number | null
  agenticSubQueries: string[]
  agenticSubQueryTraces: SubQueryTrace[]
}>()

const emit = defineEmits<{
  'update:input': [value: string]
  'update:topK': [value: number]
  'update:strategy': [value: RagStrategy]
  'update:enableWebSearch': [value: boolean]
  ask: []
  stop: []
  regenerate: [messageId: string]
  clear: []
  submitRating: [answerId: string, rating: number]
  openSources: [msg: ConversationMessage, citation: number | null]
  goDocuments: []
}>()

const copiedId = ref('')
const localMessagesRef = ref<HTMLElement | null>(null)

watch(
  () => [props.conversation.length, props.streamingAnswer],
  () => {
    nextTick(() => {
      if (localMessagesRef.value) {
        localMessagesRef.value.scrollTop = localMessagesRef.value.scrollHeight
      }
    })
  },
)

const citedCount = (msg: ConversationMessage) => {
  if (!msg.sources.length) return 0
  const used = extractCitedIds(msg.content || '')
  return used.size > 0
    ? msg.sources.filter((s) => used.has(s.citation)).length
    : msg.sources.length
}

const copyAnswer = async (msg: ConversationMessage) => {
  try {
    await navigator.clipboard.writeText(msg.content)
    copiedId.value = msg.id
    message.success('已复制到剪贴板')
    setTimeout(() => {
      if (copiedId.value === msg.id) copiedId.value = ''
    }, 1800)
  } catch {
    message.error('复制失败')
  }
}

const submitRating = async (answerId: string, rating: number, kbId: string) => {
  if (!answerId) return
  try {
    await api.patch(`/knowledge-bases/${kbId}/question-answers/${answerId}/rating`, { rating })
    emit('submitRating', answerId, rating)
  } catch {
    // ignore
  }
}

const onAnswerClick = (event: Event, msg: ConversationMessage) => {
  const target = event.target as HTMLElement
  if (!target.classList.contains('citation-link')) return
  event.preventDefault()
  const num = Number(target.dataset.citation)
  emit('openSources', msg, Number.isFinite(num) ? num : null)
}

const handleEnter = (event: KeyboardEvent) => {
  if (event.shiftKey || event.isComposing) return
  event.preventDefault()
  if (!props.asking) emit('ask')
}
</script>

<template>
  <div class="conversation-box">
    <div class="conv-messages" ref="localMessagesRef">
      <div class="conv-stream">
        <!-- 空态引导：无已索引文档 -->
        <div
          v-if="!conversation.length && !streaming && indexedCount === 0"
          class="conv-empty-guide"
        >
          <div class="conv-empty-icon"><UploadOutlined /></div>
          <h4>还没有文档</h4>
          <a-button type="primary" @click="emit('goDocuments')">
            前往上传 →
          </a-button>
        </div>

        <!-- 空态引导：有文档但未开始对话 -->
        <div
          v-else-if="!conversation.length && !streaming"
          class="conv-empty-guide conv-empty-ready"
        >
          <h4>有什么想查的？</h4>
        </div>

        <!-- 消息流 -->
        <div
          v-for="msg in conversation"
          :key="msg.id"
          class="conv-bubble"
          :class="msg.role"
        >
          <div class="conv-content">
            <p v-if="msg.role === 'user'">{{ msg.content }}</p>
            <p
              v-else
              v-html="renderAnswerWithCitations(msg.content)"
              @click="(e) => onAnswerClick(e, msg)"
            ></p>
          </div>

          <div v-if="msg.role === 'assistant'" class="conv-msg-footer">
            <div class="conv-msg-actions">
              <button
                type="button"
                class="conv-action-btn"
                title="复制回答"
                @click="copyAnswer(msg)"
              >
                <CheckOutlined v-if="copiedId === msg.id" />
                <CopyOutlined v-else />
                <span>{{ copiedId === msg.id ? '已复制' : '复制' }}</span>
              </button>

              <button
                type="button"
                class="conv-action-btn"
                title="重新生成"
                :disabled="asking || indexedCount === 0"
                @click="emit('regenerate', msg.id)"
              >
                <ReloadOutlined />
                <span>重试</span>
              </button>

              <template v-if="msg.answerId">
                <span class="conv-action-sep" />
                <button
                  type="button"
                  class="conv-rating-btn"
                  :class="{ active: msg.rating === 1 }"
                  :disabled="asking"
                  aria-label="有帮助"
                  title="有帮助"
                  @click="submitRating(msg.answerId, 1, selectedKnowledgeBaseId)"
                >
                  <LikeOutlined />
                </button>
                <button
                  type="button"
                  class="conv-rating-btn"
                  :class="{ active: msg.rating === -1 }"
                  :disabled="asking"
                  aria-label="无帮助"
                  title="无帮助"
                  @click="submitRating(msg.answerId, -1, selectedKnowledgeBaseId)"
                >
                  <DislikeOutlined />
                </button>
              </template>
            </div>

            <button
              v-if="msg.sources.length"
              type="button"
              class="conv-sources-pill"
              @click="emit('openSources', msg, null)"
            >
              <FileTextOutlined />
              <span>来源 {{ citedCount(msg) }}/{{ msg.sources.length }}</span>
            </button>
          </div>
        </div>

        <!-- 流式输出中的回答 -->
        <div v-if="streaming" class="conv-bubble assistant">
          <div class="conv-content">
            <p v-if="streamingAnswer" v-html="renderAnswerWithCitations(streamingAnswer)"></p>
            <p v-else class="streaming-placeholder">
              <span class="streaming-dot" /> 正在检索…
            </p>
          </div>
        </div>

        <a-alert
          v-if="questionError"
          type="error"
          show-icon
          :message="questionError"
          class="question-alert"
        />
      </div>
    </div>

    <!-- 底部一体化输入区 -->
    <div class="conv-composer-wrap">
      <div v-if="asking && agenticStatus" class="agentic-status">
        <span class="agentic-pill">
          <span class="streaming-dot" />
          {{ agenticStatus }}
        </span>
        <span v-if="agenticRounds > 0" class="agentic-detail">
          已检索 {{ agenticRounds }} 轮
        </span>
      </div>

      <div class="conv-composer">
        <div class="conv-input-row">
          <a-textarea
            :value="input"
            :auto-size="{ minRows: 2, maxRows: 6 }"
            :bordered="false"
            :placeholder="indexedCount === 0 ? '请先上传文档' : '输入问题…'"
            :disabled="asking"
            @update:value="emit('update:input', $event)"
            @keydown.enter="handleEnter"
          />
        </div>

        <div class="conv-composer-bar">
          <div class="conv-controls-left">
            <a-select
              :value="strategy"
              size="small"
              :bordered="false"
              class="composer-strategy-select"
              @update:value="(v: RagStrategy) => emit('update:strategy', v)"
            >
              <a-select-option value="auto">自动</a-select-option>
              <a-select-option value="standard">快速检索</a-select-option>
              <a-select-option value="agentic">深度检索</a-select-option>
            </a-select>

            <button
              v-if="strategy !== 'standard'"
              type="button"
              class="composer-chip"
              :class="{ active: enableWebSearch }"
              title="知识库证据不足时启用 DuckDuckGo 搜索"
              @click="emit('update:enableWebSearch', !enableWebSearch)"
            >
              <GlobalOutlined />
              <span>联网回退</span>
            </button>

            <a-popover trigger="click" placement="topLeft">
              <template #content>
                <div class="composer-settings-popover">
                  <div class="composer-setting-row">
                    <span>Top-K 召回条数</span>
                    <a-input-number
                      :value="topK"
                      :min="1"
                      :max="20"
                      size="small"
                      @update:value="(v: number) => emit('update:topK', v)"
                    />
                  </div>
                </div>
              </template>
              <button type="button" class="composer-chip" title="检索参数">
                <SettingOutlined />
                <span>Top-{{ topK }}</span>
              </button>
            </a-popover>
          </div>

          <div class="conv-controls-right">
            <a-button
              v-if="asking"
              size="small"
              class="stop-btn"
              @click="emit('stop')"
            >
              <template #icon><BorderOutlined /></template>
              停止
            </a-button>
            <a-button
              v-else
              type="primary"
              size="small"
              :disabled="!selectedKnowledgeBaseId || !input.trim() || indexedCount === 0"
              @click="emit('ask')"
            >
              <template #icon><SendOutlined /></template>
              发送
            </a-button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.conv-composer-wrap {
  width: 100%;
  max-width: 780px;
  margin: 0 auto;
  padding-top: 10px;
}

.conv-composer {
  background: var(--paper-surface);
  border: 1px solid var(--border-strong);
  border-radius: 10px;
  padding: 8px 10px 8px 12px;
  transition: border-color 0.15s ease;
}

.conv-composer:focus-within {
  border-color: var(--ink-primary);
}

.conv-composer-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding-top: 6px;
  margin-top: 4px;
  border-top: 1px solid var(--border-hairline);
}

.conv-controls-left {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.composer-strategy-select {
  width: 96px;
  font-size: 12px;
}

.composer-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 3px 8px;
  font-size: 12px;
  color: var(--ink-secondary);
  background: transparent;
  border: 1px solid transparent;
  border-radius: 5px;
  cursor: pointer;
  transition: background 0.15s ease, color 0.15s ease, border-color 0.15s ease;
}

.composer-chip:hover {
  color: var(--ink-primary);
  background: var(--paper-subtle);
}

.composer-chip.active {
  color: var(--ink-primary);
  background: var(--paper-subtle);
  border-color: var(--border-strong);
  font-weight: 560;
}

.composer-settings-popover {
  min-width: 190px;
}

.composer-setting-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  font-size: 12.5px;
  color: var(--ink-primary);
}

.agentic-traces {
  display: flex;
  flex-direction: column;
  gap: 2px;
  margin-top: 4px;
  width: 100%;
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--ink-muted);
}

.streaming-placeholder {
  color: var(--ink-muted);
  font-size: 13.5px;
}
</style>
