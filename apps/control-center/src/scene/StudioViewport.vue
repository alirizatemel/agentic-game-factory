<script setup lang="ts">
import { onMounted, onBeforeUnmount, ref, watch, computed } from 'vue'
import Phaser from 'phaser'
import type { AgentSnapshot } from '../domain/snapshot'
import { StudioScene } from './StudioScene'
import { MAX_ZOOM, ZOOM_STEP, wheelZoomFactor } from './camera'
import { CameraGesture } from './cameraGesture'
import type { Point } from './isometric'
import type { DoorStates } from './doors'
import type { DemoPlan, DemoPose } from './agentMotion'
import WeatherControls from '../weather/WeatherControls.vue'
import type { WeatherKind } from './weather'
import { LIGHTING_PRESETS, formatMinute, localMinute, parseMinute, phaseName } from './lighting'

const props = defineProps<{ agents: readonly AgentSnapshot[]; selectedId: string | null; doors: DoorStates; motionEnabled: boolean; demo: DemoPlan|null; sceneVisible: boolean; demoMessage: string }>()
const emit = defineEmits<{ select: [id: string]; toggleDoor: [id: string]; motion: [enabled: boolean]; stopDemo: []; demoPhase: [phase: DemoPose['phase']|'blocked'] }>()
const host = ref<HTMLDivElement | null>(null)
const weather=ref<WeatherKind>('clear')
const ready = ref(false)
const failed = ref(false)
const showLabels = ref(true)
const showSignals=ref(true)
const zoom = ref(1)
const minZoom = ref(1)
const lightingChoice=ref<'local'|keyof typeof LIGHTING_PRESETS|'custom'>('local')
const clockMinute=ref(localMinute())
const customTime=ref(formatMinute(clockMinute.value))
const lightingMinute=computed(()=>lightingChoice.value==='local'?clockMinute.value:
  lightingChoice.value==='custom'?(parseMinute(customTime.value)??clockMinute.value):LIGHTING_PRESETS[lightingChoice.value])
const lightingLabel=computed(()=>formatMinute(lightingMinute.value)+' · '+phaseName(lightingMinute.value))
let clockTimer:ReturnType<typeof setInterval>|undefined
function refreshClock(){clockMinute.value=localMinute()}
function changeLightingChoice(){
  if(lightingChoice.value==='local')refreshClock()
}
const gesture = new CameraGesture()
const dragging = ref(false)
const doorHover = ref(false)
let game: Phaser.Game | undefined
let scene: StudioScene | undefined
let observer: ResizeObserver | undefined

