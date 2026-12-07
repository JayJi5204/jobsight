import { useCallback, useEffect, useRef, useState, type PointerEvent as ReactPointerEvent } from 'react'
import { fetchArea, saveArea } from '@/api/cameras'
import { Button } from '@/components/atoms/Button'
import { Segmented } from '@/components/atoms/Segmented'
import { EmptyState } from '@/components/molecules/EmptyState'
import { Row } from '@/components/molecules/SettingRow'
import { frameUrl } from '@/constants/stream'
import { useElementSize } from '@/hooks/useElementSize'
import { EMPTY_AREA, LEAST_VERTICES, type AreaKind, type DetectionArea, type Polygon, type Vertex } from '@/types/area'

/**
 * 탐지 영역을 그리는 자리.
 *
 * **라이브가 아니라 정지 화면 위에 그린다.** 움직이는 영상 위에서 점을 찍으면 기준이
 * 계속 달라져 같은 자리를 짚기 어렵고, 설정 화면이 떠 있는 동안 go2rtc 송출을 하나
 * 붙들고 있게 된다 — 서버 탭의 감시 중 개수까지 그만큼 늘어난다. 장면이 바뀌었으면
 * 새로 받으면 된다.
 *
 * **그림은 캔버스에 그린다.** go2rtc 가 `Cache-Control: no-cache` 를 달고 ETag 도 주지
 * 않아서, 미리 받아 둔 장면이라도 `<img>` 의 주소를 갈면 브라우저가 들고 있던 것을 버리고
 * 다시 받는다 — 그동안 화면이 검게 빈다. 받아 둔 그림을 캔버스에 그리는 것은 네트워크를
 * 타지 않으므로, 새 장면이 다 올 때까지 이전 장면이 그대로 남는다.
 *
 * 담는 칸의 비율을 받은 그림의 비율로 맞춘다. 그래야 레터박스가 생기지 않아 그림과
 * 덮은 캔버스가 한 픽셀도 어긋나지 않는다 — 어긋나면 그린 영역과 판정하는 영역이 달라진다.
 *
 * 조작은 지도 도구와 같게 둔다: 빈 곳을 눌러 추가, 끌어서 이동, 두 번 눌러 삭제.
 */

const KINDS = [
  { value: 'intrusion' as const, label: '침입' },
  { value: 'loiter' as const, label: '배회' },
]

const KIND_NAME: Record<AreaKind, string> = { intrusion: '침입', loiter: '배회' }

const OTHER: Record<AreaKind, AreaKind> = { intrusion: 'loiter', loiter: 'intrusion' }

/** 보이는 손잡이 반지름 */
const HANDLE_R = 7

/** 손잡이를 누르는 자리. 지름 44px 이 되어야 손으로도 잡힌다 */
const HIT_R = 22

const FALLBACK_RATIO = 16 / 9

type Tone = 'muted' | 'warn' | 'danger' | 'ok'

const TONE: Record<Tone, string> = {
  muted: 'text-muted',
  warn: 'text-warn',
  danger: 'text-crit-ink',
  ok: 'text-ok',
}

const HELP = '빈 곳을 눌러 꼭짓점을 추가하고, 손잡이를 끌어 옮깁니다. 손잡이를 두 번 누르면 지워집니다.'

const clamp = (n: number) => Math.min(1, Math.max(0, n))

const dots = (polygon: Polygon, w: number, h: number) =>
  polygon.map((v) => `${v[0] * w},${v[1] * h}`).join(' ')

