import test from 'node:test'
import assert from 'node:assert/strict'
import { fitCamera, resizeCamera, transformCamera, panCamera, screenToWorld, wheelZoomFactor, MAX_ZOOM } from '../src/scene/camera.ts'
import { CameraGesture } from '../src/scene/cameraGesture.ts'
const world={x:-752,y:-72,width:1888,height:1016}
const desktop={width:1080,height:700}
const center={x:192,y:436}
const close=(a,b)=>assert.ok(Math.abs(a-b)<1e-8,`${a} != ${b}`)
const closePoint=(a,b)=>{close(a.x,b.x);close(a.y,b.y)}

test('camera fits and centers the complete studio; fit cannot drift',()=>{
  for(const size of [desktop,{width:320,height:360},{width:1700,height:450}]){
    const v=fitCamera(size,world)
    assert.deepEqual(v.center,center)
    assert.ok(v.zoom*world.width<=size.width-32+1e-8)
    assert.ok(v.zoom*world.height<=size.height-32+1e-8)
    assert.deepEqual(panCamera(v,world,500,500),v)
    assert.deepEqual(transformCamera(v,world,.001),v)
  }
})
test('wheel/pinch preserve focal point away from bounds and respect zoom limits',()=>{
  const fit=fitCamera(desktop,world)
  const v=transformCamera(fit,world,2)
  const from={x:680,y:320},to={x:620,y:350}
  const anchor=screenToWorld(v,from)
  const next=transformCamera(v,world,1.25,from,to)
  closePoint(screenToWorld(next,to),anchor)
  assert.equal(transformCamera(next,world,100).zoom,MAX_ZOOM)
  assert.deepEqual(transformCamera(next,world,.001),fit)
  assert.equal(transformCamera(next,world,NaN),next)
})
test('bounded pan never leaves studio and keyboard distances are screen pixels',()=>{
  const v=transformCamera(fitCamera(desktop,world),world,2)
  close(panCamera(v,world,48,-48).center.x-v.center.x,48/v.zoom)
  close(panCamera(v,world,48,-48).center.y-v.center.y,-48/v.zoom)
  const far=panCamera(v,world,1e6,-1e6)
  close(far.center.x,world.x+world.width-(desktop.width/2-16)/v.zoom)
  close(far.center.y,world.y+(desktop.height/2-16)/v.zoom)
})
test('resizing fit refits; resizing zoomed view retains native zoom and center where possible',()=>{
  const fit=fitCamera(desktop,world),size={width:390,height:500}
  assert.deepEqual(resizeCamera(fit,size,world),fitCamera(size,world))
  const zoomed=panCamera(transformCamera(fit,world,2),world,60,40)
  const resized=resizeCamera(zoomed,size,world)
  close(resized.zoom,zoomed.zoom);closePoint(resized.center,zoomed.center)
  const enlarged=resizeCamera(resized,{width:1900,height:1300},world)
  assert.ok(enlarged.zoom>=enlarged.minZoom)
})
test('wheel normalizes line and page deltas and limits extreme input',()=>{
  assert.equal(wheelZoomFactor(16,0,500),wheelZoomFactor(1,1,500))
  assert.equal(wheelZoomFactor(500,0,500),wheelZoomFactor(1,2,500))
  assert.ok(wheelZoomFactor(-120,0,500)>1)
  assert.ok(wheelZoomFactor(120,0,500)<1)
})
test('click and small jitter select; drag releases do not select',()=>{
  const g=new CameraGesture()
  g.begin(1,{x:10,y:10})
  assert.equal(g.move(1,{x:12,y:12}),undefined)
  assert.deepEqual(g.end(1,{x:12,y:12}),{x:12,y:12})
  g.begin(2,{x:10,y:10})
  assert.deepEqual(g.move(2,{x:20,y:10}),{factor:1,from:{x:10,y:10},to:{x:20,y:10}})
  g.move(2,{x:10,y:10})
  assert.equal(g.end(2,{x:10,y:10}),undefined)
  assert.equal(g.active,false)
})
test('pinch uses both contacts; remaining finger can pan but never select',()=>{
  const g=new CameraGesture()
  g.begin(1,{x:0,y:0});g.begin(2,{x:100,y:0})
  assert.deepEqual(g.move(2,{x:150,y:0}),{factor:1.5,from:{x:50,y:0},to:{x:75,y:0}})
  assert.equal(g.end(2,{x:150,y:0}),undefined)
  assert.deepEqual(g.move(1,{x:10,y:0}),{factor:1,from:{x:0,y:0},to:{x:10,y:0}})
  assert.equal(g.end(1,{x:10,y:0}),undefined)
})
test('cancellation and lost capture cannot become room clicks',()=>{
  const g=new CameraGesture()
  g.begin(1,{x:0,y:0});g.cancel(1)
  assert.equal(g.end(1,{x:0,y:0}),undefined)
  g.begin(2,{x:0,y:0});g.begin(3,{x:100,y:0});g.cancel(3)
  assert.equal(g.end(2,{x:0,y:0}),undefined)
  g.begin(4,{x:1,y:1});assert.deepEqual(g.end(4,{x:1,y:1}),{x:1,y:1})
})
