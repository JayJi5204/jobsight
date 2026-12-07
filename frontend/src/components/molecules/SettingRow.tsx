import type { ReactNode } from 'react'
import { Icon } from '@/components/atoms/Icon'

/**
 * 설정 화면의 줄 문법. 탭이 여럿이라도 이름과 값이 같은 눈높이에 서야
 * 한 화면으로 읽힌다 — 탭마다 라벨 폭이 다르면 탭을 옮길 때마다 눈이 자리를 다시 찾는다.
 */

/** 구역 하나. 머리줄에 이름이 선다 */
export function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section>
      <div className="border-b border-line pb-3">
        <h3 className="type-title text-ink">{title}</h3>
      </div>
      {children}
    </section>
  )
}

/** 값 한 줄. 왼쪽은 이름, 가운데는 값, 오른쪽은 등 */
export function Row({ label, children, aside }: { label: string; children: ReactNode; aside?: ReactNode }) {
  return (
    <div className="grid items-center gap-2 border-b border-white/4 py-4 md:grid-cols-[16.25rem_1fr_auto] md:gap-5">
      <p className="type-body text-ink">{label}</p>
      {/* 좁은 화면에서는 이름이 윗줄, 값과 등이 아랫줄 한 줄에 선다.
          md:contents 로 이 묶음을 넓은 화면에서는 없애 격자 둘째·셋째 칸이 제자리에 놓이게 한다 */}
      <div className="flex min-w-0 items-center gap-2.5 md:contents">
        <div className="min-w-0 max-w-105 flex-1">{children}</div>
        {aside !== undefined && <div className="flex shrink-0 items-center gap-2.5">{aside}</div>}
      </div>
    </div>
  )
}

/** 바꿀 수 없는 값. 홈에 파인 채 앉아 있다 */
export function ReadOnly({ children }: { children: ReactNode }) {
  return (
    <p className="sunk flex h-10 items-center overflow-hidden px-3.5 type-body text-muted tabular-nums">
      <span className="truncate">{children}</span>
    </p>
  )
}

/**
 * 고르개. 닫힌 모습은 직접 그리고 그 위에 투명한 `<select>` 를 덮었다 —
 * 목록은 브라우저가 그려야 판의 overflow-hidden 에 잘리지 않는다. ZonePager 와 같은 수다.
 */
export function Picker<T extends string>({
  value,
  options,
  onChange,
  label,
}: {
  value: T
  options: readonly { value: T; label: string }[]
  onChange: (value: T) => void
  label: string
}) {
  const picked = options.find((o) => o.value === value)

  return (
    <span className="sunk relative flex h-10 min-w-0 items-center gap-2 px-3.5">
      <span className="min-w-0 flex-1 truncate type-body text-ink">{picked?.label ?? '—'}</span>
      <Icon name="chevronRight" size={14} className="shrink-0 rotate-90 text-muted" />
      <select
        aria-label={label}
        value={value}
        onChange={(e) => onChange(e.target.value as T)}
        className="absolute inset-0 h-full w-full cursor-pointer appearance-none opacity-0 [color-scheme:dark]"
      >
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </span>
  )
}
