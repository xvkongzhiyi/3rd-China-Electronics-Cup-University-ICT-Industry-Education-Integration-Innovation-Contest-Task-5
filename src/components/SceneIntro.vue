<script setup lang="ts">
defineProps<{ number: string; title: string; description: string; input: string; output: string }>()
</script>

<template>
  <div class="scene-intro">
    <span class="scene-intro__number">{{ number }}</span>
    <div class="scene-intro__copy">
      <h3>{{ title }}</h3>
      <p>{{ description }}</p>
    </div>
    <div class="scene-intro__io">
      <span><b>输入</b>{{ input }}</span>
      <span><b>输出</b>{{ output }}</span>
    </div>
  </div>
</template>
