import { computed, inject, provide, ref, type InjectionKey } from 'vue'
import { message } from 'ant-design-vue'
import type { KnowledgeBase } from '../types'
import { api } from '../utils/api'

export type KnowledgeBasesStore = ReturnType<typeof useKnowledgeBases>

const KB_STORE_KEY: InjectionKey<KnowledgeBasesStore> = Symbol('knowledge-bases-store')

export function provideKnowledgeBasesStore(store: KnowledgeBasesStore) {
  provide(KB_STORE_KEY, store)
}

export function useKnowledgeBasesStore(): KnowledgeBasesStore {
  return inject(KB_STORE_KEY, () => useKnowledgeBases(), true)
}

export function useKnowledgeBases() {
  const knowledgeBases = ref<KnowledgeBase[]>([])
  const selectedId = ref('')
  const loading = ref(false)
  const loaded = ref(false)
  const creating = ref(false)
  const updating = ref(false)
  const kbSearch = ref('')
  const createForm = ref({ name: '', description: '' })

  const filtered = computed(() => {
    const s = kbSearch.value.trim().toLowerCase()
    if (!s) return knowledgeBases.value
    return knowledgeBases.value.filter(
      (kb) =>
        kb.name.toLowerCase().includes(s) ||
        (kb.description ?? '').toLowerCase().includes(s),
    )
  })

  const selected = computed(() =>
    knowledgeBases.value.find((item) => item.id === selectedId.value) ?? null,
  )

  const load = async () => {
    loading.value = true
    try {
      const { data } = await api.get<KnowledgeBase[]>('/knowledge-bases')
      knowledgeBases.value = data
    } finally {
      loading.value = false
      loaded.value = true
    }
  }

  const create = async () => {
    if (!createForm.value.name.trim()) return
    creating.value = true
    try {
      const { data } = await api.post<KnowledgeBase>('/knowledge-bases', {
        name: createForm.value.name.trim(),
        description: createForm.value.description.trim(),
      })
      knowledgeBases.value = [data, ...knowledgeBases.value]
      createForm.value = { name: '', description: '' }
      selectedId.value = data.id
      message.success(`已新建知识库「${data.name}」`)
      return data
    } finally {
      creating.value = false
    }
  }

  const update = async (id: string, name: string, description: string) => {
    const cleanName = name.trim()
    if (!id || !cleanName) return null
    updating.value = true
    try {
      const { data } = await api.patch<KnowledgeBase>(`/knowledge-bases/${id}`, {
        name: cleanName,
        description: description.trim(),
      })
      knowledgeBases.value = knowledgeBases.value.map((kb) =>
        kb.id === id ? data : kb,
      )
      message.success(`已更新知识库「${data.name}」`)
      return data
    } finally {
      updating.value = false
    }
  }

  const remove = async (item: KnowledgeBase) => {
    try {
      await api.delete(`/knowledge-bases/${item.id}`)
      knowledgeBases.value = knowledgeBases.value.filter((kb) => kb.id !== item.id)
      if (selectedId.value === item.id) selectedId.value = ''
      message.success(`已删除知识库「${item.name}」`)
    } catch {
      message.error('删除失败')
    }
  }

  return {
    knowledgeBases,
    selectedId,
    selected,
    loading,
    loaded,
    creating,
    updating,
    kbSearch,
    createForm,
    filtered,
    load,
    create,
    update,
    remove,
  }
}
