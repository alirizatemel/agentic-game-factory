<script setup lang="ts">
import { computed, ref, nextTick } from 'vue'
import StudioViewport from './scene/StudioViewport.vue'
import MaterialPreview from './art/MaterialPreview.vue'
import { mockSnapshot } from './data/mock'
import { findAgent, formatCost, statusLabels, summarize } from './domain/snapshot'
const snapshot = mockSnapshot
const summary = summarize(snapshot)
const selectedId = ref<string | null>(null)
const showMaterials = ref(false)
const selected = computed(() => findAgent(snapshot, selectedId.value))
const detailHeading = ref<HTMLElement | null>(null)
let previousFocus: HTMLElement | null = null
async function selectAgent(id: string) {
  previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null
  selectedId.value = id
  await nextTick()
  detailHeading.value?.focus()
}
async function closeDetail() {
  selectedId.value = null
  await nextTick()
  previousFocus?.focus()
}
</script>

<template>
  <div class="shell" @keydown.esc="closeDetail">
    <header class="topbar">
      <div><p class="eyebrow">Agentic Game Factory</p><h1>{{ snapshot.projectName }}</h1></div>
      <span class="mode">MOCK · LOCAL DEMO</span>
    </header>
    <section class="metrics" aria-label="Mock operation summary">
      <div><span>Working</span><strong>{{ summary.working }}</strong></div>
      <div><span>Reviews</span><strong>{{ summary.reviews }}</strong></div>
      <div><span>Issues</span><strong>{{ summary.issues }}</strong></div>
      <div><span>Recorded cost</span><strong>{{ formatCost(snapshot.recordedCostUsd) }}</strong></div>
    </section>
    <main class="workspace">
      <section class="scene-panel" :aria-label="showMaterials ? 'Material review' : 'Factory floor'">
        <div class="scene-navigation" aria-label="Control center views">
          <button type="button" :aria-pressed="!showMaterials" @click="showMaterials = false">Studio scene</button>
          <button type="button" :aria-pressed="showMaterials" @click="showMaterials = true">Material preview</button>
        </div>
        <MaterialPreview v-if="showMaterials" />
        <div v-show="!showMaterials">
        <p class="eyebrow">Factory floor</p><h2 id="scene-title">Studio scene</h2>
        <StudioViewport :agents="snapshot.agents" :selected-id="selectedId" @select="selectAgent" />
        <h2>Agent directory</h2>
        <div class="directory">
          <button v-for="agent in snapshot.agents" :key="agent.id" type="button" :aria-pressed="selectedId === agent.id" @click="selectAgent(agent.id)">
            <strong>{{ agent.name }}</strong><span class="status" :data-status="agent.status">{{ statusLabels[agent.status] }}</span>
          </button>
        </div>
        </div>
      </section>
      <aside v-if="selected && !showMaterials" class="details" aria-labelledby="agent-heading">
        <button type="button" class="close" @click="closeDetail">Close details</button>
        <p class="eyebrow">Agent details · Mock</p>
        <h2 id="agent-heading" ref="detailHeading" tabindex="-1">{{ selected.name }}</h2>
        <p class="status" :data-status="selected.status">{{ statusLabels[selected.status] }}</p>
        <h3>Current task</h3><p>{{ selected.currentTask ?? 'No task' }}</p>
        <p class="muted">Read-only fixture. Execution and approvals are not connected.</p>
      </aside>
    </main>
    <footer>Foundation UI · Step 12 · No network or paid provider calls</footer>
  </div>
</template>