export function AreaEditor({ streamKey }: { streamKey: string }) {
  const box = useRef<HTMLDivElement>(null)
  const drag = useRef<number | null>(null)
  const { width, height } = useElementSize(box)

  const bed = useRef<HTMLCanvasElement>(null)

  const [ratio, setRatio] = useState(FALLBACK_RATIO)
  const [fetching, setFetching] = useState(false)
  const [area, setArea] = useState<DetectionArea>(EMPTY_AREA)
  const [kind, setKind] = useState<AreaKind>('intrusion')
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading')
  const [dirty, setDirty] = useState(false)
  const [saving, setSaving] = useState(false)
  const [note, setNote] = useState<{ text: string; tone: Tone }>({ text: HELP, tone: 'muted' })

  // 다 받은 뒤에 바꿔 끼운다. 받는 동안 이전 장면이 남아 있어야, 찍어 둔 꼭짓점이
  // 어디를 가리키는지 놓치지 않는다.
  const grab = useCallback(() => {
    const probe = new Image()

    setFetching(true)

    probe.onload = () => {
      const canvas = bed.current
      if (canvas !== null && probe.naturalWidth > 0 && probe.naturalHeight > 0) {
        canvas.width = probe.naturalWidth
        canvas.height = probe.naturalHeight
        canvas.getContext('2d')?.drawImage(probe, 0, 0)
        setRatio(probe.naturalWidth / probe.naturalHeight)
      }
      setFetching(false)
    }

    probe.onerror = () => {
      setFetching(false)
      setNote({ text: '카메라 화면을 받지 못했습니다. 영상이 오고 있는지 확인하세요.', tone: 'warn' })
    }

    probe.src = `${frameUrl(streamKey)}&t=${Date.now()}`
  }, [streamKey])

  useEffect(grab, [grab])

  useEffect(() => {
    const ac = new AbortController()
    setStatus('loading')
    setDirty(false)
    setNote({ text: HELP, tone: 'muted' })
    fetchArea(streamKey, ac.signal)
      .then((got) => {
        setArea({ intrusion: got.intrusion ?? [], loiter: got.loiter ?? [] })
        setStatus('ready')
      })
      .catch(() => {
        if (!ac.signal.aborted) setStatus('error')
      })
    return () => ac.abort()
  }, [streamKey])

  const current = area[kind]
  const other = area[OTHER[kind]]

  const change = (next: Polygon) => {
    setArea((old) => (kind === 'intrusion' ? { ...old, intrusion: next } : { ...old, loiter: next }))
    setDirty(true)
    setNote({ text: HELP, tone: 'muted' })
  }

  const spot = (e: ReactPointerEvent): Vertex => {
    const r = e.currentTarget.getBoundingClientRect()
    return [clamp((e.clientX - r.left) / r.width), clamp((e.clientY - r.top) / r.height)]
  }

  const down = (e: ReactPointerEvent<SVGSVGElement>) => {
    const held = (e.target as SVGElement).dataset?.vertex
    if (held !== undefined) {
      drag.current = Number(held)
      ;(e.target as SVGElement).setPointerCapture(e.pointerId)
      return
    }
    change([...current, spot(e)])
  }

  const move = (e: ReactPointerEvent<SVGSVGElement>) => {
    const at = drag.current
    if (at === null) return
    const next = [...current]
    next[at] = spot(e)
    change(next)
  }

  const save = () => {
    setSaving(true)
    saveArea(streamKey, area)
      .then((saved) => {
        setArea({ intrusion: saved.intrusion ?? [], loiter: saved.loiter ?? [] })
        setDirty(false)
        setNote({ text: '저장했습니다. 다음 프레임부터 이 영역으로 판정합니다.', tone: 'ok' })
      })
      .catch(() => setNote({ text: '저장하지 못했습니다. 운영 서버가 떠 있는지 확인하세요.', tone: 'danger' }))
      .finally(() => setSaving(false))
  }

  const clear = () => {
    change([])
    setNote({ text: `${KIND_NAME[kind]} 영역이 비면 이 카메라는 ${KIND_NAME[kind]}을 판정하지 않습니다.`, tone: 'warn' })
  }

  if (status === 'error') {
    return (
      <EmptyState bare icon="alert" title="탐지 영역을 불러오지 못했습니다">
        <p>운영 서버가 떠 있는지 확인하세요.</p>
      </EmptyState>
    )
  }

  const short = current.length > 0 && current.length < LEAST_VERTICES

  return (
    <div className="flex min-w-0 flex-col gap-4">
      <Row
        label="영역 종류"
        aside={
          <span className="type-caption text-muted tabular-nums">
            침입 {area.intrusion.length} · 배회 {area.loiter.length}
          </span>
        }
      >
        <Segmented size="md" label="영역 종류" value={kind} options={KINDS} onChange={setKind} />
      </Row>

      {/* 비율을 그림에 맞춘다 — 레터박스가 생기면 캔버스가 그림과 어긋난다 */}
      <div ref={box} className="relative w-full overflow-hidden bg-black" style={{ aspectRatio: ratio }}>
        <canvas ref={bed} aria-hidden="true" className="absolute inset-0 h-full w-full" />

        {width > 0 && height > 0 && (
          <svg
            viewBox={`0 0 ${width} ${height}`}
            className="absolute inset-0 h-full w-full cursor-crosshair touch-none"
            aria-label={`${KIND_NAME[kind]} 영역 그리기`}
            onPointerDown={down}
            onPointerMove={move}
            onPointerUp={() => {
              drag.current = null
            }}
          >
            {/* 지금 고치지 않는 쪽. 겹치는지 보면서 그려야 하므로 지우지 않고 점선으로 둔다 */}
            {other.length > 2 && (
              <polygon points={dots(other, width, height)} fill="none" stroke="#79838b" strokeWidth={1.5} strokeDasharray="7 6" />
            )}

            {current.length > 2 ? (
              <polygon points={dots(current, width, height)} fill="rgba(77,159,255,0.16)" stroke="#4d9fff" strokeWidth={2} strokeLinejoin="round" />
            ) : (
              current.length > 1 && <polyline points={dots(current, width, height)} fill="none" stroke="#4d9fff" strokeWidth={2} />
            )}

            {current.map((v, i) => (
              <g key={i}>
                <circle cx={v[0] * width} cy={v[1] * height} r={HANDLE_R} fill="#4d9fff" stroke="#07090a" strokeWidth={2} />
                {/* 보이는 점보다 넓은 과녁. 피츠 — 7px 짜리 점은 손으로 잡히지 않는다 */}
                <circle
                  data-vertex={i}
                  cx={v[0] * width}
                  cy={v[1] * height}
                  r={HIT_R}
                  fill="transparent"
                  className="cursor-grab"
                  onDoubleClick={() => change(current.filter((_, at) => at !== i))}
                />
              </g>
            ))}
          </svg>
        )}
      </div>

      <p className={`type-caption ${TONE[short ? 'danger' : note.tone]}`}>
        {short ? `꼭짓점이 ${LEAST_VERTICES}개는 있어야 영역이 됩니다.` : note.text}
      </p>

      <div className="flex flex-wrap items-center gap-2.5 border-t border-line pt-4">
        {/* 지우기는 저장과 멀리 떼어 둔다 — 자주 누르는 것 옆에 두면 잘못 누른다 */}
        <Button variant="ghost" onClick={clear} disabled={current.length === 0}>
          모두 지우기
        </Button>
        <div className="ml-auto flex items-center gap-2.5">
          {dirty && <span className="type-caption text-warn">저장하지 않음</span>}
          <Button onClick={grab} disabled={fetching}>
            {fetching ? '받는 중…' : '새로 받기'}
          </Button>
          <Button onClick={() => change(current.slice(0, -1))} disabled={current.length === 0}>
            되돌리기
          </Button>
          <Button variant="primary" size="lg" onClick={save} disabled={saving || short || status !== 'ready'}>
            {saving ? '저장 중…' : '저장'}
          </Button>
        </div>
      </div>
    </div>
  )
}
