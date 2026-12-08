import { endEvent, falsePositiveEvent, fetchEvents, reviewEvent } from '@/api/events'
import { messageOf } from '@/utils/apiError'
import { createStore, useStore } from '@/store/createStore'
import { SEVERITY_ORDER, severityOf } from '@/constants/events'
import type { DetectionEvent, Severity } from '@/types/event'

export interface EventFeed {
  status: 'loading' | 'ready' | 'error'
  events: DetectionEvent[]
  /** 마지막 갱신이 실패했으면 그 이유. 이미 받은 목록은 그대로 둔다 */
  error: string | null
}

/**
 * 카메라 목록보다 자주 받는다. 탐지가 붙으면 사건은 수시로 들어오고,
 * 윗줄 계수기와 깜빡이는 테두리가 그만큼 늦게 반응한다.
 */
const REFRESH_MS = 10_000
const RETRY_MS = 5_000

/**
 * 사건 목록. 화면 여럿이 같은 목록을 본다 — 계수기도 분포도 경보 칸도 카메라 테두리도.
 *
 * 한 군데서 받아 나눠 쓰는 것은 숫자가 어긋나지 않게 하기 위해서다. 화면마다 따로 받으면
 * 같은 순간에 계수기는 셋, 목록은 둘이 되는 자리가 생긴다.
 *
 * 갱신이 실패해도 받아 둔 목록은 지우지 않는다. 백엔드가 잠깐 끊겼다고 방금까지 보던
 * 경보를 화면에서 걷어내면, 당직자는 상황이 끝난 줄 안다.
 */
const store = createStore<EventFeed>({ status: 'loading', events: [], error: null }, () => {
  const load = async () => {
    try {
      const events = await fetchEvents()
      store.set({ status: 'ready', events, error: null })
    } catch (e) {
      const message = messageOf(e, '사건 목록을 받지 못했습니다', '서버에 연결하지 못했습니다')
      store.set((prev) =>
        prev.status === 'ready' ? { ...prev, error: message } : { status: 'error', events: [], error: message },
      )
    }
    window.setTimeout(load, store.get().error ? RETRY_MS : REFRESH_MS)
  }
  void load()
})

export function useEventFeed(): EventFeed {
  return useStore(store)
}

export function useEvents(): DetectionEvent[] {
  return useStore(store).events
}

/**
 * 확인 처리. 서버에 먼저 알리고, 돌아온 사건으로 목록을 갈아 끼운다.
 *
 * 누르자마자 화면부터 바꾸는 길(낙관적 갱신)도 있지만 쓰지 않았다. 확인 처리는 "이 경보는
 * 내가 봤다"는 기록이라, 서버에 안 닿았는데 꺼진 것처럼 보이면 그 경보는 아무도 다시 안 본다.
 */
/** 닿았으면 true. 부르는 쪽이 화면을 바꿀지 말지 여기서 가린다 */
async function send(
  id: number,
  call: (id: number) => Promise<DetectionEvent>,
  failed: string,
): Promise<boolean> {
  try {
    const updated = await call(id)
    store.set((prev) => ({ ...prev, events: prev.events.map((e) => (e.id === id ? updated : e)) }))
    return true
  } catch (e) {
    store.set((prev) => ({ ...prev, error: messageOf(e, failed, '서버에 연결하지 못했습니다') }))
    return false
  }
}

export async function ackEvent(id: number): Promise<boolean> {
  return send(id, reviewEvent, '확인 처리를 못 했습니다')
}

/**
 * 대응 종료. 진짜 사건이었고 할 일이 끝났다는 뜻이다.
 *
 * 경보 칸에서 내려가고 카메라 테두리도 꺼진다. 그래서 서버가 받은 것을 확인하고 나서
 * 화면을 바꾼다 — 안 닿았는데 꺼지면 아직 진행 중인 사건이 사라진 것처럼 보인다.
 */
export async function closeEvent(id: number): Promise<boolean> {
  return send(id, endEvent, '사건을 종료하지 못했습니다')
}

/**
 * 오탐 처리. 사건이 아니었다는 뜻이다.
 *
 * 종료와 따로 두는 것은 화면 때문이 아니라 기록 때문이다. 감지 모델이 얼마나 틀리는지는
 * 그 자리에서 본 사람이 눌러 준 이 한 번으로만 알 수 있다.
 */
export async function markFalsePositive(id: number): Promise<boolean> {
  return send(id, falsePositiveEvent, '오탐 처리를 못 했습니다')
}

/**
 * 끝났다는 말을 못 받은 사건이라도 이만큼 지나면 경보를 내린다.
 *
 * 탐지가 끝을 알리지 않는 종류(추락·화재)와, 보낸 것이 중간에 사라진 경우를 막는
 * 울타리다. 이것이 없으면 그런 사건 하나가 영상 위에 영영 서 있는다.
 */
const STALE_MS = 10 * 60_000

/** 지금 이어지는 중인가. 확인 전이고, 끝났다는 말이 없고, 울타리 안이다 */
const isRunning = (e: DetectionEvent, now: number, stale: number): boolean =>
  e.status === 'OPEN' && !e.endedAt && now - Date.parse(e.detectedAt) < stale

/**
 * 지금 이어지는 중인 사건이 걸린 카메라와 그 카메라의 가장 높은 단계.
 * 한 카메라에 여러 건이 걸려 있으면 제일 급한 것이 그 카메라의 색이 된다.
 *
 * `endedAt` 은 탐지가 영역이 빈 것을 보고 찍는다. 비어 있다는 것은 그 사람이 아직
 * 영역 안에 있다는 뜻이고, 그동안만 영상에 경보가 선다.
 *
 * **확인 안 됐다는 것과 지금 벌어지는 중이라는 것은 다르다.** 아무도 확인을 누르지
 * 않으면 사건은 밤새 OPEN 으로 남는다. 그동안 내내 영상 위에 경보가 서 있으면, 영상은
 * 「지금 저기가 어떤가」를 더는 말하지 못한다 — 늘 켜져 있는 등은 아무 말도 하지 않는다.
 * 안 본 사건이 몇 건인지는 경보 칸이 세고 있다. 그쪽이 그 일을 하는 자리다.
 */
export function runningSeverityByCamera(
  events: DetectionEvent[],
  now: number,
  stale = STALE_MS,
): Map<number, Severity> {
  const out = new Map<number, Severity>()
  for (const e of events) {
    if (!isRunning(e, now, stale)) continue

    const level = severityOf(e.kind)
    const found = out.get(e.cameraId)
    if (found === undefined || SEVERITY_ORDER.indexOf(level) < SEVERITY_ORDER.indexOf(found)) {
      out.set(e.cameraId, level)
    }
  }
  return out
}

/**
 * 지금 이어지는 중인 사건. 급한 것부터, 같으면 최근 것부터.
 *
 * 실시간 화면이 어느 것을 먼저 열어 줄지 고르는 데 쓴다. 불과 침입이 같이 걸려 있으면
 * 불이 먼저다 — 둘 다 뜬 자리에서 먼저 보여 줄 것은 하나뿐이다.
 */
export function runningEvents(events: DetectionEvent[], now: number, stale = STALE_MS): DetectionEvent[] {
  return events
    .filter((e) => isRunning(e, now, stale))
    .sort(
      (a, b) =>
        SEVERITY_ORDER.indexOf(severityOf(a.kind)) - SEVERITY_ORDER.indexOf(severityOf(b.kind)) ||
        b.detectedAt.localeCompare(a.detectedAt),
    )
}
