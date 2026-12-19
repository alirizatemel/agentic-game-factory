import { weatherFromCode } from '../scene/weather.ts'
import type { WeatherKind } from '../scene/weather'
export const WEATHER_REFRESH_MS=15*60*1000
export const WEATHER_TIMEOUT_MS=8000
export type City={id:number;label:string;latitude:number;longitude:number}
export type CurrentWeather={kind:WeatherKind;code:number;retrievedAt:number}
type Fetcher=typeof fetch
function record(value:unknown):Record<string,unknown>|null{
  return value!==null&&typeof value==='object'&&!Array.isArray(value)?value as Record<string,unknown>:null
}
function validCoord(x:unknown,max:number):x is number{
  return typeof x==='number'&&Number.isFinite(x)&&Math.abs(x)<=max
}
export function parseCities(data:unknown):City[]{
  const body=record(data)
  if(!body||body.error===true)throw Error('City lookup failed')
  if(body.results===undefined)return []
  if(!Array.isArray(body.results))throw Error('Invalid city results')
  return body.results.flatMap(value=>{
    const r=record(value)
    if(!r||typeof r.id!=='number'||!Number.isSafeInteger(r.id)||typeof r.name!=='string'||!r.name.trim()||
      !validCoord(r.latitude,90)||!validCoord(r.longitude,180))return []
    const label=[r.name,r.admin1,r.country].filter((v):v is string=>typeof v==='string'&&v.trim()!=='')
    // Send only city-level coordinates, rounded to ~1 km, not device coordinates.
    return [{id:r.id,label:[...new Set(label)].join(', '),latitude:Math.round(r.latitude*100)/100,longitude:Math.round(r.longitude*100)/100}]
  }).slice(0,8)
}
export function parseCurrentWeather(data:unknown,now=Date.now()):CurrentWeather{
  const body=record(data),current=record(body?.current)
  const code=current?.weather_code,kind=weatherFromCode(code)
  if(body?.error===true||!kind)throw Error('Weather unavailable or unrecognized')
  return {kind,code:code as number,retrievedAt:now}
}
async function request(url:URL,signal:AbortSignal,fetcher:Fetcher){
  const response=await fetcher(url.toString(),{signal,credentials:'omit',referrerPolicy:'no-referrer',cache:'no-store'})
  if(!response.ok)throw Error('Weather service unavailable')
  return await response.json() as unknown
}
export async function searchCities(query:string,signal:AbortSignal,fetcher:Fetcher=fetch):Promise<City[]>{
  const name=query.trim()
  if(name.length<2||name.length>80)throw Error('Enter a city name (2–80 characters)')
  const url=new URL('https://geocoding-api.open-meteo.com/v1/search')
  url.search=new URLSearchParams({name,count:'8',language:'en',format:'json'}).toString()
  return parseCities(await request(url,signal,fetcher))
}
export async function readCityWeather(city:City,signal:AbortSignal,fetcher:Fetcher=fetch):Promise<CurrentWeather>{
  if(!validCoord(city.latitude,90)||!validCoord(city.longitude,180))throw Error('Invalid city coordinates')
  const url=new URL('https://api.open-meteo.com/v1/forecast')
  url.search=new URLSearchParams({latitude:city.latitude.toFixed(2),longitude:city.longitude.toFixed(2),current:'weather_code',timezone:'auto'}).toString()
  return parseCurrentWeather(await request(url,signal,fetcher))
}
