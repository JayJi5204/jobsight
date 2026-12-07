/**
 * 탐지 영역. 침입과 배회는 보통 다른 자리라 따로 둔다 —
 * 침입은 문이나 펜스처럼 좁은 자리고, 배회는 마당 전체인 경우가 많다.
 *
 * 꼭짓점은 `[x, y]` 이고 **0~1 비율**이다. 픽셀로 두면 해상도나 모델 입력 크기를
 * 손댈 때 영역이 통째로 어긋난다. 탐지 쪽(`ai/src/jobsight/vision/area.py`)이
 * 같은 모양을 읽으므로, 이 모양을 바꾸면 양쪽이 같이 어긋난다.
 */
export type Vertex = [number, number]

export type Polygon = Vertex[]

export type AreaKind = 'intrusion' | 'loiter'

export interface DetectionArea {
  intrusion: Polygon
  loiter: Polygon
}

/** 다각형이 되는 가장 적은 꼭짓점 수 */
export const LEAST_VERTICES = 3

/** 영역이 비면 그 카메라는 그 종류를 판정하지 않는다 */
export const EMPTY_AREA: DetectionArea = { intrusion: [], loiter: [] }
