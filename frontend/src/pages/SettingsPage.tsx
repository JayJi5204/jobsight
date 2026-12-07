import { useEffect, useMemo, useState } from 'react'
import { StatusDot } from '@/components/atoms/StatusDot'
import { CameraCounters } from '@/components/molecules/CameraCounters'
import { EmptyState } from '@/components/molecules/EmptyState'
import { PlateTabs } from '@/components/molecules/PlateTabs'
import { Group, Picker, ReadOnly, Row } from '@/components/molecules/SettingRow'
import { AreaEditor } from '@/components/organisms/AreaEditor'
import { EventRail } from '@/components/organisms/layout/EventRail'
import { WorkspaceTemplate } from '@/components/templates/WorkspaceTemplate'
import { fetchSystem } from '@/api/system'
import { zoneOfCode } from '@/constants/zones'
import { useCameras } from '@/hooks/useCameras'
import type { ViewCamera } from '@/types/camera'
import type { SystemInfo } from '@/types/system'
import { spanInDays } from '@/utils/time'

const TABS = [
  { value: 'storage', label: '저장소' },
  { value: 'server', label: '서버' },
  { value: 'detection', label: '탐지' },
] as const

type Tab = (typeof TABS)[number]['value']

const REFRESH_MS = 30_000
const WARN_PCT = 75
const DANGER_PCT = 90

/** 612 GB · 11.4 GB. 두 자리 아래는 읽을 것이 없다 */
const gb = (n: number) => `${n >= 100 ? Math.round(n) : n.toFixed(1)} GB`

/** 5일 7시간 */
const uptime = (s: number) => {
  const d = Math.floor(s / 86_400)
  const h = Math.floor((s % 86_400) / 3600)
  const m = Math.floor((s % 3600) / 60)
  return d > 0 ? `${d}일 ${h}시간` : h > 0 ? `${h}시간 ${m}분` : `${m}분`
}

/** 홈에 파인 칸의 높이. 탭을 옮겨도 줄이 흔들리지 않게 한다 */
const PAD = 'flex min-h-0 flex-1 flex-col gap-6 overflow-y-auto px-4 py-5 lg:gap-7 lg:px-7 lg:py-6'

/**
 * 설정. 저장소와 서버는 읽기만 하고, 탐지에서는 영역을 그려 고친다.
 *
 * 저장소·서버에서 고칠 수 있는 값은 없다. 녹화 경로와 보존 기간은 서버 설정이 쥐고
 * 있고, 화면에서 바꿀 수 있는 것처럼 보이면 바꿨다고 착각하게 된다. 그래서 값은
 * 입력칸이 아니라 판에 파인 홈에 앉아 있다 — 홈에 앉은 것은 손대는 것이 아니다.
 *
 * 탐지만 쓰는 탭이다. 침입과 배회를 어디서 볼지는 현장마다 다르고 서버 설정으로는
 * 정할 수 없어서, 여기서 그려 넣는다.
 *
 * 양쪽 기둥은 다른 화면과 같이 선다 — 장비를 손보는 중에도 경보는 놓치면 안 된다.
 * 카메라 목록이나 경보 줄을 누르면 그 카메라의 실시간으로 간다.
 */
export function SettingsPage() {
  const [tab, setTab] = useState<Tab>('storage')
  const [system, setSystem] = useState<SystemInfo | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    const ac = new AbortController()
    const load = () => {
      fetchSystem(ac.signal)
        .then((s) => {
          setSystem(s)
          setFailed(false)
        })
        .catch(() => {
          if (!ac.signal.aborted) setFailed(true)
        })
    }
    load()
    const id = window.setInterval(load, REFRESH_MS)
    return () => {
      ac.abort()
      window.clearInterval(id)
    }
  }, [])

  return (
    <WorkspaceTemplate
      aside={<CameraCounters />}
      right={<EventRail />}
    >
      <main className="plate plate-grain plate-screws flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden">
        <PlateTabs tabs={TABS} value={tab} onChange={setTab} label="설정 구역" />

        {/* 탐지는 장비 상태를 쓰지 않는다. 그쪽이 안 와도 영역은 고칠 수 있어야 한다 */}
        {tab === 'detection' ? (
          /* 좁은 화면에서 28px 씩 양쪽을 비우면 값 상자에 남는 폭이 그만큼 준다 */
          <div className={PAD}>
            <Detection />
          </div>
        ) : system === null ? (
          <EmptyState bare icon={failed ? 'alert' : 'camera'} title={failed ? '장비 상태를 불러오지 못했습니다' : '불러오는 중…'}>
            {failed && <p>운영 서버가 떠 있는지 확인하세요.</p>}
          </EmptyState>
        ) : (
          <div className={PAD}>
            {tab === 'storage' ? <Storage system={system} /> : <Server system={system} />}
          </div>
        )}
      </main>
    </WorkspaceTemplate>
  )
}

interface ZoneGroup {
  code: string
  name: string
  cameras: ViewCamera[]
}

/**
 * 등록된 카메라가 있는 구역만 묶는다.
 *
 * 벽 화면은 구역 스물다섯을 다 세운다 — 거기서는 "자리가 비었다"가 정보다. 여기서는
 * 그릴 바탕이 있느냐만 중요해서, 카메라가 없는 구역을 세우면 고를 수 없는 줄이 된다.
 */
function groupZones(cameras: ViewCamera[]): ZoneGroup[] {
  const by = new Map<string, ZoneGroup>()

  for (const camera of cameras) {
    const zone = zoneOfCode(camera.zone)
    const code = zone?.code ?? camera.zone
    const got = by.get(code)
    if (got) got.cameras.push(camera)
    else by.set(code, { code, name: zone?.name ?? camera.zone, cameras: [camera] })
  }

  return [...by.values()].sort((a, b) => a.name.localeCompare(b.name, 'ko'))
}

