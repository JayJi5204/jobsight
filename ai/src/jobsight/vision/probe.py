"""
영상이 실제로 얼마나 들어오는지 잰다.

모델을 고르기 전에 바닥을 알아야 한다. 여기서 나온 숫자가 탐지의 예산이 된다 —
한 장에 쓸 수 있는 시간이 얼마인지 모르면 "이 모델이 느리다"와 "영상이 늦게 온다"를
가를 수 없다.

    python -m jobsight.vision.probe                  20초 재고 보여 준다
    python -m jobsight.vision.probe --seconds 60     더 길게
    python -m jobsight.vision.probe --every 5        다섯 장 중 한 장만 넘파이로 옮긴다

**절대 지연은 재지 않는다.** 카메라 시계와 우리 시계가 맞춰져 있지 않아서다. 대신
따라가고 있는지(lag)를 본다 — 벽시계가 흐른 만큼 스트림 시각도 흘렀으면 밀리지 않은
것이고, 벌어지기 시작하면 그만큼 뒤처지는 중이다.
"""

import argparse
import statistics
import time

from .stream import DEFAULT_URL, frames, size_of

DEFAULT_SECONDS = 20

# 중간값의 이 배를 넘게 벌어진 자리는 장이 빠진 것으로 본다.
# 1.5 로 두면 흔들림(jitter)까지 빠짐으로 세어 버린다.
GAP_RATIO = 2.0


def summarize(stream_times, convert_ms, wall_s):
    """
    잰 값을 읽을 수 있는 숫자로 바꾼다.

    카메라 없이도 시험할 수 있게 떼어 뒀다. 들어오는 것은 스트림 시각 목록,
    넘파이로 옮기는 데 걸린 시간 목록(ms), 그리고 벽시계로 흐른 시간이다.
    """

    received = len(stream_times)
    out = {
        "received": received,
        "converted": len(convert_ms),
        "wall_s": round(wall_s, 2),
        "fps": round(received / wall_s, 2) if wall_s > 0 else 0.0,
        "convert_ms": round(statistics.mean(convert_ms), 2) if convert_ms else None,
        "stream_span_s": None,
        "lag_s": None,
        "missing": None,
    }

    if received < 2:
        return out

    span = stream_times[-1] - stream_times[0]
    out["stream_span_s"] = round(span, 2)
    # 벽시계가 더 많이 흘렀으면 그만큼 뒤처진 것이다.
    out["lag_s"] = round(wall_s - span, 2)

    gaps = [b - a for a, b in zip(stream_times, stream_times[1:])]
    step = statistics.median(gaps)

    if step <= 0:
        return out

    # 한 칸이 중간값의 n 배면 그 사이에 n-1 장이 빠진 것이다.
    missing = 0
    for gap in gaps:
        if gap > step * GAP_RATIO:
            missing += round(gap / step) - 1

    out["missing"] = missing
    out["step_ms"] = round(step * 1000, 1)

    return out


def measure(url, seconds, every):
    """정한 시간만큼 받아 보고 잰 값을 돌려준다."""

    stream_times = []
    convert_ms = []

    started = time.monotonic()
    for frame in frames(url, every=every):
        stream_times.append(frame.stream_s)

        if frame.image is not None:
            convert_ms.append(frame.convert_ms)

        if frame.got_at - started >= seconds:
            break

    return stream_times, convert_ms, time.monotonic() - started


def main():
    parser = argparse.ArgumentParser(description="영상이 얼마나 들어오는지 잰다")
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--seconds", type=float, default=DEFAULT_SECONDS)
    parser.add_argument("--every", type=int, default=1)
    args = parser.parse_args()

    print("규격:", size_of(args.url))
    print("%g초 동안 받습니다 (every=%d)..." % (args.seconds, args.every))

    stream_times, convert_ms, wall = measure(args.url, args.seconds, args.every)
    report = summarize(stream_times, convert_ms, wall)

    print()
    for name in ("received", "converted", "wall_s", "stream_span_s", "fps", "step_ms", "lag_s", "missing", "convert_ms"):
        if name in report:
            print("  %-14s %s" % (name, report[name]))


if __name__ == "__main__":
    main()
