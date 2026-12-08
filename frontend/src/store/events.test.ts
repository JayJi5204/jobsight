import { describe, expect, it } from 'vitest'

import type { DetectionEvent } from '@/types/event'
import { runningEvents, runningSeverityByCamera } from './events'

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

const levelOf = (events: DetectionEvent[]) => runningSeverityByCamera(events, NOW).get(1)

describe('runningSeverityByCamera', () => {
  it('끝났다는 말이 없으면 아직 이어지는 중이다', () => {
    expect(levelOf([event()])).toBe('warning')
  })

  it('영역이 빈 것이 찍히면 경보가 내려간다', () => {
    expect(levelOf([event({ endedAt: at(10_000) })])).toBeUndefined()
  })

  it('확인한 사건은 세지 않는다', () => {
    expect(levelOf([event({ status: 'ACKED' })])).toBeUndefined()
  })

  it('다른 카메라 것은 세지 않는다', () => {
    expect(levelOf([event({ cameraId: 2 })])).toBeUndefined()
  })

  // 추락·화재는 탐지가 끝을 알리지 않는다. 울타리가 없으면 그 한 건이 영영 서 있는다.
  it('끝났다는 말을 못 받아도 너무 묵으면 내려간다', () => {
    expect(levelOf([event({ detectedAt: at(11 * 60_000) })])).toBeUndefined()
  })

  it('여럿이면 제일 급한 것이 그 카메라의 색이다', () => {
    const loitering = event({ id: 1, kind: 'LOITERING' })
    const fire = event({ id: 2, kind: 'FIRE' })

    expect(levelOf([loitering, fire])).toBe('danger')
  })

  it('끝난 것과 이어지는 것이 섞이면 이어지는 쪽만 본다', () => {
    const done = event({ id: 1, kind: 'FIRE', endedAt: at(10_000) })
    const running = event({ id: 2, kind: 'LOITERING' })

    expect(levelOf([done, running])).toBe('caution')
  })
})

describe('runningEvents', () => {
  it('급한 것부터 선다', () => {
    const intrusion = event({ id: 1, kind: 'INTRUSION' })
    const fire = event({ id: 2, kind: 'FIRE' })
    const loitering = event({ id: 3, kind: 'LOITERING' })

    expect(runningEvents([loitering, intrusion, fire], NOW).map((e) => e.id)).toEqual([2, 1, 3])
  })

  it('같은 단계면 최근 것부터 선다', () => {
    const old = event({ id: 1, detectedAt: at(60_000) })
    const recent = event({ id: 2, detectedAt: at(5_000) })

    expect(runningEvents([old, recent], NOW).map((e) => e.id)).toEqual([2, 1])
  })

  it('끝났거나 묵은 것은 빠진다', () => {
    const done = event({ id: 1, endedAt: at(5_000) })
    const stale = event({ id: 2, detectedAt: at(11 * 60_000) })
    const acked = event({ id: 3, status: 'ACKED' })
    const running = event({ id: 4 })

    expect(runningEvents([done, stale, acked, running], NOW).map((e) => e.id)).toEqual([4])
  })
})
