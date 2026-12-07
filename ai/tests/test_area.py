from collections import namedtuple

import pytest


@pytest.fixture
def area(light_import):
    return light_import("jobsight.vision.area")


# detect.Person 과 같은 모양. 여기서는 모델을 부르지 않으려고 따로 둔다.
Box = namedtuple("Box", "x1 y1 x2 y2 confidence")

W = H = 1000

# 화면 아래 절반.
LOWER = [[0, 0.5], [1, 0.5], [1, 1], [0, 1]]


def test_영역_안과_밖을_가른다(area):
    assert area.inside(LOWER, 0.5, 0.8) is True
    assert area.inside(LOWER, 0.5, 0.2) is False


def test_머리가_아니라_발로_본다(area):
    # 머리는 선 위로 나가 있지만 발은 영역 안이다 — 들어온 것이다.
    standing_in = Box(400, 200, 600, 800, 0.9)
    # 발이 선 위에 있다 — 영역 밖에 서 있는 것이다.
    standing_out = Box(400, 100, 600, 400, 0.9)

    assert area.foot_of(standing_in, W, H) == (0.5, 0.8)
    assert area.intruders(LOWER, [standing_in, standing_out], W, H) == [standing_in]


def test_오목한_영역도_통한다(area):
    # ㄷ 자 모양. 가운데가 파여 있다.
    shape = [[0, 0], [1, 0], [1, 1], [0.6, 1], [0.6, 0.4], [0.4, 0.4], [0.4, 1], [0, 1]]

    assert area.inside(shape, 0.2, 0.8) is True
    assert area.inside(shape, 0.5, 0.8) is False


def test_영역이_없으면_아무도_고르지_않는다(area):
    person = Box(400, 200, 600, 800, 0.9)

    assert area.intruders(None, [person], W, H) == []
    assert area.intruders([], [person], W, H) == []


def test_설정에서_카메라별_영역을_꺼낸다(area):
    areas = {"CAM-001": {"intrusion": LOWER}, "CAM-002": {}}

    assert area.intrusion_of(areas, "CAM-001") == LOWER
    assert area.intrusion_of(areas, "CAM-002") is None
    assert area.intrusion_of(areas, "없는카메라") is None




def test_백엔드_주소를_환경에서_받는다(area, monkeypatch):
    monkeypatch.setenv("BACKEND_URL", "http://backend:8080/")

    assert area.endpoint_of() == "http://backend:8080/api/cameras/areas"


def test_처음에는_받아_온다(area):
    areas = area.Areas(source=lambda: {"CAM-001": {"intrusion": LOWER}})

    assert areas.of("CAM-001") == LOWER


def test_간격_안에서는_다시_묻지_않는다(area):
    # 초당 서른 장이 들어온다. 매 장 물으면 백엔드가 그 횟수를 그대로 받는다.
    calls = []

    def source():
        calls.append(1)
        return {"CAM-001": {"intrusion": LOWER}}

    clock = iter([0, 1, 2, 100])
    areas = area.Areas(every=30, clock=lambda: next(clock), source=source)

    areas.current()
    areas.current()
    areas.current()

    assert len(calls) == 1

    areas.current()

    assert len(calls) == 2


def test_못_받으면_들고_있던_것을_쓴다(area):
    # 백엔드가 잠깐 끊긴 것과, 영역이 없어서 아무도 못 잡는 것은 다른 일이다.
    alive = [True]

    def source():
        if not alive[0]:
            raise OSError("백엔드가 죽었다")
        return {"CAM-001": {"intrusion": LOWER}}

    clock = iter([0, 100])
    areas = area.Areas(every=30, clock=lambda: next(clock), source=source)

    assert areas.of("CAM-001") == LOWER

    alive[0] = False

    assert areas.of("CAM-001") == LOWER


def test_처음부터_못_받으면_영역이_없다(area):
    def source():
        raise OSError("백엔드가 아직 안 섰다")

    areas = area.Areas(source=source)

    assert areas.of("CAM-001") is None
