<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Grid, Lock, User } from '@element-plus/icons-vue'
import { getErrorMessage } from '@/api/client'
import { useAuthStore } from '@/stores/auth'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const loading = ref(false)
const form = reactive({ username: 'reviewer', password: '' })

async function submit(): Promise<void> {
  if (!form.username.trim() || !form.password) {
    ElMessage.warning('请输入用户名和密码')
    return
  }
  loading.value = true
  try {
    await auth.signIn(form.username.trim(), form.password)
    const redirect = typeof route.query.redirect === 'string' && route.query.redirect.startsWith('/')
      ? route.query.redirect
      : '/'
    await router.replace(redirect)
  } catch (error) {
    ElMessage.error(getErrorMessage(error))
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <main class="login-page">
    <section class="login-hero" aria-label="平台介绍">
      <div class="login-hero__content">
        <div class="login-brand"><span class="login-brand__mark"><Grid /></span><span><strong>政采智析</strong><small>行业数据关系分析平台</small></span></div>
        <div class="login-hero__copy">
          <span class="login-hero__eyebrow">中国电子杯 · 赛题五</span>
          <h1>让政府采购数据<br>成为可验证的关系洞察</h1>
          <p>公告与附件自动解析、实体抽取、关系建模和五类业务场景分析，在同一平台完成。</p>
        </div>
        <div class="login-hero__chips"><span>真实文档处理</span><span>证据可追溯</span><span>关系可视化</span></div>
      </div>
    </section>

    <section class="login-panel">
      <div class="login-card">
        <div class="login-card__heading"><span>评审访问</span><h2>登录分析平台</h2><p>请输入组委会获得的评审账号与密码</p></div>
        <el-form label-position="top" @submit.prevent="submit">
          <el-form-item label="用户名">
            <el-input v-model="form.username" size="large" autocomplete="username" aria-label="用户名" @keyup.enter="submit"><template #prefix><el-icon><User /></el-icon></template></el-input>
          </el-form-item>
          <el-form-item label="密码">
            <el-input v-model="form.password" size="large" type="password" show-password autocomplete="current-password" aria-label="密码" @keyup.enter="submit"><template #prefix><el-icon><Lock /></el-icon></template></el-input>
          </el-form-item>
          <el-button type="primary" size="large" native-type="submit" :loading="loading" class="login-submit">进入平台</el-button>
        </el-form>
        <p class="login-card__notice">本平台仅用于竞赛评审与项目演示，请勿转发访问凭据。</p>
      </div>
      <footer>© 2026 政采智析 · 面向行业数据的智能实体挖掘与关系建模系统</footer>
    </section>
  </main>
</template>
