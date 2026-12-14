<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { CloseOutlined, FileTextOutlined } from '@ant-design/icons-vue'
import type { AnswerSource } from '../types'
import { clearSourceCitation, highlightSourceCitation } from '../utils/citations'
import { getResultFilename, getResultSubtitle } from '../utils/retrieval'

const props = defineProps<{
  open: boolean
  sources: AnswerSource[]
  citedIds: Set<number>
  activeCitation: number | null
}>()

const emit = defineEmits<{
  close: []
}>()

const showAll = ref(false)

const displayedSources = computed(() => {
  if (showAll.value || props.citedIds.size === 0) return props.sources
  return props.sources.filter((s) => props.citedIds.has(s.citation))
})

const hasUncited = computed(
  () => props.citedIds.size > 0 && props.sources.length > props.citedIds.size,
)

// 当点击的引用不在“仅看引用”列表时，自动切到全部；并滚动高亮对应卡片
watch(
  () => [props.open, props.activeCitation] as const,
  async ([isOpen, citation]) => {
    if (!isOpen || citation === null) return
    if (!showAll.value && props.citedIds.size > 0 && !props.citedIds.has(citation)) {
      showAll.value = true
    }
    await nextTick()
    const el = document.querySelector(
      `.source-drawer [data-source-citation="${citation}"]`,
    )
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', block: 'center' })
      el.classList.add('source-flash')
      setTimeout(() => el.classList.remove('source-flash'), 1600)
    }
  },
)
</script>

<template>
  <aside v-if="open" class="source-drawer" aria-label="引用来源">
    <div class="source-drawer-head">
      <div class="source-drawer-title">
        <FileTextOutlined />
        <span>引用来源</span>
        <span class="source-drawer-count">
          {{ citedIds.size > 0 ? `${citedIds.size}/${sources.length}` : sources.length }}
        </span>
      </div>
      <div class="source-drawer-actions">
        <button
          v-if="hasUncited"
          type="button"
          class="source-filter-btn"
          @click="showAll = !showAll"
        >
          {{ showAll ? '仅看引用' : '全部召回' }}
        </button>
        <button type="button" class="source-close-btn" aria-label="关闭来源面板" @click="emit('close')">
          <CloseOutlined />
        </button>
      </div>
    </div>

    <div class="source-drawer-body">
      <article
        v-for="source in displayedSources"
        :key="source.vector_id + '-' + source.citation"
        class="source-card source-drawer-card"
        :class="{
          'is-active': activeCitation === source.citation,
          'is-uncited': citedIds.size > 0 && !citedIds.has(source.citation),
        }"
        :data-source-citation="source.citation"
        @mouseenter="highlightSourceCitation"
        @mouseleave="clearSourceCitation"
      >
        <div class="source-card-head">
          <span class="citation-badge">[{{ source.citation }}]</span>
          <span v-if="source.score !== null && source.score !== undefined" class="source-card-score">
            score {{ source.score.toFixed(2) }}
          </span>
        </div>
        <p class="source-card-filename">
          {{ getResultFilename(source.metadata) || '未知来源' }}
        </p>
        <p v-if="getResultSubtitle(source.metadata)" class="source-card-sub">
          {{ getResultSubtitle(source.metadata) }}
        </p>
        <p class="source-drawer-text">{{ source.text }}</p>
      </article>

      <a-empty v-if="!displayedSources.length" description="暂无来源片段" />
    </div>
  </aside>
</template>
