import { describe, expect, it } from 'vitest'

import type { DetectionEvent } from '@/types/event'
import { hasRunningOpen } from './events'

const NOW = Date.parse('2026-12-07T09:00:00Z')

const at = (msAgo: number) => new Date(NOW - msAgo).toISOString()

function event(over: Partial<DetectionEvent> = {}): DetectionEvent {
  return {
    id: 1,
    cameraId: 1,
    kind: 'INTRUSION',
    detectedAt: at(30_000),
    status: 'OPEN',
    ...over,
  }
}

describe('hasRunningOpen', () => {
  it('끝났다는 말이 없으면 아직 이어지는 중이다', () => {
    expect(hasRunningOpen([event()], 1, NOW)).toBe(true)
  })

  it('영역이 빈 것이 찍히면 멈춘다', () => {
    expect(hasRunningOpen([event({ endedAt: at(10_000) })], 1, NOW)).toBe(false)
  })

  it('확인한 사건은 세지 않는다', () => {
    expect(hasRunningOpen([event({ status: 'ACKED' })], 1, NOW)).toBe(false)
  })

  it('다른 카메라 것은 세지 않는다', () => {
    expect(hasRunningOpen([event({ cameraId: 2 })], 1, NOW)).toBe(false)
  })

  // 추락·화재는 탐지가 끝을 알리지 않는다. 울타리가 없으면 그 한 건이 영영 깜빡인다.
  it('끝났다는 말을 못 받아도 너무 묵으면 멈춘다', () => {
    expect(hasRunningOpen([event({ detectedAt: at(11 * 60_000) })], 1, NOW)).toBe(false)
  })

  it('한 건이라도 이어지는 중이면 참이다', () => {
    const done = event({ id: 1, endedAt: at(60_000) })
    const running = event({ id: 2 })

    expect(hasRunningOpen([done, running], 1, NOW)).toBe(true)
  })
})
