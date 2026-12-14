<script setup lang="ts">
import { computed } from 'vue'
import type { UploadProps } from 'ant-design-vue'
import { message } from 'ant-design-vue'
import {
  ApiOutlined, DeleteOutlined, FileSearchOutlined,
  InboxOutlined, ReloadOutlined,
} from '@ant-design/icons-vue'
import type { DocumentItem, KnowledgeBase } from '../types'
import { getDocumentStatusMeta } from '../composables/useDocuments'
import { api, extractApiError } from '../utils/api'
import { formatDate } from '../utils/format'

const props = defineProps<{
  documents: DocumentItem[]
  filtered: DocumentItem[]
  selectedKnowledgeBase: KnowledgeBase | null
  selectedKnowledgeBaseId: string
  loading: boolean
  busyId: string
  documentSearch: string
  documentFilter: string
  documentPage: number
  documentPageSize: number
  documentTotal: number
  selectedIds: Set<string>
  uploadZoneVisible: boolean
  batchParsing: boolean
  batchIndexing: boolean
  reindexingAll: boolean
  filterOptions: { label: string; value: string }[]
  selectAll: boolean
  indexedCount: number
  previewDocumentId?: string
}>()

const emit = defineEmits<{
  'update:documentSearch': [value: string]
  'update:documentFilter': [value: string]
  'update:uploadZoneVisible': [value: boolean]
  'update:selectAll': [value: boolean]
  refresh: []
  goPage: [page: number]
  toggleSelect: [id: string]
  previewDocument: [item: DocumentItem]
  parseDocument: [item: DocumentItem]
  indexDocument: [item: DocumentItem]
  removeDocument: [item: DocumentItem]
  parsePending: []
  indexPending: []
  reindexAll: []
  batchParse: []
  batchIndex: []
  cancelSelect: []
}>()

const uploadProps = computed<UploadProps>(() => ({
  name: 'file',
  multiple: true,
  showUploadList: false,
  accept: '.pdf,.docx,.md,.txt',
  disabled: !props.selectedKnowledgeBaseId,
  async customRequest(options) {
    const kbId = props.selectedKnowledgeBaseId
    if (!kbId) {
      options.onError?.(new Error('请先选择知识库'))
      return
    }
    const file = options.file as File
    const formData = new FormData()
    formData.append('file', file)
    try {
      const { data } = await api.post(
        `/knowledge-bases/${kbId}/documents`,
        formData,
        { params: { auto_process: true } },
      )
      options.onSuccess?.(data)
      message.success(`「${file.name}」已上传，正在自动解析与索引`)
      emit('refresh')
    } catch (error) {
      const detail = extractApiError(error)
      options.onError?.(error instanceof Error ? error : new Error(detail))
      message.error(`「${file.name}」上传失败：${detail}`)
    }
  },
}))
</script>

