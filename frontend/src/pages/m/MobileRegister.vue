<template>
  <div class="pt-8">
    <h1 class="text-2xl font-bold text-center mb-6">注册 fastInfo</h1>
    <div class="bg-white rounded-lg border p-4">
      <input
        v-model="username"
        type="text"
        placeholder="用户名(3-32 位字母/数字/下划线)"
        class="w-full border rounded px-3 py-2 mb-3"
        autocapitalize="none"
        autocomplete="username"
      />
      <input
        v-model="email"
        type="email"
        placeholder="邮箱(可选)"
        class="w-full border rounded px-3 py-2 mb-3"
        autocomplete="email"
      />
      <input
        v-model="password"
        type="password"
        placeholder="密码(≥ 6 位)"
        class="w-full border rounded px-3 py-2 mb-3"
        autocomplete="new-password"
        @keyup.enter="onSubmit"
      />
      <button
        class="w-full bg-emerald-500 text-white rounded py-2 disabled:opacity-50"
        :disabled="loading"
        @click="onSubmit"
      >
        {{ loading ? '注册中…' : '注册' }}
      </button>
      <p v-if="error" class="text-red-500 text-sm mt-2 text-center">{{ error }}</p>
    </div>
    <p class="mt-4 text-sm text-slate-500 text-center">
      已有账号?
      <router-link to="/m/login" class="text-emerald-600 hover:underline">去登录</router-link>
    </p>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/store/auth'

const auth = useAuthStore()
const router = useRouter()
const username = ref('')
const email = ref('')
const password = ref('')
const loading = ref(false)
const error = ref('')

async function onSubmit() {
  if (!username.value || !password.value) {
    error.value = '请填完整'
    return
  }
  loading.value = true
  error.value = ''
  try {
    await auth.register(username.value.trim(), password.value, email.value.trim())
    // 注册成功 → auth store 已自动登录 + 存 token,直接进首页
    router.push('/m')
  } catch (e: any) {
    error.value = e?.data?.detail || e?.message || '注册失败'
  } finally {
    loading.value = false
  }
}
</script>
