import { api } from '@/api/http'
import type { Camera } from '@/types/camera'
import type { DetectionArea } from '@/types/area'

/** 등록된 카메라 목록. GET /api/cameras */
export const fetchCameras = async (signal?: AbortSignal): Promise<Camera[]> =>
  (await api.get<Camera[]>('/cameras', { signal })).data

/** 그 카메라의 탐지 영역. GET /api/cameras/{streamKey}/area */
export const fetchArea = async (streamKey: string, signal?: AbortSignal): Promise<DetectionArea> =>
  (await api.get<DetectionArea>(`/cameras/${encodeURIComponent(streamKey)}/area`, { signal })).data

/** 탐지 영역을 고친다. 침입과 배회를 한 묶음으로 보낸다. PUT /api/cameras/{streamKey}/area */
export const saveArea = async (streamKey: string, area: DetectionArea): Promise<DetectionArea> =>
  (await api.put<DetectionArea>(`/cameras/${encodeURIComponent(streamKey)}/area`, area)).data
