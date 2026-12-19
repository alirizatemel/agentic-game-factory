<script setup lang="ts">
import { computed, ref, nextTick } from 'vue'
import StudioViewport from './scene/StudioViewport.vue'
import MaterialPreview from './art/MaterialPreview.vue'
import { mockSnapshot } from './data/mock'
import { MOCK_SCENARIOS, mockScenario } from './domain/mockScenarios'
import type { MockScenario } from './domain/mockScenarios'
import { findAgent, formatCost, statusLabels, summarize } from './domain/snapshot'
import { studioGeometry as plan } from './scene/factoryMap'
import { initialDoors, toggleDoor } from './scene/doors'
import { roomName } from './scene/roomInteraction'
import { buildComposition } from './scene/studioComposition'
import { planDemo, doorReserved } from './scene/agentMotion'
import type { DemoPlan, DemoPose } from './scene/agentMotion'
const composition=buildComposition(plan)
const scenario = ref<MockScenario>('mixed')
const snapshot = computed(() => mockScenario(mockSnapshot,scenario.value))
const summary = computed(() => summarize(snapshot.value))
const selectedId = ref<string | null>(null)
const showMaterials = ref(false)
const selected = computed(() => findAgent(snapshot.value, selectedId.value))
const selectedRoom = computed(() => plan.rooms.find(room => room.id === selectedId.value))
const sharedRooms = plan.rooms.filter(room => room.kind !== 'agent')
const doors = ref(initialDoors(plan))
const doorMessage = ref('')
const motionEnabled = ref(!window.matchMedia('(prefers-reduced-motion: reduce)').matches)
const demo = ref<DemoPlan|null>(null)
const demoMessage=ref('')
function changeScenario(){
  if(demo.value)stopDemo()
  demoMessage.value=''
}
function startDemo(id:string) {
  if(!motionEnabled.value||demo.value)return
  const result=planDemo(plan,composition,id,doors.value)
  if(!result.ok){
    demoMessage.value=result.reason==='closed'
      ? 'Open the '+result.doors.map(id=>roomName(plan.rooms.find(r=>r.id===id)!,snapshot.value.agents)).join(' and ')+' door'+(result.doors.length>1?'s':'')+' first.'
      : 'No clear route to Director Review.'
    return
  }
  demo.value=result.plan
  demoMessage.value='Demo: '+agentName(id)+' walking to Director Review.'
}
function agentName(id:string){return snapshot.value.agents.find(a=>a.id===id)?.name??id}
function stopDemo(){
  if(!demo.value)return
  const name=agentName(demo.value.agentId)
  demo.value=null
  demoMessage.value='Demo stopped. '+name+' reset to office.'
}
function changeMotion(enabled:boolean){
  motionEnabled.value=enabled
  if(!enabled)stopDemo()
}
function onDemoPhase(phase:DemoPose['phase']|'blocked'){
  if(!demo.value)return
  const name=agentName(demo.value.agentId)
  if(phase==='review')demoMessage.value='Demo: '+name+' reached Director Review.'
  else if(phase==='returning')demoMessage.value='Demo: '+name+' returning to office.'
  else if(phase==='complete'||phase==='blocked'){
    demo.value=null
    demoMessage.value=phase==='complete'?'Demo complete. '+name+' returned to office.':'Demo stopped: route blocked. '+name+' reset to office.'
  }
}
function changeDoor(id: string) {
  const room=plan.rooms.find(r=>r.id===id)
  if(!room)return
  if(doorReserved(demo.value,id)&&doors.value[id]==='open'){
    doorMessage.value=roomName(room,snapshot.value.agents)+' door stays open until the demo returns.'
    return
  }
  doors.value=toggleDoor(plan,doors.value,id)
  doorMessage.value=roomName(room,snapshot.value.agents)+' door '+(doors.value[id]==='open'?'opened':'closed')+'.'
}
const detailHeading = ref<HTMLElement | null>(null)
let previousFocus: HTMLElement | null = null
async function selectRoom(id: string) {
  if (!plan.rooms.some(room => room.id === id)) return
  previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null
  selectedId.value = id
  await nextTick()
  detailHeading.value?.focus()
}
async function closeDetail() {
  if (selectedId.value === null) return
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
      <div><span>Completed</span><strong class="completed-total">{{ summary.completed }}</strong></div>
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
        <div class="studio-heading">
          <div><p class="eyebrow">Factory floor</p><h2 id="scene-title">Studio scene</h2></div>
          <label class="scenario-control">Mock scenario
            <select v-model="scenario" aria-label="Mock scenario" @change="changeScenario">
              <option v-for="(label,key) in MOCK_SCENARIOS" :key="key" :value="key">{{ label }}</option>
            </select>
          </label>
        </div>
        <StudioViewport :agents="snapshot.agents" :selected-id="selectedId" :doors="doors" :motion-enabled="motionEnabled" :demo="demo" :scene-visible="!showMaterials" :demo-message="demoMessage" @select="selectRoom" @toggle-door="changeDoor" @motion="changeMotion" @stop-demo="stopDemo" @demo-phase="onDemoPhase" />
        <p class="door-message" role="status" aria-live="polite">{{ doorMessage }}</p>
        <h2>Agent directory</h2>
        <div class="directory">
          <button v-for="agent in snapshot.agents" :key="agent.id" type="button" :aria-pressed="selectedId === agent.id" @click="selectRoom(agent.id)">
            <strong>{{ agent.name }}</strong><span class="status" :data-status="agent.status">{{ statusLabels[agent.status] }}</span>
          </button>
        </div>
        <div class="shared-directory">
          <h2>Shared rooms</h2>
          <div class="directory">
            <button v-for="room in sharedRooms" :key="room.id" type="button" :aria-pressed="selectedId === room.id" @click="selectRoom(room.id)">
              <strong>{{ roomName(room,snapshot.agents) }}</strong><span class="status">{{ room.kind === 'director' ? 'Review room' : 'Support room' }}</span>
            </button>
          </div>
        </div>
        </div>
      </section>
      <aside v-if="selectedRoom && !showMaterials" class="details" aria-labelledby="agent-heading">
        <button type="button" class="close" @click="closeDetail">Close details</button>
        <p class="eyebrow">{{ selectedRoom.kind === 'agent' ? 'Agent office · Mock' : 'Shared room' }}</p>
        <h2 id="agent-heading" ref="detailHeading" tabindex="-1">{{ roomName(selectedRoom,snapshot.agents) }}</h2>
        <template v-if="selected">
          <p class="status" :data-status="selected.status">{{ statusLabels[selected.status] }}</p>
          <h3>{{ selected.status === 'success' ? 'Last completed task' : 'Current task' }}</h3><p>{{ selected.currentTask ?? 'No task' }}</p>
        </template>
        <p v-else-if="selectedRoom.kind === 'director'">Reserved for director reviews and approvals.</p>
        <p v-else-if="selectedRoom.kind === 'support'">Reserved for infrastructure and build support.</p>
        <div class="room-door">
          <div><span class="muted">Corridor door</span><strong>{{ doors[selectedRoom.id] === 'open' ? 'Open' : 'Closed' }}</strong></div>
          <button type="button" :disabled="doorReserved(demo,selectedRoom.id)" :title="doorReserved(demo,selectedRoom.id)?'Door reserved until the demo returns':undefined" @click="changeDoor(selectedRoom.id)">{{ doors[selectedRoom.id] === 'open' ? 'Close door' : 'Open door' }}</button>
        </div>
        <p v-if="doorReserved(demo,selectedRoom.id)" class="muted">Door reserved until the walking demo returns.</p>
        <div v-if="selected" class="room-demo">
          <button type="button" :disabled="!motionEnabled || !!demo" @click="startDemo(selected.id)">Demo walk to review &amp; back</button>
          <small v-if="!motionEnabled">Enable animation to run the walking demo.</small>
          <small v-else-if="demo">One walking demo at a time.</small>
        </div>
        <p class="muted">Door changes and motion are local demos. Execution and approvals are not connected.</p>
      </aside>
    </main>
    <footer>Foundation UI · Step 17 · Offline by default · No paid provider calls</footer>
  </div>
</template>
