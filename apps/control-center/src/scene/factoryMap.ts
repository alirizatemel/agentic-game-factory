import rawMap from '../../../../assets/factory/factory-studio.tmj?raw'
import textureUrl from '../../../../assets/factory/factory-diagnostic.png?url'
import { decodeGeometry } from './tiledGeometry'
import type { TiledMap } from './tiledGeometry'

export const tiledMap: TiledMap = JSON.parse(rawMap)
export const tileTextureUrl = textureUrl
export const studioGeometry = decodeGeometry(tiledMap)
