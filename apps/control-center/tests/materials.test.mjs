import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { createHash } from 'node:crypto'
import { inflateSync } from 'node:zlib'

const root = new URL('../../../assets/factory/art/', import.meta.url)
const manifest = JSON.parse(readFileSync(new URL('studio-materials.json', root)))
const png = readFileSync(new URL(manifest.image, root))
const sha = data => createHash('sha256').update(data).digest('hex')
const frames = manifest.frames
const byId = id => frames.find(frame => frame.id === id)

// Decode the generated lossless RGBA PNG with standard-library zlib, including all PNG row filters.
function decodeRgba() {
  const width=png.readUInt32BE(16),height=png.readUInt32BE(20)
  assert.equal(png[24],8)
  assert.equal(png[25],6)
  assert.equal(png[28],0)
  const parts=[]
  let i=8
  while(i<png.length) {
    const len=png.readUInt32BE(i),type=png.toString('ascii',i+4,i+8)
    if(type==='IDAT')parts.push(png.subarray(i+8,i+8+len))
    i+=12+len
  }
  const raw=inflateSync(Buffer.concat(parts)),stride=width*4,out=Buffer.alloc(stride*height)
  const paeth=(a,b,c)=>{const p=a+b-c,pa=Math.abs(p-a),pb=Math.abs(p-b),pc=Math.abs(p-c);return pa<=pb&&pa<=pc?a:pb<=pc?b:c}
  assert.equal(raw.length,(stride+1)*height)
  for(let y=0;y<height;y++) {
    const filter=raw[y*(stride+1)]
    assert.ok(filter>=0&&filter<=4)
    for(let x=0;x<stride;x++) {
      const off=y*stride+x,a=x>=4?out[off-4]:0,b=y?out[off-stride]:0,c=y&&x>=4?out[off-stride-4]:0
      out[off]=(raw[y*(stride+1)+1+x]+[0,a,b,Math.floor((a+b)/2),paeth(a,b,c)][filter])&255
    }
  }
  return {width,height,out}
}
const decoded=decodeRgba()

test('original candidate atlas has a verified checksum, dimensions and provenance',()=>{
  assert.equal(sha(png),manifest.sha256)
  assert.equal(decoded.width,manifest.width)
  assert.equal(decoded.height,manifest.height)
  assert.equal(manifest.provenance.license,'MIT')
  assert.equal(manifest.provenance.thirdPartyArtwork,false)
  assert.equal(manifest.status,'candidate-awaiting-owner-review')
  assert.equal(frames.length,28)
  assert.equal(new Set(frames.map(f=>f.id)).size,frames.length)
})

test('every atlas sprite has hard alpha, exact per-frame hash and clear gutters',()=>{
  const taken=new Set()
  const {width,height,out}=decoded
  for(const f of frames) {
    assert.ok(f.x>=manifest.gutter&&f.y>=manifest.gutter)
    assert.ok(f.x+f.width+manifest.gutter<=width&&f.y+f.height+manifest.gutter<=height)
    assert.ok(f.pivot.x>=0&&f.pivot.x<f.width&&f.pivot.y>=0&&f.pivot.y<f.height)
    const rgba=Buffer.alloc(f.width*f.height*4)
    let visible=0,transparent=0
    for(let y=-manifest.gutter;y<f.height+manifest.gutter;y++)for(let x=-manifest.gutter;x<f.width+manifest.gutter;x++){
      const pixel=(f.y+y)*width+f.x+x,alpha=out[pixel*4+3]
      if(x<0||x>=f.width||y<0||y>=f.height) {assert.equal(alpha,0,f.id+' gutter');continue}
      assert.ok(!taken.has(pixel),f.id+' overlap')
      taken.add(pixel)
      assert.ok(alpha===0||alpha===255,f.id+' alpha')
      if(alpha===255)visible++;else transparent++
      out.copy(rgba,(y*f.width+x)*4,pixel*4,pixel*4+4)
    }
    assert.ok(visible>0&&transparent>0,f.id+' transparent silhouette')
    assert.equal(sha(rgba),f.rgbaSha256,f.id)
  }
})

test('tile, wall and character variants use consistent native dimensions and pivots',()=>{
  for(const f of frames.filter(f=>f.group==='Floors & gardens')){
    assert.deepEqual([f.width,f.height],[64,32])
    assert.deepEqual(f.pivot,{x:32,y:0})
  }
  for(const axis of ['x','y']) {
    const wall=byId('wall-'+axis),closed=byId('door-closed-'+axis),open=byId('door-open-'+axis),window=byId('window-'+axis),mask=byId('window-mask-'+axis)
    for(const f of [closed,open,window,mask]){
      assert.deepEqual([f.width,f.height,f.wallHeight],[wall.width,wall.height,64])
      assert.deepEqual(f.pivot,wall.pivot)
    }
    assert.notEqual(open.rgbaSha256,closed.rgbaSha256)
  }
  for(const dir of ['ne','se','sw','nw']){
    const f=byId('agent-neutral-'+dir)
    assert.deepEqual([f.width,f.height],[32,48])
    assert.deepEqual(f.pivot,{x:16,y:46})
  }
})

test('Phaser atlas uses exactly the manifest frames and normalized custom pivots',()=>{
  const atlas=JSON.parse(readFileSync(new URL('studio-materials.phaser.json',root)))
  assert.deepEqual(Object.keys(atlas.frames),frames.map(f=>f.id))
  for(const f of frames) {
    const a=atlas.frames[f.id]
    assert.deepEqual(a.frame,{x:f.x,y:f.y,w:f.width,h:f.height})
    assert.deepEqual(a.pivot,{x:f.pivot.x/f.width,y:f.pivot.y/f.height})
    assert.equal(a.trimmed,false)
    assert.equal(a.rotated,false)
  }
})