<template>
  <section class="panel documents-panel">
    <div class="panel-head doc-panel-head">
      <a-button size="small" type="text" class="doc-upload-toggle" @click="emit('update:uploadZoneVisible', !uploadZoneVisible)">
        {{ uploadZoneVisible ? '收起上传区' : '展开上传区' }}
      </a-button>
      <div class="panel-actions">
        <a-button :loading="batchParsing" :disabled="!selectedKnowledgeBaseId" @click="emit('parsePending')">
          解析待处理
        </a-button>
        <a-button type="primary" ghost :loading="batchIndexing" :disabled="!selectedKnowledgeBaseId" @click="emit('indexPending')">
          索引待处理
        </a-button>
        <a-button :loading="reindexingAll" :disabled="!selectedKnowledgeBaseId" @click="emit('reindexAll')">
          重建索引
        </a-button>
        <a-tooltip title="刷新">
          <a-button class="icon-only-button" @click="emit('refresh')">
            <template #icon><ReloadOutlined /></template>
          </a-button>
        </a-tooltip>
      </div>
    </div>

    <a-upload-dragger v-if="uploadZoneVisible" v-bind="uploadProps" class="upload-zone">
      <p class="ant-upload-drag-icon"><InboxOutlined /></p>
      <p class="ant-upload-text">拖拽或点击上传（PDF / DOCX / MD / TXT）</p>
    </a-upload-dragger>

    <div class="document-toolbar">
      <a-input-search
        :value="documentSearch"
        allow-clear
        placeholder="搜索文件名"
        @update:value="emit('update:documentSearch', $event)"
      />
      <a-select
        :value="documentFilter"
        class="document-filter-select"
        :options="filterOptions"
        :dropdown-match-select-width="false"
        @update:value="emit('update:documentFilter', $event)"
      />
      <span class="document-match-count document-match-count-muted">
        {{ filtered.length }} / {{ documents.length }}
      </span>
    </div>

    <a-spin :spinning="loading">
      <div v-if="selectedIds.size > 0" class="batch-bar">
        <span>已选 {{ selectedIds.size }} 个文档</span>
        <a-button size="small" :loading="batchParsing" @click="emit('batchParse')">批量解析</a-button>
        <a-button size="small" type="primary" ghost :loading="batchIndexing" @click="emit('batchIndex')">批量索引</a-button>
        <a-button size="small" @click="emit('cancelSelect')">取消选择</a-button>
      </div>

      <div v-if="documents.length > 0 && !selectedIds.size" class="document-list-header">
        <a-checkbox
          :checked="selectAll"
          @change="emit('update:selectAll', ($event.target as HTMLInputElement).checked)"
        />
        <span class="document-list-header-text">全选</span>
      </div>

      <div class="document-list">
        <article
          v-for="item in filtered"
          :key="item.id"
          class="document-row"
          :class="{ 'is-previewing': item.id === previewDocumentId }"
        >
          <div class="document-left">
            <a-checkbox :checked="selectedIds.has(item.id)" @change="emit('toggleSelect', item.id)" />
          </div>

          <div class="document-main">
            <FileSearchOutlined class="file-icon" />
            <div class="document-meta">
              <a-tooltip v-if="item.parse_status === 'parsed'" title="点击预览文档内容">
                <h4
                  class="doc-title-clickable"
                  @click="emit('previewDocument', item)"
                >
                  {{ item.filename }}
                </h4>
              </a-tooltip>
              <h4 v-else>{{ item.filename }}</h4>
              <p>{{ formatDate(item.created_at) }}</p>
              <p v-if="item.error_message" class="error-text">{{ item.error_message }}</p>
            </div>
          </div>

          <div class="document-right">
            <a-tooltip :title="getDocumentStatusMeta(item).detail">
              <a-tag class="document-status-pill" :color="getDocumentStatusMeta(item).tone">
                <component :is="getDocumentStatusMeta(item).icon" />
                {{ getDocumentStatusMeta(item).label }}
              </a-tag>
            </a-tooltip>

            <div class="document-actions">
              <a-tooltip title="解析文档">
                <a-button size="small"
                  :disabled="item.parse_status === 'running' || item.index_status === 'running'"
                  :loading="busyId === item.id"
                  @click="emit('parseDocument', item)"
                >
                  <template #icon><FileSearchOutlined /></template>
                </a-button>
              </a-tooltip>
              <a-tooltip title="索引文档">
                <a-button size="small" type="primary" ghost
                  :disabled="item.parse_status !== 'parsed' || item.index_status === 'running'"
                  :loading="busyId === item.id"
                  @click="emit('indexDocument', item)"
                >
                  <template #icon><ApiOutlined /></template>
                </a-button>
              </a-tooltip>
              <a-popconfirm title="删除这个文档？" @confirm="emit('removeDocument', item)">
                <a-tooltip title="删除文档">
                  <a-button size="small" danger><template #icon><DeleteOutlined /></template></a-button>
                </a-tooltip>
              </a-popconfirm>
            </div>
          </div>
        </article>

        <a-empty v-if="!documents.length" description="暂无文档" />
        <a-empty v-else-if="!filtered.length" description="没有匹配的文档" />

        <div v-if="documentTotal > documentPageSize" class="pagination-row">
          <a-pagination
            :current="documentPage" :page-size="documentPageSize" :total="documentTotal"
            :show-size-changer="false" size="small"
            @change="(p: number) => emit('goPage', p)"
          />
        </div>
      </div>
    </a-spin>
  </section>
</template>
