<script setup lang="ts">
import study from '../../../../assets/factory/art/studies/character-study.json'
import studyUrl from '../../../../assets/factory/art/studies/character-study.png?url'
import conceptUrl from '../../../../assets/factory/art/studies/character-concept.png?url'
import atlas from '../../../../assets/factory/art/studio-materials.json'
import atlasUrl from '../../../../assets/factory/art/studio-materials.png?url'
type Frame = { x:number; y:number; width:number; height:number }
const rows = [...new Set(study.frames.map(f=>f.role))].map(role=>{
  const alternatives=study.frames.filter(f=>f.role===role)
  const reference=atlas.frames.find(f=>f.id===alternatives[0].baseline)
  if(!reference) throw Error('Missing study baseline: '+role)
  return {role,title:alternatives[0].title,cards:[
    {id:'current-'+role,style:'Current',frame:reference,url:atlasUrl,size:atlas},
    ...alternatives.map(f=>({id:f.id,style:study.styles.find(s=>s.id===f.style)?.title??f.style,frame:f,url:studyUrl,size:study}))
  ]}
})
function spriteStyle(frame:Frame,url:string,size:{width:number;height:number},zoom:number){
  return {width:frame.width*zoom+'px',height:frame.height*zoom+'px',
    backgroundImage:'url("'+url+'")',backgroundSize:size.width*zoom+'px '+size.height*zoom+'px',
    backgroundPosition:-frame.x*zoom+'px '+(-frame.y*zoom)+'px'}
}
</script>

<template>
  <section aria-labelledby="study-title" class="character-study">
    <h3 id="study-title">Character art study</h3>
    <p class="muted">Style A was selected by the owner. Current shows the integrated Cozy Chibi character set; original studies remain for comparison.</p>
    <section v-for="row in rows" :key="row.role" :aria-label="row.title" class="study-row">
      <h4>{{ row.title }}</h4>
      <div class="study-grid">
        <figure v-for="(card,i) in row.cards" :key="card.id" class="study-card">
          <figcaption>{{ i===0?'Current · Cozy Chibi':String.fromCharCode(64+i)+' · '+card.style+(i===1?' (selected direction)':'') }}</figcaption>
          <div class="study-stage">
            <div class="study-sprite" role="img" :aria-label="row.title+' '+card.style+' 5×'" :style="spriteStyle(card.frame,card.url,card.size,5)" />
          </div>
          <div class="study-native"><div class="study-sprite" role="img" :aria-label="row.title+' '+card.style+' 1×'" :style="spriteStyle(card.frame,card.url,card.size,1)" /><small>1× game size</small></div>
        </figure>
      </div>
    </section>
    <details class="concept"><summary>Original concept artwork (not the native sprite)</summary><img :src="conceptUrl" alt="Three illustrated character style directions: compact chibi, adult RPG and studio miniature" loading="lazy" /></details>
  </section>
</template>

<style scoped>
.character-study h3{font-size:20px;margin:0 0 6px}.character-study p{margin:0 0 24px;font-size:13px}
.study-row{margin:20px 0}.study-row h4{font-size:14px;margin:0 0 10px;color:var(--muted)}
.study-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px}
.study-card{margin:0;border:1px solid var(--border);border-radius:6px;overflow:hidden;background:#111c30;min-width:0}
.study-card figcaption{padding:10px 8px;font-size:13px;font-weight:600;min-height:40px;color:#e8edf4}
.study-stage{background:#0b1220;display:grid;place-items:center;height:260px;padding:6px;overflow:hidden}
.study-sprite{background-repeat:no-repeat;image-rendering:pixelated;flex:none}
.study-native{display:flex;align-items:center;justify-content:center;min-height:66px;gap:10px;padding:8px;background:#26354a;color:#aabbd0}
.concept{margin-top:24px;color:var(--muted);font-size:13px}.concept summary{cursor:pointer;padding:10px 0}.concept img{display:block;max-width:100%;height:auto}
@media(max-width:950px){.study-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:460px){.study-grid{grid-template-columns:1fr}}
</style>
