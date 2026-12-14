<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import type { DocumentItem } from '../types'
import { useKnowledgeBasesStore } from '../composables/useKnowledgeBases'
import { useDocuments } from '../composables/useDocuments'
import DocumentPanel from '../components/DocumentPanel.vue'
import DocumentPreviewDrawer from '../components/DocumentPreviewDrawer.vue'

const route = useRoute()
const router = useRouter()
const kbStore = useKnowledgeBasesStore()

const kbId = computed(() => (route.params.kbId as string) || '')
const currentKb = computed(() =>
  kbStore.knowledgeBases.value.find((item) => item.id === kbId.value) ?? null,
)

const docs = useDocuments(kbId)
const previewDoc = ref<DocumentItem | null>(null)

const handlePreview = (item: DocumentItem) => {
  if (previewDoc.value?.id === item.id) {
    previewDoc.value = null
    return
  }
  previewDoc.value = item
}

const handleRemove = async (item: DocumentItem) => {
  if (previewDoc.value?.id === item.id) {
    previewDoc.value = null
  }
  await docs.removeDocument(item)
}

watch(
  () => route.params.kbId,
  async (id) => {
    previewDoc.value = null
    const idStr = (id as string) || ''
    if (!idStr) return
    await docs.load()
  },
  { immediate: true },
)

onUnmounted(() => docs.stopPolling())
</script>

<template>
  <header class="workspace-nav">
    <div class="workspace-nav-left">
      <strong class="workspace-kb-name">{{ currentKb?.name || '知识库' }}</strong>
      <span class="workspace-nav-sep">/</span>
      <span class="workspace-nav-title">文档</span>
    </div>
    <div class="workspace-nav-right">
      <a-button type="default" size="small" @click="router.push(`/${kbId}`)">
        ← 返回对话
      </a-button>
    </div>
  </header>

  <div class="docs-shell" :class="{ 'has-drawer': !!previewDoc }">
    <DocumentPanel
      :documents="docs.documents.value"
      :filtered="docs.filtered.value"
      :selectedKnowledgeBase="currentKb"
      :selectedKnowledgeBaseId="kbId"
      :loading="docs.loading.value"
      :busyId="docs.busyId.value"
      :documentSearch="docs.documentSearch.value"
      :documentFilter="docs.documentFilter.value"
      :documentPage="docs.documentPage.value"
      :documentPageSize="docs.documentPageSize"
      :documentTotal="docs.documentTotal.value"
      :selectedIds="docs.selectedIds.value"
      :uploadZoneVisible="docs.uploadZoneVisible.value"
      :batchParsing="docs.batchParsing.value"
      :batchIndexing="docs.batchIndexing.value"
      :reindexingAll="docs.reindexingAll.value"
      :filterOptions="docs.filterOptions.value"
      :selectAll="docs.selectAll.value"
      :indexedCount="docs.indexedCount.value"
      :previewDocumentId="previewDoc?.id || ''"
      @update:documentSearch="(v: string) => (docs.documentSearch.value = v)"
      @update:documentFilter="(v: string) => (docs.documentFilter.value = v)"
      @update:uploadZoneVisible="(v: boolean) => (docs.uploadZoneVisible.value = v)"
      @update:selectAll="(v: boolean) => (docs.selectAll.value = v)"
      @refresh="docs.load"
      @goPage="(p: number) => docs.goPage(p)"
      @toggleSelect="(id: string) => docs.toggleSelect(id)"
      @previewDocument="handlePreview"
      @parseDocument="(d: DocumentItem) => docs.parseDocument(d)"
      @indexDocument="(d: DocumentItem) => docs.indexDocument(d)"
      @removeDocument="handleRemove"
      @parsePending="docs.parsePending"
      @indexPending="docs.indexPending"
      @reindexAll="docs.reindexAll"
      @batchParse="docs.batchParse"
      @batchIndex="docs.batchIndex"
      @cancelSelect="docs.selectedIds.value = new Set()"
    />

    <DocumentPreviewDrawer
      :kbId="kbId"
      :document="previewDoc"
      @close="previewDoc = null"
    />
  </div>
</template>
