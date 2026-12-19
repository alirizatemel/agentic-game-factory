import { mixColor } from './lighting.ts'
import type { LightingProfile } from './lighting'
export const WEATHER_KINDS=['clear','cloudy','rain','snow','fog','storm'] as const
export type WeatherKind=typeof WEATHER_KINDS[number]
export const WEATHER_LABELS:Record<WeatherKind,string>={clear:'Clear',cloudy:'Cloudy',rain:'Rain',snow:'Snow',fog:'Fog',storm:'Storm'}
/** WMO weather codes from Open-Meteo current conditions. Unknown isn't live clear. */
export function weatherFromCode(code:unknown):WeatherKind|null{
  if(typeof code!=='number'||!Number.isInteger(code))return null
  if(code===0||code===1)return 'clear'
  if(code===2||code===3)return 'cloudy'
  if(code===45||code===48)return 'fog'
  if([51,53,55,56,57,61,63,65,66,67,80,81,82].includes(code))return 'rain'
  if([71,73,75,77,85,86].includes(code))return 'snow'
  if([95,96,99].includes(code))return 'storm'
  return null
}
const clouds:Record<WeatherKind,number>={clear:0,cloudy:.27,rain:.36,snow:.16,fog:.29,storm:.50}
/** Blend storm/cloud atmosphere with the existing time-of-day profile.
 * Never change fixture power, artwork, or the operational state.
 */
export function weatherLighting(base:LightingProfile,kind:WeatherKind):LightingProfile{
  if(kind==='clear')return base
  const t=clouds[kind]
  const cold=kind==='snow'?0xc9deec:kind==='fog'?0x8d9fae:0x657d9a
  const dim=kind==='storm'?0x10182c:0x233447
  const strength={office:.22,corridor:.55,garden:1,architecture:.7,fixture:0}
  return {...base,background:mixColor(base.background,dim,t*.65),
    tones:Object.fromEntries(Object.entries(base.tones).map(([group,tone])=>{
      const a=t*strength[group as keyof typeof strength]
      return [group,{dark:mixColor(tone.dark,dim,a*.30),light:mixColor(tone.light,cold,a)}]
    })) as LightingProfile['tones']}
}
