<script setup lang="ts">
import type { Component } from 'vue'

withDefaults(defineProps<{
  title: string
  description: string
  icon?: Component
  actionText?: string
}>(), { actionText: '' })
defineEmits<{ action: [] }>()
</script>

<template>
  <div class="empty-guide">
    <span v-if="icon" class="empty-guide__icon"><component :is="icon" /></span>
    <h3>{{ title }}</h3>
    <p>{{ description }}</p>
    <el-button v-if="actionText" type="primary" @click="$emit('action')">{{ actionText }}</el-button>
    <slot />
  </div>
</template>
