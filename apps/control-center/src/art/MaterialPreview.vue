<script setup lang="ts">
import { computed, ref } from 'vue'
import CharacterStudy from './CharacterStudy.vue'
import AnimationPreview from './AnimationPreview.vue'
import atlas from '../../../../assets/factory/art/studio-materials.json'
import atlasUrl from '../../../../assets/factory/art/studio-materials.png?url'

const scale = ref(2)
const checkerboard = ref(false)
type Frame = typeof atlas.frames[number]
const category = ref('All')
const categories = ['All', ...new Set(atlas.frames.map(frame => frame.group)), 'Character study', 'Character animation']
const scales = computed(() => category.value === 'Character base' ? [1, 2, 3, 5] : [1, 2, 3])
function selectCategory(name: string) {
  category.value = name
  if (name !== 'Character base' && scale.value === 5) scale.value = 3
}
const groups = computed(() => categories.filter(name => name !== 'All' && name !== 'Character study' && name !== 'Character animation' && (category.value === 'All' || category.value === name))
  .map(name => {
    const frames = atlas.frames.filter(frame => frame.group === name)
    const sections = name === 'Character base'
      ? [...new Set(frames.map(frame => frame.characterBase))]
        .map(base => ({ key: base ?? 'character', title: frames.find(frame => frame.characterBase === base)?.characterLabel ?? 'Character', frames: frames.filter(frame => frame.characterBase === base) }))
      : [{ key: name, title: '', frames }]
    return { name, sections }
  }))
function spriteStyle(frame: Frame) {
  const zoom = scale.value
  return {
    width: frame.width * zoom + 'px',
    height: frame.height * zoom + 'px',
    backgroundImage: `url("${atlasUrl}")`,
    backgroundSize: `${atlas.width * zoom}px ${atlas.height * zoom}px`,
    backgroundPosition: `-${frame.x * zoom}px -${frame.y * zoom}px`,
  }
}
</script>

<template>
  <section class="material-preview" :class="{ 'zoom-large': scale >= 3 }" aria-labelledby="materials-title">
    <div class="material-heading">
      <div><h2 id="materials-title">Studio materials</h2>
        <p class="muted">{{ atlas.frames.length }} frames · Cozy Chibi A · Character set approved</p>
      </div>
      <div v-if="category !== 'Character study' && category !== 'Character animation'" class="material-controls" aria-label="Material preview controls">
        <div class="material-scale" aria-label="Native pixel scale">
          <button v-for="n in scales" :key="n" type="button" :aria-pressed="scale === n" @click="scale = n">{{ n }}×</button>
        </div>
        <label><input v-model="checkerboard" type="checkbox"> Transparency grid</label>
      </div>
    </div>
    <div class="material-filters" aria-label="Material category">
      <button v-for="name in categories" :key="name" type="button" :aria-pressed="category === name" @click="selectCategory(name)">{{ name }}</button>
    </div>
    <CharacterStudy v-if="category === 'Character study'" />
    <AnimationPreview v-if="category === 'Character animation'" />
    <section v-for="group in groups" :key="group.name" class="material-group" :aria-label="group.name">
      <h3>{{ group.name }}</h3>
      <div v-for="part in group.sections" :key="part.key" class="material-subgroup">
        <h4 v-if="part.title">{{ part.title }}</h4>
        <div class="material-grid">
        <figure v-for="frame in part.frames" :key="frame.id" class="material-card">
          <div class="material-stage" :class="{ checkerboard }">
            <div class="material-sprite" :style="spriteStyle(frame)" role="img" :aria-label="frame.title" />
          </div>
          <figcaption>
            <strong>{{ frame.title }}</strong>
            <small>{{ frame.width }} × {{ frame.height }} px · Pivot {{ frame.pivot.x }}, {{ frame.pivot.y }}</small>
          </figcaption>
        </figure>
        </div>
      </div>
    </section>
  </section>
</template>

<style scoped>
.material-heading{display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap;margin-bottom:18px}
.material-heading p{font-size:13px;margin:0}.material-controls{display:flex;gap:14px;flex-wrap:wrap;align-items:center;font-size:13px;color:var(--muted)}
.material-scale{display:flex;gap:4px}.material-scale button{min-width:44px;min-height:44px;background:#1b2b43;border:1px solid var(--border);border-radius:5px}
.material-scale button[aria-pressed=true]{border-color:var(--amber);color:#ffd89a}
.material-controls label{display:flex;align-items:center;gap:6px;min-height:44px;cursor:pointer}
.material-controls input{accent-color:var(--amber)}
.zoom-large .material-grid{grid-template-columns:repeat(auto-fit,minmax(min(100%,236px),1fr))}.zoom-large .material-stage{height:280px}.material-filters{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:20px}.material-filters button{padding:8px 12px;min-height:40px;border:1px solid var(--border);border-radius:5px;background:#1b2b43;font-size:13px}.material-filters button[aria-pressed=true]{border-color:var(--amber);color:#ffd89a}.material-subgroup{margin:0 0 16px}.material-subgroup h4{font-size:13px;color:var(--muted);margin:0 0 8px}.material-group{margin-bottom:24px}.material-group h3{font-size:16px}
.material-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(152px,1fr));gap:10px}
.material-card{margin:0;border:1px solid var(--border);border-radius:6px;background:#111c30;overflow:hidden;min-width:0}
.material-stage{height:188px;background:#0b1220;display:grid;place-items:center;overflow:hidden;padding:4px}
.material-stage.checkerboard{background-color:#29384a;background-image:conic-gradient(#3b4b5f 25%,#29384a 0 50%,#3b4b5f 0 75%,#29384a 0);background-size:16px 16px}
.material-sprite{background-repeat:no-repeat;image-rendering:pixelated;flex:none}
.material-card figcaption{padding:10px 9px;min-height:62px}
.material-card strong{font-size:13px;display:block;line-height:1.3}
.material-card small{display:block;font-size:11px;color:var(--muted);margin-top:5px}
@media(max-width:420px){.material-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.material-stage{height:188px}.material-card figcaption{min-height:78px}.zoom-large .material-grid{grid-template-columns:1fr}}@media(max-width:360px){.material-grid{grid-template-columns:1fr}}
</style>
