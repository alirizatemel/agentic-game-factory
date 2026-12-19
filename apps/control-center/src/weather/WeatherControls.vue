<script setup lang="ts">
import { ref, computed, watch, onBeforeUnmount } from 'vue'
import { WEATHER_KINDS, WEATHER_LABELS } from '../scene/weather'
import type { WeatherKind } from '../scene/weather'
import { searchCities, readCityWeather, WEATHER_REFRESH_MS, WEATHER_TIMEOUT_MS } from './weatherService'
import type { City, CurrentWeather } from './weatherService'

const emit=defineEmits<{weather:[kind:WeatherKind]}>()
const mode=ref<WeatherKind|'live'>('clear')
const query=ref('')
const cities=ref<City[]>([])
const cityId=ref<number|null>(null)
const chosen=ref<City|null>(null)
const result=ref<CurrentWeather|null>(null)
const searchBusy=ref(false)
const fetchBusy=ref(false)
const searchMessage=ref('')
const weatherMessage=ref('')
let controller:AbortController|undefined
let timeout:ReturnType<typeof setTimeout>|undefined
let refresh:ReturnType<typeof setTimeout>|undefined
let generation=0
const candidate=computed(()=>cities.value.find(c=>c.id===cityId.value))
const updated=computed(()=>result.value?new Date(result.value.retrievedAt).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'}):'')
function stop(){
  generation++
  controller?.abort();controller=undefined
  if(timeout)clearTimeout(timeout)
  if(refresh)clearTimeout(refresh)
  timeout=refresh=undefined
  searchBusy.value=fetchBusy.value=false
}
function startRequest(){
  const token=++generation
  controller=new AbortController()
  timeout=setTimeout(()=>controller?.abort(),WEATHER_TIMEOUT_MS)
  return {token,signal:controller.signal}
}
function finish(token:number){
  if(token!==generation)return false
  if(timeout)clearTimeout(timeout)
  timeout=undefined;controller=undefined
  return true
}
watch(mode,value=>{
  stop();result.value=null;chosen.value=null;cities.value=[];cityId.value=null
  query.value='';searchMessage.value='';weatherMessage.value=''
  emit('weather',value==='live'?'clear':value)
})
async function lookup(){
  if(mode.value!=='live'||searchBusy.value||fetchBusy.value)return
  stop();chosen.value=null;result.value=null;cities.value=[];cityId.value=null;emit('weather','clear')
  weatherMessage.value='';searchMessage.value='Searching…';searchBusy.value=true
  const {token,signal}=startRequest()
  try{
    const found=await searchCities(query.value,signal)
    if(!finish(token))return
    cities.value=found;cityId.value=found[0]?.id??null
    searchMessage.value=found.length?'Select a city to enable live weather.':'No matching cities.'
  }catch{
    if(!finish(token))return
    searchMessage.value='City search unavailable. Try again or choose a preview.'
  }finally{if(token===generation)searchBusy.value=false}
}
function selectCity(){
  if(!candidate.value||mode.value!=='live'||searchBusy.value||fetchBusy.value)return
  stop();chosen.value=candidate.value;result.value=null;emit('weather','clear');void updateWeather()
}
async function updateWeather(){
  if(mode.value!=='live'||!chosen.value||fetchBusy.value)return
  fetchBusy.value=true;weatherMessage.value='Fetching current weather…'
  const city=chosen.value,{token,signal}=startRequest()
  try{
    const data=await readCityWeather(city,signal)
    if(!finish(token))return
    result.value=data;weatherMessage.value='';emit('weather',data.kind)
  }catch{
    if(!finish(token))return
    result.value=null;weatherMessage.value='Live weather unavailable · Clear fallback';emit('weather','clear')
  }finally{
    if(token===generation){
      fetchBusy.value=false
      refresh=setTimeout(updateWeather,WEATHER_REFRESH_MS)
    }
  }
}
onBeforeUnmount(stop)
</script>

<template>
  <div class="lighting-controls weather-controls" aria-label="Studio weather controls">
    <label>Weather
      <select v-model="mode" aria-label="Weather mode">
        <option value="clear">Clear (offline)</option>
        <option v-for="kind in WEATHER_KINDS.filter(k=>k!=='clear')" :key="kind" :value="kind">{{ WEATHER_LABELS[kind] }} preview</option>
        <option value="live">Live city weather</option>
      </select>
    </label>
    <output v-if="mode!=='live'" class="lighting-time" aria-label="Studio weather">{{mode==='clear'?'Clear · Offline':'Preview · '+WEATHER_LABELS[mode]}}</output>
    <template v-else>
      <form class="weather-search" @submit.prevent="lookup">
        <label>City <input v-model="query" type="search" minlength="2" maxlength="80" required placeholder="City name" aria-label="Weather city"/></label>
        <button type="submit" :disabled="searchBusy||fetchBusy||query.trim().length<2">Search</button>
      </form>
      <label v-if="cities.length">Location
        <select v-model.number="cityId" aria-label="Choose weather city">
          <option v-for="city in cities" :key="city.id" :value="city.id">{{city.label}}</option>
        </select>
      </label>
      <button v-if="cities.length" type="button" :disabled="!candidate||searchBusy||fetchBusy||(chosen?.id===candidate?.id)" @click="selectCity">Use city</button>
      <output class="lighting-time" aria-live="polite" aria-label="Studio weather">{{weatherMessage||(result&&chosen?chosen.label+' · '+WEATHER_LABELS[result.kind]+' · Updated '+updated:searchMessage||'Choose a city · Clear fallback')}}</output>
      <small class="weather-attribution">City queries and rounded city coordinates are sent to <a href="https://open-meteo.com/" target="_blank" rel="noopener noreferrer">Open-Meteo</a>, location data from <a href="https://www.geonames.org/" target="_blank" rel="noopener noreferrer">GeoNames</a>. Free non-commercial prototype use; no device location. Updates every 15 min while enabled.</small>
    </template>
  </div>
</template>
