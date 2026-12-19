import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { decodeGeometry } from '../src/scene/tiledGeometry.ts'
import { buildComposition } from '../src/scene/studioComposition.ts'
import { contains, unproject } from '../src/scene/isometric.ts'
import { lightingAt } from '../src/scene/lighting.ts'
import { WEATHER_KINDS, weatherFromCode, weatherLighting } from '../src/scene/weather.ts'
import { gardenParticles, gardenSurface, windowWeather } from '../src/scene/weatherArt.ts'
import { parseCities, parseCurrentWeather, searchCities, readCityWeather, WEATHER_REFRESH_MS } from '../src/weather/weatherService.ts'
const plan=decodeGeometry(JSON.parse(readFileSync(new URL('../../../assets/factory/factory-studio.tmj',import.meta.url))))
import { isGardenProp, stormAngle, isFlexibleProp, stormBend, stormRowShift } from '../src/scene/gardenPropWeather.ts'
test('documented WMO codes map safely to six weather conditions',()=>{
  const groups={clear:[0,1],cloudy:[2,3],fog:[45,48],rain:[51,53,55,56,57,61,63,65,66,67,80,81,82],snow:[71,73,75,77,85,86],storm:[95,96,99]}
  for(const [kind,codes] of Object.entries(groups))for(const code of codes)assert.equal(weatherFromCode(code),kind)
  for(const unknown of [null,undefined,4,94,100,'61',NaN])assert.equal(weatherFromCode(unknown),null)
})
test('weather preserves original lighting in clear and never changes lamp strength',()=>{
  for(const minute of [0,390,720,1080,1439]){
    const base=lightingAt(minute)
    assert.equal(weatherLighting(base,'clear'),base)
    for(const kind of WEATHER_KINDS){
      const p=weatherLighting(base,kind)
      assert.equal(p.fixturePower,base.fixturePower)
      assert.equal(p.poolAlpha,base.poolAlpha)
      assert.deepEqual(p.tones.fixture,base.tones.fixture)
      if(kind!=='clear')assert.notDeepEqual(p.tones.garden,base.tones.garden)
    }
  }
})
test('precipitation is deterministic, bounded to garden coordinates, moves and has no indoor spawn',()=>{
  const composition=buildComposition(plan)
  for(const garden of plan.gardens){
    for(const kind of ['rain','snow','storm']){
      const a=gardenParticles(garden,kind,0,123),b=gardenParticles(garden,kind,100,123)
      assert.ok(a.length>30&&a.length<=138);assert.notDeepEqual(a,b);assert.deepEqual(a,gardenParticles(garden,kind,0,123))
      for(const p of [...a,...b]){
        assert.ok(contains(garden,p.ground));assert.ok(p.height>=1&&p.height<=107)
        assert.ok(!plan.rooms.some(room=>contains(room.bounds,p.ground)))
      }
    }
    for(const kind of ['clear','cloudy','fog'])assert.equal(gardenParticles(garden,kind,0,123).length,0)
  }
  assert.equal(composition.filter(p=>p.kind==='window').length,48)
})
test('garden surface is clipped to exact footprint and snow leaves the water distinct',()=>{
  for(const garden of plan.gardens)for(const kind of ['rain','snow','fog','storm']){
    const r=gardenSurface(garden,plan.tile,kind,()=>false)
    let filled=0
    for(let y=0;y<r.height;y++)for(let x=0;x<r.width;x++){
      const offset=unproject(x+.5-r.width/2,y+.5-r.height/2,plan.tile)
      const a=r.pixels[(y*r.width+x)*4+3]
      if(!contains(garden,{x:garden.x+garden.width/2+offset.x,y:garden.y+garden.height/2+offset.y}))assert.equal(a,0)
      else if(a)filled++
    }
    assert.ok(filled>10000)
    if(kind==='snow'){
      const pond=gardenSurface(garden,plan.tile,kind,()=>true)
      assert.ok(pond.pixels.every((v,i)=>i%4!==3||v<50))
    }
  }
})
test('window overlays only draw on pane mask pixels across all conditions and animation phases',()=>{
  const mask={width:72,height:88,pixels:new Uint8ClampedArray(72*88*4)}
  for(let y=25;y<60;y++)for(let x=26;x<47;x++)if(x!==36&&y>25+(x-26)/2&&y<50+(x-26)/2)mask.pixels[(y*72+x)*4+3]=255
  for(const kind of WEATHER_KINDS)for(const elapsed of [0,80,500,1500]){
    const r=windowWeather(mask,kind,elapsed,73)
    let visible=0
    for(let i=3;i<r.pixels.length;i+=4){
      if(!mask.pixels[i])assert.equal(r.pixels[i],0)
      if(r.pixels[i])visible++
    }
    assert.equal(visible>0,kind!=='clear')
  }
  assert.notDeepEqual(windowWeather(mask,'rain',0,73).pixels,windowWeather(mask,'rain',500,73).pixels)
})
test('city parser rounds coordinates, rejects malformed responses and keeps a bounded result set',()=>{
  assert.deepEqual(parseCities({}),[])
  assert.throws(()=>parseCities({error:true}))
  assert.throws(()=>parseCities({results:{}}))
  const c=parseCities({results:[{id:12,name:'City',admin1:'Province',country:'Country',latitude:38.1567,longitude:27.3567},{id:13,name:'Bad',latitude:200,longitude:1}]})
  assert.deepEqual(c,[{id:12,label:'City, Province, Country',latitude:38.16,longitude:27.36}])
  assert.deepEqual(parseCurrentWeather({current:{weather_code:75}},123),{kind:'snow',code:75,retrievedAt:123})
  assert.throws(()=>parseCurrentWeather({current:{weather_code:100}}))
})
test('explicit city requests use only free service endpoints, no account or API key, with abort signal',async()=>{
  const requests=[],controller=new AbortController()
  const fetcher=async(url,opts)=>{requests.push([new URL(url),opts]);return {ok:true,json:async()=>requests.length===1?{results:[{id:1,name:'Example',latitude:37.1234,longitude:28.5678}]}:{current:{weather_code:61}}}}
  const cities=await searchCities('Example',controller.signal,fetcher)
  const result=await readCityWeather(cities[0],controller.signal,fetcher)
  assert.equal(result.kind,'rain')
  assert.equal(requests[0][0].hostname,'geocoding-api.open-meteo.com')
  assert.equal(requests[1][0].hostname,'api.open-meteo.com')
  assert.equal(requests[1][0].searchParams.get('latitude'),'37.12')
  assert.equal(requests[1][0].searchParams.get('longitude'),'28.57')
  for(const [url,opts] of requests){assert.equal(url.searchParams.has('apikey'),false);assert.equal(opts.credentials,'omit');assert.equal(opts.signal,controller.signal);assert.equal(opts.referrerPolicy,'no-referrer')}
  assert.equal(WEATHER_REFRESH_MS,900000)
  await assert.rejects(readCityWeather(cities[0],controller.signal,async()=>({ok:false})))
  await assert.rejects(searchCities('',controller.signal,fetcher))
})

