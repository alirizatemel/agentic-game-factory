<script setup lang="ts">
import { computed, ref, onMounted, onBeforeUnmount, watch } from 'vue'
import atlas from '../../../../assets/factory/art/characters/cozy-motion.json'
import url from '../../../../assets/factory/art/characters/cozy-motion.png?url'
import type { Direction, Motion } from '../scene/agentMotion'
import { WALK_FRAME_COUNT, WALK_FRAME_MS } from '../scene/agentMotion'
const roles={neutral:'Studio lead',coder:'Coder',designer:'Designer',producer:'Producer',sound:'Sound designer',qa:'QA specialist',artist:'Concept artist',builder:'Build specialist'}
const role=ref<keyof typeof roles>('neutral')
const direction=ref<Direction>('se')
const mode=ref<Motion>('walk')
const playing=ref(!window.matchMedia('(prefers-reduced-motion: reduce)').matches)
const tick=ref(0)
const speed=ref(1)
const walkNames=['Contact A','Down A','Passing A','Up A','Contact B','Down B','Passing B','Up B']
const frames=computed(()=>atlas.frames.filter(f=>f.base===role.value+'-'+direction.value&&f.mode===mode.value))
const sequence=computed(()=>mode.value==='idle'?[0,0,0,0,0,1]:mode.value==='work'?[0,1,0,2]:Array.from({length:WALK_FRAME_COUNT},(_,i)=>i))
const frameIndex=computed(()=>sequence.value[tick.value%sequence.value.length])
const frame=computed(()=>frames.value[frameIndex.value])
let timer:ReturnType<typeof setInterval>|undefined
function startTimer(){
  if(timer)clearInterval(timer)
  timer=undefined
  if(playing.value)timer=setInterval(()=>tick.value++,(mode.value==='walk'?WALK_FRAME_MS:360)/speed.value)
}
function selectFrame(index:number){
  playing.value=false
  tick.value=sequence.value.indexOf(index)
}
watch([role,direction,mode],()=>{tick.value=0;startTimer()})
watch([playing,speed],startTimer)
onMounted(startTimer)
onBeforeUnmount(()=>{if(timer)clearInterval(timer)})
function style(f:typeof atlas.frames[number],scale:number){
  return {width:f.width*scale+'px',height:f.height*scale+'px',backgroundImage:'url("'+url+'")',
    backgroundSize:atlas.width*scale+'px '+atlas.height*scale+'px',backgroundPosition:`-${f.x*scale}px -${f.y*scale}px`}
}
</script>
<template>
  <section class="animation-preview" aria-label="Character animation preview">
    <div class="animation-controls">
      <label>Character <select v-model="role"><option v-for="(name,id) in roles" :key="id" :value="id">{{name}}</option></select></label>
      <label>Direction <select v-model="direction"><option v-for="d in ['ne','se','sw','nw']" :key="d" :value="d">{{d.toUpperCase()}}</option></select></label>
      <label>Animation <select v-model="mode"><option value="walk">Walk</option><option value="idle">Idle</option><option value="work">Work</option></select></label>
      <label>Speed <select v-model.number="speed" aria-label="Playback speed"><option :value="1">1×</option><option :value="0.5">0.5×</option></select></label>
      <button type="button" @click="playing=!playing">{{playing?'Pause':'Play'}}</button>
    </div>
    <div class="animation-stage">
      <div class="motion-cel" :style="style(frame,5)" role="img" :aria-label="roles[role]+' '+direction.toUpperCase()+' '+mode+' animation'" />
    </div>
    <div class="animation-frames" aria-label="Individual animation frames">
      <button v-for="(f,i) in frames" :key="f.id" type="button" :aria-pressed="i===frameIndex" @click="selectFrame(i)">
        <span class="motion-cel" :style="style(f,2)" aria-hidden="true"/><span>{{mode==='walk'?walkNames[i]:'Frame '+(i+1)}}</span>
      </button>
    </div>
  </section>
</template>
<style scoped>
.animation-preview{max-width:720px}.animation-controls{display:flex;align-items:end;flex-wrap:wrap;gap:12px;margin:16px 0}
.animation-controls label{font-size:13px;color:var(--muted);display:grid;gap:5px}
.animation-controls select,.animation-controls button,.animation-frames button{min-height:44px;background:#1b2b43;color:#e8edf4;border:1px solid var(--border);border-radius:5px;padding:8px 12px;font:inherit}
.animation-controls select{max-width:100%}.animation-stage{height:280px;display:grid;place-items:center;background:#0b1220;border:1px solid var(--border);border-radius:6px}
.motion-cel{display:block;background-repeat:no-repeat;image-rendering:pixelated;flex:none}
.animation-frames{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}
.animation-frames button{display:grid;justify-items:center;gap:5px;font-size:12px}
.animation-frames button[aria-pressed=true]{border-color:var(--amber);color:#ffd89a}
</style>
