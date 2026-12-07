import pytest


@pytest.fixture
def probe(light_import):
    return light_import("jobsight.vision.probe")


def test_초당_장수와_따라가는지를_잰다(probe):
    # 30fps 로 2초간 60장. 벽시계도 2초면 밀리지 않은 것이다.
    times = [i / 30 for i in range(60)]
    report = probe.summarize(times, [4.0] * 60, 2.0)

    assert report["received"] == 60
    assert report["fps"] == 30.0
    assert report["stream_span_s"] == 1.97
    assert report["lag_s"] == 0.03
    assert report["convert_ms"] == 4.0


def test_벽시계가_더_흘렀으면_뒤처진_것이다(probe):
    # 스트림은 2초치인데 받는 데 5초가 걸렸다.
    times = [i / 30 for i in range(60)]
    report = probe.summarize(times, [], 5.0)

    assert report["lag_s"] == 3.03


def test_벌어진_자리로_빠진_장을_센다(probe):
    # 30fps 인데 한 자리가 네 칸만큼 벌어졌다 — 그 사이 세 장이 빠졌다.
    times = [0.0, 1 / 30, 2 / 30, 2 / 30 + 4 / 30, 2 / 30 + 5 / 30]
    report = probe.summarize(times, [], 1.0)

    assert report["missing"] == 3
    assert report["step_ms"] == 33.3


def test_흔들림을_빠짐으로_세지_않는다(probe):
    # 칸이 조금씩 들쭉날쭉한 것은 흔들림이지 빠짐이 아니다.
    times = [0.0, 0.033, 0.070, 0.100, 0.138, 0.170]
    report = probe.summarize(times, [], 0.2)

    assert report["missing"] == 0


def test_한_장뿐이면_견줄_것이_없다(probe):
    report = probe.summarize([1.0], [], 0.5)

    assert report["received"] == 1
    assert report["stream_span_s"] is None
    assert report["lag_s"] is None
    assert report["missing"] is None