onMounted(() => {
  refreshClock()
  clockTimer=setInterval(refreshClock,15000)
  window.addEventListener('focus',refreshClock)
  document.addEventListener('visibilitychange',refreshClock)
  const element = host.value
  if (!element) return
  try {
    scene = new StudioScene(id => emit('select', id), () => { ready.value = true }, () => { failed.value = true },
      view => { zoom.value = view.zoom; minZoom.value = view.minZoom }, id => emit('toggleDoor', id), phase=>emit('demoPhase',phase))
    scene.setSnapshot(props.agents, props.selectedId)
    scene.setDoors(props.doors)
    scene.setMotionEnabled(props.motionEnabled)
    scene.setDemo(props.demo)
    scene.setSceneVisible(props.sceneVisible)
    scene.setLightingMinute(lightingMinute.value)
    scene.setWeather(weather.value)
    game = new Phaser.Game({
      type: Phaser.AUTO, parent: element, scene,
      width: Math.max(1, element.clientWidth), height: Math.max(1, element.clientHeight),
      backgroundColor: '#0b1220', pixelArt: true, antialias: false,
      audio: { noAudio: true }, input: { mouse: false, touch: false, keyboard: false }, scale: { mode: Phaser.Scale.NONE },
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
watch(() => props.doors, states => scene?.setDoors(states))
watch(() => props.demo, demo => scene?.setDemo(demo))
watch(() => props.motionEnabled, enabled => scene?.setMotionEnabled(enabled))
watch(() => props.sceneVisible, visible => scene?.setSceneVisible(visible))
watch(lightingMinute, minute=>scene?.setLightingMinute(minute))
watch(weather, kind=>scene?.setWeather(kind))
onBeforeUnmount(() => {
  if(clockTimer)clearInterval(clockTimer)
  window.removeEventListener('focus',refreshClock)
  document.removeEventListener('visibilitychange',refreshClock)
  gesture.reset()
  observer?.disconnect()
  game?.destroy(true)
  game = undefined
  scene = undefined
})
function toggleSignals(){showSignals.value=!showSignals.value;scene?.setSignalsVisible(showSignals.value)}
function toggleLabels() {
  showLabels.value = !showLabels.value
  scene?.setLabelsVisible(showLabels.value)
}
function screenPoint(event: MouseEvent): Point {
  const rect = host.value!.getBoundingClientRect()
  return { x: event.clientX - rect.left, y: event.clientY - rect.top }
}
function onPointerDown(event: PointerEvent) {
  if (!ready.value || !host.value || event.button !== 0) return
  host.value.focus({ preventScroll: true })
  host.value.setPointerCapture(event.pointerId)
  gesture.begin(event.pointerId, screenPoint(event))
  dragging.value = gesture.active
  doorHover.value = false
}
function onPointerMove(event: PointerEvent) {
  const change = gesture.move(event.pointerId, screenPoint(event))
  if (change) scene?.zoomBy(change.factor, change.from, change.to)
  if (!gesture.active && event.pointerType === 'mouse') doorHover.value = !!scene?.doorAt(screenPoint(event))
}
function onPointerUp(event: PointerEvent) {
  const p = screenPoint(event)
  const click = gesture.end(event.pointerId, p)
  dragging.value = gesture.active
  const el = host.value!
  if (el.hasPointerCapture(event.pointerId)) el.releasePointerCapture(event.pointerId)
  if (click && p.x >= 0 && p.x < el.clientWidth && p.y >= 0 && p.y < el.clientHeight) scene?.selectPoint(click)
}
function onPointerCancel(event: PointerEvent) {
  gesture.cancel(event.pointerId)
  dragging.value = gesture.active
  doorHover.value = false
}
function onWheel(event: WheelEvent) {
  if (!ready.value || !event.deltaY || event.ctrlKey || event.metaKey) return
  event.preventDefault()
  doorHover.value = false
  scene?.zoomBy(wheelZoomFactor(event.deltaY, event.deltaMode, host.value!.clientHeight), screenPoint(event))
}
function onKey(event: KeyboardEvent) {
  const offsets: Record<string, [number, number]> = { ArrowLeft: [-48, 0], ArrowRight: [48, 0], ArrowUp: [0, -48], ArrowDown: [0, 48] }
  const offset = offsets[event.key]
  if (offset) { event.preventDefault(); scene?.pan(...offset) }
  else if (event.key === '+' || event.key === '=') { event.preventDefault(); scene?.zoomBy(ZOOM_STEP) }
  else if (event.key === '-') { event.preventDefault(); scene?.zoomBy(1 / ZOOM_STEP) }
  else if (event.key === 'Home' || event.key === '0') { event.preventDefault(); scene?.resetView() }
}
</script>

<template>
  <div class="studio-viewport">
    <div class="studio-controls" aria-label="Studio camera controls">
      <button type="button" :disabled="!ready || zoom <= minZoom + 1e-9" aria-label="Zoom out" @click="scene?.zoomBy(1 / ZOOM_STEP)">−</button>
      <button type="button" :disabled="!ready || zoom >= MAX_ZOOM" aria-label="Zoom in" @click="scene?.zoomBy(ZOOM_STEP)">+</button>
      <output class="camera-zoom" aria-label="Native pixel zoom">{{ Math.round(zoom * 100) }}%</output>
      <button type="button" :disabled="!ready" @click="scene?.resetView()">Fit view</button>
      <button type="button" :disabled="!ready" :aria-pressed="showLabels" @click="toggleLabels">Room labels</button>
      <button type="button" :disabled="!ready" :aria-pressed="showSignals" @click="toggleSignals">Status signals</button>
      <button type="button" :disabled="!ready" :aria-pressed="motionEnabled" @click="emit('motion',!motionEnabled)">Animation</button>
      <button v-if="demo" type="button" @click="emit('stopDemo')">Stop demo</button>
      <span>Scroll or pinch to zoom · Drag to pan</span>
    </div>
    <div class="lighting-controls" aria-label="Studio lighting controls">
      <label>Lighting
        <select v-model="lightingChoice" @change="changeLightingChoice" aria-label="Lighting time">
          <option value="local">Local time (automatic)</option>
          <option value="dawn">Dawn preview</option>
          <option value="day">Day preview</option>
          <option value="dusk">Dusk preview</option>
          <option value="night">Night preview</option>
          <option value="custom">Custom time</option>
        </select>
      </label>
      <label v-if="lightingChoice==='custom'">Preview time
        <input v-model="customTime" type="time" aria-label="Custom lighting time" required />
      </label>
      <output class="lighting-time" aria-label="Studio lighting time">{{lightingChoice==='local'?'Local':'Preview'}} · {{lightingLabel}}</output>
    </div>
    <WeatherControls @weather="weather=$event" />
    <div v-if="showSignals" class="signal-legend" aria-label="Office status signals">
      <span><i data-signal="working" aria-hidden="true">•••</i> Working</span>
      <span><i data-signal="success" aria-hidden="true">✓</i> Completed</span>
      <span><i data-signal="awaiting_review" aria-hidden="true">▤</i> Review required</span>
      <span><i data-signal="failed" aria-hidden="true">!</i> Failed</span>
      <span><i data-signal="budget_blocked" aria-hidden="true">▣</i> Budget blocked</span>
      <span><i data-signal="waiting" aria-hidden="true">⌛</i> Waiting</span>
      <span><i data-signal="paused" aria-hidden="true">Ⅱ</i> Paused</span>
    </div>
    <div class="studio-canvas-wrap">
      <div ref="host" class="studio-canvas" :class="{ dragging, 'door-hover': doorHover && !dragging }" role="region" tabindex="0" aria-label="Interactive studio map. Arrow keys pan, plus and minus zoom, Home fits the map. Click a door to toggle it, or a room to inspect it. Use the room directory for keyboard-accessible door controls." @keydown="onKey"
        @pointerdown="onPointerDown" @pointermove="onPointerMove" @pointerup="onPointerUp"
        @pointerleave="doorHover = false" @pointercancel="onPointerCancel" @lostpointercapture="onPointerCancel" @wheel="onWheel" />
      <p v-if="failed" class="studio-message" role="status">Unable to start the studio renderer. Use the room directory below.</p>
      <p v-else-if="!ready" class="studio-message" role="status">Loading studio…</p>
    </div>
    <div class="studio-legend"><span>Click a door to open or close it · Click a room for details · Local demo only</span>
      <span v-if="demoMessage" class="demo-message" role="status" aria-live="polite">{{ demoMessage }}</span></div>
  </div>
</template>