/** 탐지 영역. 구역으로 좁히고, 그 구역의 카메라를 골라 그린다 */
function Detection() {
  const { status, cameras } = useCameras()
  const zones = useMemo(() => groupZones(cameras), [cameras])

  const [zoneCode, setZoneCode] = useState<string | null>(null)
  const [streamKey, setStreamKey] = useState<string | null>(null)

  // 고른 것이 목록에서 사라질 수 있다 — 카메라가 빠지면 첫 자리로 돌아간다
  const zone = zones.find((z) => z.code === zoneCode) ?? zones[0] ?? null
  const camera = zone?.cameras.find((c) => c.streamKey === streamKey) ?? zone?.cameras[0] ?? null

  if (status === 'loading') {
    return <EmptyState bare icon="camera" title="불러오는 중…" />
  }

  if (zone === null || camera === null) {
    return (
      <EmptyState bare icon="cameraOff" title="등록된 카메라가 없습니다">
        <p>카메라가 등록되면 그 영상 위에 침입·배회 영역을 그릴 수 있습니다.</p>
      </EmptyState>
    )
  }

  return (
    <>
      <Group title="탐지 영역">
        <Row
          label="구역"
          aside={<span className="type-caption text-muted tabular-nums">카메라 {zone.cameras.length}대</span>}
        >
          <Picker
            label="구역 고르기"
            value={zone.code}
            options={zones.map((z) => ({ value: z.code, label: z.name }))}
            onChange={(code) => {
              setZoneCode(code)
              setStreamKey(null)
            }}
          />
        </Row>
        <Row label="카메라">
          <Picker
            label="카메라 고르기"
            value={camera.streamKey}
            options={zone.cameras.map((c) => ({ value: c.streamKey, label: `${c.streamKey} · ${c.location}` }))}
            onChange={setStreamKey}
          />
        </Row>
        {/* 카메라를 바꾸면 그 카메라의 영역을 새로 받아야 한다 */}
        <AreaEditor key={camera.streamKey} streamKey={camera.streamKey} />
      </Group>
    </>
  )
}

function Storage({ system }: { system: SystemInfo }) {
  const pct = system.storage.usagePct
  const level = pct >= DANGER_PCT ? 'danger' : pct >= WARN_PCT ? 'warning' : 'live'
  const bar = pct >= DANGER_PCT ? 'bg-crit-ink' : pct >= WARN_PCT ? 'bg-warn' : 'bg-ok/70'

  return (
    <Group title="저장소">
      <Row label="사용량">
        <div className="flex items-center gap-4">
          <div className="sunk h-3 flex-1 overflow-hidden">
            <div className={`h-full ${bar}`} style={{ width: `${pct}%` }} />
          </div>
          <span className="type-title tabular-nums text-ink">{pct}%</span>
          {/* 등은 줄 끝이 아니라 제가 말하는 숫자 바로 옆에 붙인다 */}
          <span className="flex items-center gap-2 type-caption whitespace-nowrap text-muted tabular-nums">
            {gb(system.storage.usedGB)} / {gb(system.storage.totalGB)}
            <StatusDot state={level} />
          </span>
        </div>
      </Row>
      <Row label="녹화 경로">
        <ReadOnly>{system.recording.dir}</ReadOnly>
      </Row>
      <Row label="녹화 파일">
        <ReadOnly>{system.recording.files.toLocaleString()}</ReadOnly>
      </Row>
      <Row label="녹화 점유">
        <ReadOnly>{gb(system.recording.sizeGB)}</ReadOnly>
      </Row>
      {/* 보존 기간은 실보관 기간 바로 아래 둔다. "3일 두기로 했는데 하루치뿐" 을 알아채려면
          정한 값과 실제 값이 같은 눈높이에, 같은 단위로 있어야 한다 */}
      <Row label="실보관 기간">
        <ReadOnly>{system.recording.spanHours !== null ? spanInDays(system.recording.spanHours) : '—'}</ReadOnly>
      </Row>
      <Row label="녹화 보존">
        <ReadOnly>{system.retention ? `${system.retention.recordDays}일` : '—'}</ReadOnly>
      </Row>
      <Row label="사건 보존">
        <ReadOnly>{system.retention?.eventDays !== undefined ? `${system.retention.eventDays}일` : '—'}</ReadOnly>
      </Row>
    </Group>
  )
}

function Server({ system }: { system: SystemInfo }) {
  const { host, channels } = system
  return (
    <Group title="서버">
      <Row label="호스트">
        <ReadOnly>{host.hostname}</ReadOnly>
      </Row>
      <Row label="운영체제">
        <ReadOnly>{host.os}</ReadOnly>
      </Row>
      <Row label="CPU">
        <ReadOnly>
          {host.cpu.model} · {host.cpu.cores}코어
        </ReadOnly>
      </Row>
      <Row label="CPU 사용률">
        <ReadOnly>{host.cpu.usagePct}%</ReadOnly>
      </Row>
      <Row label="메모리">
        <ReadOnly>
          {gb(host.memory.usedGB)} / {gb(host.memory.totalGB)} ({host.memory.usagePct}%)
        </ReadOnly>
      </Row>
      <Row label="가동 시간">
        <ReadOnly>{uptime(host.uptimeS)}</ReadOnly>
      </Row>
      <Row label="카메라 채널">
        <ReadOnly>
          {channels.watching} / {channels.total} 감시 중
        </ReadOnly>
      </Row>
    </Group>
  )
}
