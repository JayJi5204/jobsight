from collections import namedtuple

import pytest


@pytest.fixture
def watch(light_import):
    return light_import("jobsight.vision.watch")


# detect.Person 과 같은 모양. 모델을 부르지 않으려고 따로 둔다.
Box = namedtuple("Box", "x1 y1 x2 y2 confidence")

# stream.Frame 과 같은 모양.
Frame = namedtuple("Frame", "image stream_s got_at index convert_ms")

# 넘파이 없이 크기만 흉내 낸다. watch 는 shape[:2] 만 본다.
Image = namedtuple("Image", "shape")

W = H = 1000

# 화면 아래 절반.
LOWER = [[0, 0.5], [1, 0.5], [1, 1], [0, 1]]

# 발이 아래 절반에 있다 — 영역 안이다.
STANDING_IN = Box(400, 200, 600, 800, 0.9)


def frame_at(stream_s):
    return Frame(Image((H, W, 3)), stream_s, stream_s, 0, 0.0)


class Detector:
    """정해 둔 사람을 그대로 내놓는다."""

    def __init__(self, people):
        self.people = people

    def find(self, image):
        return self.people


class Areas:
    """area.Areas 자리에 끼운다. 늘 같은 영역을 준다."""

    def __init__(self, polygon):
        self.polygon = polygon

    def of(self, stream_key, kind):
        return self.polygon


def test_영역_안에_사람이_없으면_알리지_않는다(watch):
    gate = watch.Gate()

    assert gate.look(False, 0.0) is False
    assert gate.look(False, 10.0) is False


def test_유지_시간을_넘겨야_알린다(watch):
    gate = watch.Gate(hold=0.5)

    # 들어온 순간은 아직 아니다. 선을 스치고 지나가는 것과 가려야 한다.
    assert gate.look(True, 0.0) is False
    assert gate.look(True, 0.3) is False
    assert gate.look(True, 0.6) is True


def test_한_번만_알린다(watch):
    # 초당 열 장이 들어온다. 매 장 알리면 10초 머문 사람이 백 건을 만든다.
    gate = watch.Gate(hold=0.5)

    gate.look(True, 0.0)

    assert gate.look(True, 0.6) is True
    assert gate.look(True, 0.7) is False
    assert gate.look(True, 5.0) is False


def test_한_장_비는_것으로는_무장이_풀리지_않는다(watch):
    # thor 에서 난 일이다. 영역 가에 선 사람 하나가 31초에 일곱 건을 만들었다 — 발
    # 위치가 흔들려 "비었다"가 한 장씩 끼고, 그 한 장이 무장을 풀었다.
    gate = watch.Gate(hold=0.5, clear=3.0)

    gate.look(True, 0.0)

    assert gate.look(True, 0.6) is True

    # 한 장 비었다가 다시 보인다. 같은 사람이 계속 서 있는 것이다.
    assert gate.look(False, 0.7) is False
    assert gate.look(True, 0.8) is False
    assert gate.look(True, 1.5) is False
    assert gate.look(True, 3.0) is False


def test_영역이_이어서_비면_다시_무장한다(watch):
    gate = watch.Gate(hold=0.5, clear=3.0)

    gate.look(True, 0.0)

    assert gate.look(True, 0.6) is True

    # 나가서 세 초 넘게 비었다 — 그 사건은 끝났다.
    assert gate.look(False, 1.0) is False
    assert gate.look(False, 4.5) is False

    # 다시 들어왔다 — 새 사건이다.
    assert gate.look(True, 5.0) is False
    assert gate.look(True, 5.6) is True


def test_한_장_놓쳐도_세던_시간은_살아_있다(watch):
    # 0.5초를 처음부터 다시 세면, 모델이 가끔 놓치는 자리에서는 아무도 잡지 못한다.
    gate = watch.Gate(hold=0.5, clear=3.0)

    gate.look(True, 0.0)
    gate.look(False, 0.1)

    assert gate.look(True, 0.2) is False
    assert gate.look(True, 0.6) is True


def test_가끔_놓쳐도_한_건만_알린다(watch):
    # 초당 열 장으로 30초, 열 장에 한 장씩 비어 보이는 경우. 고치기 전에는 서른 건이
    # 났다.
    gate = watch.Gate(hold=0.5, clear=3.0)
    fired = 0

    for i in range(300):
        if gate.look(i % 10 != 0, i / 10):
            fired += 1

    assert fired == 1


def test_영상_시각이_뒤로_가면_처음부터_센다(watch):
    # 영상이 끊겨 다시 붙으면 스트림 시각이 0 부터 시작한다. 그대로 두면 끊기기 전
    # 시각을 다시 지나기까지 아무도 잡지 못한다.
    gate = watch.Gate(hold=0.5)

    gate.look(True, 600.0)

    assert gate.look(True, 0.1) is False
    assert gate.look(True, 0.7) is True


def test_신뢰도는_가장_높은_것을_적는다(watch):
    caught = [Box(0, 0, 10, 10, 0.72), Box(0, 0, 10, 10, 0.91)]

    event = watch.event_of("CAM-001", caught, "yolo11s")

    assert event["streamKey"] == "CAM-001"
    assert event["kind"] == "INTRUSION"
    assert event["model"] == "yolo11s"
    assert event["confidence"] == 0.91
    assert event["detectedAt"].endswith("+00:00")


def test_주소에서_카메라_이름을_뽑는다(watch):
    assert watch.key_of("rtsp://go2rtc:8554/CAM-001") == "CAM-001"
    assert watch.key_of("rtsp://go2rtc:8554/CAM-002/") == "CAM-002"


def test_백엔드_주소를_환경에서_받는다(watch, monkeypatch):
    monkeypatch.setenv("BACKEND_URL", "http://backend:8080/")

    assert watch.events_url() == "http://backend:8080/api/events"


def test_영역이_없으면_판정하지_않는다(watch, monkeypatch):
    # 그 카메라는 침입을 보지 않는다는 뜻이다. 사람이 서 있어도 알리지 않는다.
    sent = []
    monkeypatch.setattr(watch, "frames", lambda url, every: [frame_at(t / 10) for t in range(20)])

    watch.watch(Detector([STANDING_IN]), "yolo11s", areas=Areas(None), post=sent.append)

    assert sent == []


def test_영역_안에_머문_사람을_알린다(watch, monkeypatch):
    sent = []
    monkeypatch.setattr(watch, "frames", lambda url, every: [frame_at(t / 10) for t in range(20)])

    watch.watch(Detector([STANDING_IN]), "yolo11s", areas=Areas(LOWER), post=sent.append)

    # 2초 동안 서 있었지만 사건은 하나다.
    assert len(sent) == 1
    assert sent[0]["kind"] == "INTRUSION"
    assert sent[0]["streamKey"] == "CAM-001"


def test_넘파이로_안_옮긴_장은_건너뛴다(watch, monkeypatch):
    # every 가 1 이 아니면 image 가 None 인 장이 섞여 나온다.
    looked = []
    frames = [Frame(None, t / 10, t / 10, t, 0.0) for t in range(20)]
    monkeypatch.setattr(watch, "frames", lambda url, every: frames)

    class Counting(Detector):
        def find(self, image):
            looked.append(image)
            return []

    watch.watch(Counting([]), "yolo11s", areas=Areas(LOWER), post=lambda event: None)

    assert looked == []
