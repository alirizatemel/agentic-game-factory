import rawMap from '../../../../assets/factory/factory-studio.tmj?raw'
import { decodeGeometry } from './tiledGeometry'
import type { TiledMap } from './tiledGeometry'

export const tiledMap: TiledMap = JSON.parse(rawMap)
export const studioGeometry = decodeGeometry(tiledMap)
