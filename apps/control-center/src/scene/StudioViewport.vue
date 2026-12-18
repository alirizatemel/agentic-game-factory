<script setup lang="ts">
import { onMounted, onBeforeUnmount, ref, watch } from 'vue'
import Phaser from 'phaser'
import type { AgentSnapshot } from '../domain/snapshot'
import { StudioScene } from './StudioScene'

const props = defineProps<{ agents: readonly AgentSnapshot[]; selectedId: string | null }>()
const emit = defineEmits<{ select: [id: string] }>()
const host = ref<HTMLDivElement | null>(null)
const ready = ref(false)
const failed = ref(false)
const showLabels = ref(true)
let game: Phaser.Game | undefined
let scene: StudioScene | undefined
let observer: ResizeObserver | undefined

onMounted(() => {
  const element = host.value
  if (!element) return
  try {
    scene = new StudioScene(id => emit('select', id), () => { ready.value = true }, () => { failed.value = true })
    scene.setSnapshot(props.agents, props.selectedId)
    game = new Phaser.Game({
      type: Phaser.AUTO, parent: element, scene,
      width: Math.max(1, element.clientWidth), height: Math.max(1, element.clientHeight),
      backgroundColor: '#0b1220', pixelArt: true, antialias: false,
      audio: { noAudio: true }, scale: { mode: Phaser.Scale.NONE },
      banner: false,
    })
    observer = new ResizeObserver(() => {
      if (element.clientWidth > 0 && element.clientHeight > 0) game?.scale.resize(element.clientWidth, element.clientHeight)
    })
    observer.observe(element)
  } catch (error) {
    console.error('Studio initialization failed', error)
    failed.value = true
  }
})
watch(() => [props.agents, props.selectedId] as const, ([agents, id]) => scene?.setSnapshot(agents, id))
onBeforeUnmount(() => {
  observer?.disconnect()
  game?.destroy(true)
  game = undefined
  scene = undefined
})
function toggleLabels() {
  showLabels.value = !showLabels.value
  scene?.setLabelsVisible(showLabels.value)
}
function onKey(event: KeyboardEvent) {
  const offsets: Record<string, [number, number]> = { ArrowLeft: [-48, 0], ArrowRight: [48, 0], ArrowUp: [0, -48], ArrowDown: [0, 48] }
  const offset = offsets[event.key]
  if (offset) { event.preventDefault(); scene?.pan(...offset) }
}
</script>

<template>
  <div class="studio-viewport">
    <div class="studio-controls" aria-label="Studio camera controls">
      <button type="button" :disabled="!ready" aria-label="Zoom out" @click="scene?.zoomBy(1 / 1.25)">−</button>
      <button type="button" :disabled="!ready" aria-label="Zoom in" @click="scene?.zoomBy(1.25)">+</button>
      <button type="button" :disabled="!ready" @click="scene?.resetView()">Fit view</button>
      <button type="button" :disabled="!ready" :aria-pressed="showLabels" @click="toggleLabels">Room labels</button>
      <span>Drag to pan · Click an office</span>
    </div>
    <div class="studio-canvas-wrap">
      <div ref="host" class="studio-canvas" role="region" tabindex="0" aria-label="Interactive studio map. Use arrow keys to pan or the agent directory to select an agent." @keydown="onKey" />
      <p v-if="failed" class="studio-message" role="status">Unable to start the studio renderer. Use the agent directory below.</p>
      <p v-else-if="!ready" class="studio-message" role="status">Loading studio…</p>
    </div>
    <div class="studio-legend"><span>Static studio composition · Door positions are decorative · Mock agent status</span></div>
  </div>
</template>
