import type Phaser from 'phaser'
import type { AgentSnapshot } from '../domain/snapshot'
import type { Point } from './isometric'
import { reconcileSignals, signalPixels } from './statusEffects'
import type { SignalState } from './statusEffects'

/** Independent of weather, lighting, hit surfaces and room labels. The
 * location is the fixed office workstation, not the demo walking agent. */
export class StatusRenderer {
  private states=new Map<string,SignalState>()
  private elapsed=0
  private lastFrame=-1
  private motion=true
  private shown=true
  private signals=new Map<string,Phaser.GameObjects.Graphics>()
  constructor(scene:Phaser.Scene,anchors:ReadonlyMap<string,Point>){
    for(const [id,p] of anchors)this.signals.set(id,scene.add.graphics()
      .setPosition(p.x,p.y-57).setDepth(99000).setVisible(false))
  }
  setSnapshot(agents:readonly AgentSnapshot[]){
    this.states=reconcileSignals(this.states,agents,this.elapsed,this.motion&&this.shown)
    this.render()
  }
  setMotion(enabled:boolean){
    this.motion=enabled
    if(!enabled)for(const state of this.states.values())state.successAt=null
    this.render()
  }
  setShown(shown:boolean){
    this.shown=shown
    if(!shown)for(const state of this.states.values())state.successAt=null
    this.render()
  }
  update(delta:number){
    if(!this.motion||!this.shown)return
    this.elapsed+=Math.min(100,Math.max(0,delta))
    const frame=Math.floor(this.elapsed/80)
    if(frame!==this.lastFrame){this.lastFrame=frame;this.render()}
  }
  private render(){
    for(const [id,g] of this.signals){
      const state=this.states.get(id),pixels=state&&this.shown?signalPixels(state,this.elapsed,this.motion):[]
      g.clear().setVisible(pixels.length>0)
      for(const p of pixels)g.fillStyle(p.color,p.alpha).fillRect(p.x,p.y,p.w,p.h)
    }
  }
  destroy(){for(const g of this.signals.values())g.destroy();this.signals.clear();this.states.clear()}
}