test('outdoor prop weather includes all 24 garden objects but no indoor furniture',()=>{
  const placements=buildComposition(plan)
  const props=placements.filter(isGardenProp)
  assert.equal(props.length,24)
  assert.equal(props.filter(p=>p.frame==='garden-lantern').length,4)
  assert.equal(props.filter(p=>p.frame==='bench-garden').length,3)
  assert.equal(props.filter(p=>p.frame==='garden-stone').length,4)
  assert.equal(props.filter(p=>p.frame==='plant-pot').length,13)
  assert.ok(placements.some(p=>p.kind==='furniture'&&p.frame==='plant-pot'))
  assert.ok(props.every(p=>plan.gardens.some(g=>contains(g,p))))
})
test('storm gusts start at rest, move smoothly and vary by object mass without moving the pivot',()=>{
  const frames=['plant-pot','garden-lantern','bench-garden','garden-stone'],peaks=[]
  for(const frame of frames){
    assert.equal(stormAngle(frame,0,0),0)
    let max=0,min=0,previous=0
    for(let t=16;t<=10000;t+=16){
      const value=stormAngle(frame,t,2.4)
      assert.ok(Math.abs(value-previous)<.8)
      max=Math.max(max,value);min=Math.min(min,value);previous=value
    }
    assert.ok(max>0&&min<0)
    peaks.push(max)
  }
  assert.ok(peaks[0]>peaks[1]&&peaks[1]>peaks[2]&&peaks[2]>peaks[3])
  assert.ok(peaks[0]<8)
  assert.notEqual(stormAngle('plant-pot',1000,0),stormAngle('plant-pot',1000,3))
})
test('flexible weather cels keep pots and lantern pedestals pixel-stationary',()=>{
  for(const [frame,anchor,top,max] of [['plant-pot',34,11,5],['garden-lantern',41,6,3]]){
    assert.ok(isFlexibleProp(frame))
    assert.equal(stormBend(frame,0,2),0)
    const bends=new Set()
    for(let t=0;t<10000;t+=16)bends.add(stormBend(frame,t,2))
    assert.ok(Math.min(...bends)<0&&Math.max(...bends)>0)
    for(let bend=-max;bend<=max;bend++){
      assert.equal(stormRowShift(frame,bend,top),bend)
      for(let y=anchor;y<64;y++)assert.equal(stormRowShift(frame,bend,y),0)
      for(let y=0;y<63;y++){
        assert.ok(Math.abs(stormRowShift(frame,bend,y)-stormRowShift(frame,bend,y+1))<=1)
        assert.ok(Math.abs(stormRowShift(frame,bend,y))<=max)
      }
      assert.equal(stormRowShift(frame,0,top),0)
    }
  }
  assert.ok(!isFlexibleProp('bench-garden')&&!isFlexibleProp('garden-stone'))
  // The glowing glass and its halo are displaced by the same row
  // function, not a whole-image rotation.
  assert.equal(stormRowShift('garden-lantern',3,24),1)
  assert.equal(stormRowShift('garden-lantern',3,38),0)
})
