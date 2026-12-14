<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import { ExclamationCircleOutlined } from '@ant-design/icons-vue'

interface Toast {
  id: number
  message: string
}

let nextId = 0
const toasts = ref<Toast[]>([])

function handleError(e: Event) {
  const detail = (e as CustomEvent).detail as string
  const id = nextId++
  toasts.value = [...toasts.value, { id, message: detail }]
  setTimeout(() => {
    toasts.value = toasts.value.filter((t) => t.id !== id)
  }, 6000)
}

onMounted(() => window.addEventListener('app-error', handleError))
onUnmounted(() => window.removeEventListener('app-error', handleError))
</script>

<template>
  <Teleport to="body">
    <div class="error-toast-stack">
      <TransitionGroup name="toast-fade">
        <div
          v-for="toast in toasts"
          :key="toast.id"
          class="error-toast"
        >
          <ExclamationCircleOutlined />
          <span>{{ toast.message }}</span>
        </div>
      </TransitionGroup>
    </div>
  </Teleport>
</template>

<style scoped>
.error-toast-stack {
  position: fixed;
  bottom: 24px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 9999;
  display: grid;
  gap: 8px;
  max-width: 520px;
  pointer-events: none;
}
.error-toast {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 11px 16px;
  background: #161615;
  color: #f7f7f5;
  border: 1px solid #2e2e2b;
  border-radius: 6px;
  font-size: 13px;
  line-height: 1.55;
  box-shadow: 0 6px 20px rgba(22, 22, 21, 0.16);
  pointer-events: auto;
  cursor: pointer;
}
.error-toast .anticon {
  flex-shrink: 0;
  margin-top: 2px;
  font-size: 14px;
  color: #f87171;
}
.toast-fade-enter-active { transition: all 0.3s ease; }
.toast-fade-leave-active { transition: all 0.3s ease; }
.toast-fade-enter-from { opacity: 0; transform: translateY(12px); }
.toast-fade-leave-to { opacity: 0; transform: translateY(-6px); }
</style>
