import { ref } from 'vue'
import { api } from '../utils/api'
import { clearToken, getToken, setToken } from '../utils/authStorage'

// 模块级单例，全局共享登录状态
const token = ref<string | null>(getToken())
const username = ref<string>('')

export function useAuth() {
  const isAuthenticated = () => !!token.value

  const fetchMe = async () => {
    if (!token.value) {
      username.value = ''
      return
    }
    try {
      const { data } = await api.get<{ username: string; auth_method: string }>('/auth/me')
      username.value = data.username || ''
    } catch {
      // 401 由拦截器统一处理
    }
  }

  const login = async (user: string, password: string) => {
    const { data } = await api.post<{ access_token: string }>('/auth/login', {
      username: user,
      password,
    })
    setToken(data.access_token)
    token.value = data.access_token
    username.value = user
  }

  const logout = () => {
    clearToken()
    token.value = null
    username.value = ''
  }

  return { token, username, isAuthenticated, fetchMe, login, logout }
}
