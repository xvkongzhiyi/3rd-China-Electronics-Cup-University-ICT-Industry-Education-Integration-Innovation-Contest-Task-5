<script setup lang="ts">
import type { Component } from 'vue'

withDefaults(defineProps<{
  title?: string
  description?: string
  icon?: Component
  compact?: boolean
}>(), { compact: false })
</script>

<template>
  <section class="section-card" :class="{ 'section-card--compact': compact }">
    <header v-if="title || description || $slots.actions" class="section-card__header">
      <div class="section-card__heading">
        <span v-if="icon" class="section-card__icon"><component :is="icon" /></span>
        <div>
          <h3 v-if="title">{{ title }}</h3>
          <p v-if="description">{{ description }}</p>
        </div>
      </div>
      <div v-if="$slots.actions" class="section-card__actions"><slot name="actions" /></div>
    </header>
    <div class="section-card__body"><slot /></div>
  </section>
</template>
