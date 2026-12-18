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
  assert.equal(frames.length,74)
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

const retainedV2 = {
  "floor-office": "ad135c6d69e9fe6d085b5508bf1b1e3d456b9bfef2c32a0f57b0c2d35d3db07e",
  "floor-corridor": "848fb0155ca08d8cd21d30a6dbffc0965bb9caa9cdb506b07c8e2e53e135a225",
  "floor-review": "f5f41dfd9c21c5918c2e343ce02d94720cecb64b65395a0cfa7cf8cd71e24d8e",
  "floor-server": "1740757047aba147ace6b357393a405f211668ee411d04b5697eb3bee79f62e2",
  "garden-grass": "67d21de1725562c1ceda576112000cfb238314d88b04151b13712c8fb574ace8",
  "garden-gravel": "95de85c32df3c7eed37502dd2b12755eefd5ffef0b113b25700c07b971702660",
  "floor-parquet": "7dfd8db4c77060a7bbeed09e78ba5cf37f7a396b5c483af7e8b71513de26ab01",
  "floor-checker": "ac75d9c06cc72c9f5625f8891e8e44425c943d891842e0656f367c6878c5daa2",
  "floor-carpet": "17cf4fa87df6003fdb5866a36b576db6f24b55ff9706826c07b48ff9880d3a31",
  "floor-concrete": "fbc0d6625693327c138f569464cd61f32b1c78d26337f052a0613226a521b814",
  "garden-paver": "65be8903ffead27362a662802e05030aec67d51cfd55273d99d43314c8a064bf",
  "garden-water": "6e9ae951a24adc873dad6d2f425e4f136fc1df2c1349ba541f099ebf076c299d",
  "garden-flowers": "c10239ff45bbd0ee68535e47de05b77a139b33e8ca1af3fb0d55fe8de268be7e",
  "wall-x": "0583018d9e10b047764df58df1f1cd740f0ca45b7697029cc592d4c69d41368d",
  "wall-y": "65eca3f75d1b31a354eb6847185b1c8daa3aeeba412a07bcc0cda860ce210fcd",
  "door-closed-x": "399c88362ed6197a706728e5337a1ed9885dc4ded425892c942a85ecd4841c69",
  "door-closed-y": "002e72d9f09ba521794ab3ac9618e100a59ed7b2287706cf5b25fc7ce4cd1ccb",
  "door-open-x": "b0cb6e2abbe7571e2476b17b728abc5bbbc9aec28f64d805b9bbe0fa9629e7f9",
  "door-open-y": "484d18918cab40667ab883b6015445ecaa1ec0d4bc0fb7743d3fd6f284833656",
  "window-x": "bf3531f9b33c5f07a9fc83e30f44ca09158ce8f71ab67cbcb3c2286302c8b7a9",
  "window-y": "3b14136837fd5c5eb3dce3be7dba727a90e1d22520b4cfbff9ce13b63763a782",
  "window-mask-x": "d1ee555457af4df067f61c1c4fa9f0c7c7823c652d6f82f1096316f778f54f9d",
  "window-mask-y": "d7f839950cf7b1895b6cee2d4ae20cd132cdbb9a12751aab60645b6d1b50c4b6",
  "desk-workstation": "453a71396d8aa6343a75cf3a2f4d656df68dc4c381d6b4efaf020888b36c5688",
  "plant-pot": "26a9df9216aae5659b9d98645a4db9fc33e144aa426fd0f5c90ae5ad59cc28dd",
  "table-review": "390050ed7c78e5c80a0d59cc3fbbd3642447165cd59fcc9e8bf00fe8d1f3888b",
  "bench-garden": "ee2df2508ba63ce42ec90b372e4f7b8c13f3fa591d72785deaa5260c2ce7f9ea",
  "table-coffee": "cacab2b755d0ea07414a07633d38de11893fec2b64072a0b27b74b52c6420f03",
  "cabinet-files": "9042745e7d83bb6cfd541c8942b049cd5ac1b5ed644ed7acdd94b7b300f19ddc",
  "printer-copier": "a5db1634c44da842706736db223a5677a9e85148a3377bbfc938b35888d53091",
  "garden-stone": "a4d283e78007484a1b226ed76f2a40f2aa3e15303702769db2ea36a07496371d",
  "garden-lantern": "33a7042b4e2df5c5ec777e3cb1f0510279e32203f95b684d88b4ffe82a285074",
  "agent-neutral-ne": "a30769b12a95f8ce2a6087b550d1f8b721f89a64ae2b19aa3af7a02261029950",
  "agent-neutral-se": "47cca0e79c8f7dc1158c8df6817b04139f7e260f42ceb0a3d44160112e6d6ed1",
  "agent-neutral-sw": "018ede59c1b23db248f9f0aab3e3b1a47b71ef305c0067c4379c434dc61dda51",
  "agent-neutral-nw": "d993247e8cc8ee9132669368b8831a24820d74cf9ae2e01ba9736fae9da97529"
}
test('retained floors, doors, neutral poses and other unchanged art preserve prior pixels',()=>{
  for(const [id,hash] of Object.entries(retainedV2)) assert.equal(byId(id).rgbaSha256,hash,id)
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

test('eight distinct character bases have four directional poses and consistent feet pivots',()=>{
  const chars=frames.filter(f=>f.group==='Character base')
  assert.equal(chars.length,32)
  const bases=[...new Set(chars.map(f=>f.characterBase))]
  assert.equal(bases.length,8)
  for(const base of bases) {
    const poses=chars.filter(f=>f.characterBase===base)
    assert.deepEqual(poses.map(f=>f.orientation).sort(),['ne','nw','se','sw'])
    for(const f of poses) {
      assert.equal(f.id,'agent-'+base+'-'+f.orientation)
      assert.deepEqual([f.width,f.height],[32,48])
      assert.deepEqual(f.pivot,{x:16,y:46})
    }
  }
  for(const dir of ['ne','se','sw','nw']) {
    assert.equal(new Set(chars.filter(f=>f.orientation===dir).map(f=>f.rgbaSha256)).size,8)
  }
})
test('furniture silhouettes do not touch or clip against frame edges',()=>{
  for(const f of frames.filter(f=>f.group==='Furniture & equipment')) {
    for(let x=0;x<f.width;x++) {
      assert.equal(pixel(f,x,0)[3],0,f.id+' top')
      assert.equal(pixel(f,x,f.height-1)[3],0,f.id+' bottom')
    }
    for(let y=0;y<f.height;y++) {
      assert.equal(pixel(f,0,y)[3],0,f.id+' left')
      assert.equal(pixel(f,f.width-1,y)[3],0,f.id+' right')
    }
  }
  for(const id of ['shelf-books','lamp-floor','server-rack','board-planning','desk-dual-monitor']) {
    assert.deepEqual([byId(id).width,byId(id).height],[64,72])
    assert.deepEqual(byId(id).pivot,{x:32,y:56})
  }
})
