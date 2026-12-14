<script setup lang="ts">
import { ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { DatabaseOutlined, PlusOutlined } from '@ant-design/icons-vue'
import { useKnowledgeBasesStore } from '../composables/useKnowledgeBases'

const LAST_KB_KEY = 'ka_last_kb_id'

const router = useRouter()
const kb = useKnowledgeBasesStore()

const modalOpen = ref(false)
const formName = ref('')
const formDesc = ref('')

// 已有知识库时，自动进入上次访问的知识库（或第一个），避免多余中转页
watch(
  () => [kb.loaded.value, kb.knowledgeBases.value.length] as const,
  ([isLoaded, count]) => {
    if (!isLoaded || count === 0) return
    let lastId = ''
    try {
      lastId = localStorage.getItem(LAST_KB_KEY) || ''
    } catch {
      // ignore
    }
    const target =
      kb.knowledgeBases.value.find((item) => item.id === lastId) ??
      kb.knowledgeBases.value[0]
    if (target) {
      router.replace(`/${target.id}`)
    }
  },
  { immediate: true },
)

const openCreate = () => {
  formName.value = ''
  formDesc.value = ''
  modalOpen.value = true
}

const handleCreate = async () => {
  if (!formName.value.trim()) return
  kb.createForm.value = { name: formName.value.trim(), description: formDesc.value.trim() }
  const data = await kb.create()
  modalOpen.value = false
  if (data) router.replace(`/${data.id}`)
}
</script>

<template>
  <div class="empty-onboarding-wrap">
    <div v-if="!kb.loaded.value || kb.knowledgeBases.value.length > 0" class="empty-onboarding-loading">
      <a-spin />
    </div>

    <div v-else class="empty-onboarding">
      <div class="empty-onboarding-icon">
        <DatabaseOutlined />
      </div>
      <h2>Knowledge Agent</h2>
      <p>新建知识库，上传文档后即可对话。</p>
      <a-button type="primary" size="large" :loading="kb.creating.value" @click="openCreate">
        <template #icon><PlusOutlined /></template>
        新建知识库
      </a-button>
    </div>

    <a-modal
      v-model:open="modalOpen"
      title="新建知识库"
      ok-text="新建"
      cancel-text="取消"
      :confirm-loading="kb.creating.value"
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
  </div>
</template>
