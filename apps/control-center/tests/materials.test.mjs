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
  assert.equal(frames.length,46)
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

const retainedV1 = {
  "floor-office": "ad135c6d69e9fe6d085b5508bf1b1e3d456b9bfef2c32a0f57b0c2d35d3db07e",
  "floor-corridor": "848fb0155ca08d8cd21d30a6dbffc0965bb9caa9cdb506b07c8e2e53e135a225",
  "floor-review": "f5f41dfd9c21c5918c2e343ce02d94720cecb64b65395a0cfa7cf8cd71e24d8e",
  "floor-server": "1740757047aba147ace6b357393a405f211668ee411d04b5697eb3bee79f62e2",
  "garden-grass": "67d21de1725562c1ceda576112000cfb238314d88b04151b13712c8fb574ace8",
  "garden-gravel": "95de85c32df3c7eed37502dd2b12755eefd5ffef0b113b25700c07b971702660",
  "desk-workstation": "453a71396d8aa6343a75cf3a2f4d656df68dc4c381d6b4efaf020888b36c5688",
  "chair-office": "66d85cf95795c38fe562e826a29153a62503cf988e6ad8566afa95614059cf4a",
  "shelf-books": "4ac72b4755742f301c2e832d1e9b75b218dfcc97c81d4853b36c211cff4a99ec",
  "plant-pot": "26a9df9216aae5659b9d98645a4db9fc33e144aa426fd0f5c90ae5ad59cc28dd",
  "lamp-floor": "b20dcc6bc1c7f5f812175120c09fdfd1a328fe9896488f2aa0c5b8f55bfdf1b4",
  "server-rack": "a3ee69a30fdba96ffb3ee317b50fadfeae1ca9d45861a02a438d0a3af0016e90",
  "table-review": "390050ed7c78e5c80a0d59cc3fbbd3642447165cd59fcc9e8bf00fe8d1f3888b",
  "bench-garden": "ee2df2508ba63ce42ec90b372e4f7b8c13f3fa591d72785deaa5260c2ce7f9ea"
}

test('all previously accepted floors and furniture retain their exact pixel content',()=>{
  for(const [id,hash] of Object.entries(retainedV1)) assert.equal(byId(id).rgbaSha256,hash,id)
  assert.equal(frames.filter(f=>f.group==='Floors & gardens').length,13)
  assert.equal(frames.filter(f=>f.group==='Furniture & equipment').length,19)
})

function pixel(f,x,y) {
  const offset=((f.y+y)*decoded.width+f.x+x)*4
  return Array.from(decoded.out.subarray(offset,offset+4))
}
test('open door clears its aperture, extends beyond the jamb, and preserves lintel pixels',()=>{
  for(const axis of ['x','y']) {
    const open=byId('door-open-'+axis), closed=byId('door-closed-'+axis)
    const px=x=>axis==='x'?x:open.width-1-x
    // Center of the opening in the X projection, mirrored for Y.
    assert.equal(pixel(open,px(36),53)[3],0)
    assert.equal(pixel(closed,px(36),53)[3],255)
    for(let x=29;x<=44;x++) {
      const y=Math.round(70+(x-20)/2-58)
      assert.deepEqual(pixel(open,px(x),y),pixel(closed,px(x),y))
    }
    let projecting=0
    for(let x=55;x<=68;x++)for(let y=0;y<open.height;y++)if(pixel(open,px(x),y)[3]===255)projecting++
    assert.ok(projecting>100)
  }
})
test('front-facing character poses have visibly defined eye whites',()=>{
  for(const dir of ['se','sw']){
    const f=byId('agent-neutral-'+dir)
    let white=0
    for(let y=12;y<=19;y++)for(let x=0;x<f.width;x++){
      if(pixel(f,x,y).join(',')==='255,244,224,255') white++
    }
    assert.ok(white>=10)
  }
})
