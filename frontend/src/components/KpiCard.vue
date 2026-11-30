<script setup lang="ts">
import type { Component } from 'vue'

withDefaults(defineProps<{
  label: string
  value: string | number
  note?: string
  icon?: Component
  tone?: 'brand' | 'gold' | 'success' | 'warning' | 'danger' | 'neutral'
}>(), { tone: 'neutral' })
</script>

<template>
  <article class="kpi-card" :class="`kpi-card--${tone}`">
    <div class="kpi-card__top">
      <span>{{ label }}</span>
      <span v-if="icon" class="kpi-card__icon"><component :is="icon" /></span>
    </div>
    <strong>{{ typeof value === 'number' ? value.toLocaleString('zh-CN') : value }}</strong>
    <small v-if="note">{{ note }}</small>
  </article>
</template>
