<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { CloseOutlined, FileTextOutlined } from '@ant-design/icons-vue'
import type { DocumentChunk, DocumentItem } from '../types'
import { api } from '../utils/api'

const props = defineProps<{
  kbId: string
  document: DocumentItem | null
}>()

const emit = defineEmits<{
  close: []
}>()

const chunks = ref<DocumentChunk[]>([])
const loading = ref(false)
const keyword = ref('')

const totalChars = computed(() =>
  chunks.value.reduce((sum, c) => sum + (c.text?.length || 0), 0),
)

const filteredChunks = computed(() => {
  const q = keyword.value.trim().toLowerCase()
  if (!q) return chunks.value
  return chunks.value.filter(
    (c) =>
      c.text.toLowerCase().includes(q) ||
      (c.section_title ?? '').toLowerCase().includes(q),
  )
})

watch(
  () => [props.kbId, props.document?.id] as const,
  async ([kbId, docId]) => {
    keyword.value = ''
    if (!kbId || !docId) {
      chunks.value = []
      return
    }
    loading.value = true
    try {
      const { data } = await api.get<DocumentChunk[]>(
        `/knowledge-bases/${kbId}/documents/${docId}/chunks`,
      )
      chunks.value = data
    } catch {
      chunks.value = []
    } finally {
      loading.value = false
    }
  },
  { immediate: true },
)
</script>

<template>
  <aside v-if="document" class="source-drawer doc-preview-drawer" aria-label="文档内容预览">
    <div class="source-drawer-head">
      <div class="source-drawer-title doc-preview-title">
        <FileTextOutlined />
        <span class="doc-preview-filename" :title="document.filename">
          {{ document.filename }}
        </span>
      </div>
      <button
        type="button"
        class="source-close-btn"
        aria-label="关闭预览"
        @click="emit('close')"
      >
        <CloseOutlined />
      </button>
    </div>

    <div class="doc-preview-meta">
      <span>{{ chunks.length }} 个分段 · {{ totalChars.toLocaleString() }} 字</span>
      <a-input
        v-if="chunks.length > 3"
        v-model:value="keyword"
        size="small"
        allow-clear
        placeholder="搜索章节或正文…"
        class="doc-preview-search"
      />
    </div>

    <div class="source-drawer-body">
      <a-spin :spinning="loading">
        <div class="doc-preview-list">
          <article
            v-for="chunk in filteredChunks"
            :key="chunk.id"
            class="source-card doc-preview-card"
          >
            <div class="source-card-head">
              <div class="doc-preview-card-title">
                <span class="citation-badge">#{{ chunk.chunk_index + 1 }}</span>
                <span v-if="chunk.section_title" class="doc-preview-section">
                  {{ chunk.section_title }}
                </span>
                <span v-else-if="chunk.page_number !== null" class="doc-preview-section">
                  第 {{ chunk.page_number }} 页
                </span>
              </div>
              <span class="source-card-score">{{ chunk.text.length }} 字</span>
            </div>
            <p class="source-drawer-text">{{ chunk.text }}</p>
          </article>

          <a-empty
            v-if="!loading && !filteredChunks.length"
            :description="chunks.length ? '没有匹配的分段' : '暂无提取内容'"
          />
        </div>
      </a-spin>
    </div>
  </aside>
</template>
