import urllib.error
from collections import namedtuple

import pytest


@pytest.fixture
def watch(light_import):
    return light_import("jobsight.vision.watch")


# detect.Person 과 같은 모양. 모델을 부르지 않으려고 따로 둔다.
Box = namedtuple("Box", "x1 y1 x2 y2 confidence track_id", defaults=(None,))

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

    def follow(self, image):
        return self.people


class Leaving(Detector):
    """앞의 몇 장에만 사람이 있다. 그 뒤로는 나간 것이다."""

    def __init__(self, people, until):
        super().__init__(people)
        self.until = until
        self.looked = 0

    def follow(self, image):
        self.looked += 1
        return self.people if self.looked <= self.until else []


class Areas:
    """area.Areas 자리에 끼운다. 늘 같은 영역을 준다."""

    def __init__(self, intrusion=None, loiter=None):
        self.intrusion = intrusion
        self.loiter = loiter

    def of(self, stream_key, kind):
        return self.loiter if kind == "loiter" else self.intrusion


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
        def follow(self, image):
            looked.append(image)
            return []

    watch.watch(Counting([]), "yolo11s", areas=Areas(LOWER), post=lambda event: None)

    assert looked == []


def test_오래_머물러야_배회다(watch):
    dwell = watch.Dwell(hold=10.0, clear=3.0)

    assert dwell.look([1], 0.0) == []
    assert dwell.look([1], 9.9) == []
    assert dwell.look([1], 10.0) == [1]


def test_배회도_사람마다_한_번만_알린다(watch):
    dwell = watch.Dwell(hold=10.0, clear=3.0)

    dwell.look([1], 0.0)

    assert dwell.look([1], 10.0) == [1]
    assert dwell.look([1], 10.1) == []
    assert dwell.look([1], 60.0) == []


def test_둘이_서성이면_각자_난다(watch):
    # 한 사람이 열 번 서성인 것과 열 사람이 지나간 것은 다른 일이다.
    dwell = watch.Dwell(hold=10.0, clear=3.0)

    dwell.look([1], 0.0)
    dwell.look([1, 2], 5.0)

    assert dwell.look([1, 2], 10.0) == [1]
    assert dwell.look([1, 2], 15.0) == [2]


def test_사람이_바뀌면_10초가_다시_시작된다(watch):
    # "영역이 10초 동안 비지 않았다" 로 세면 여기서 배회가 나 버린다.
    dwell = watch.Dwell(hold=10.0, clear=3.0)

    # 1번이 지나가고, 2번이 이어받고, 3번이 이어받는다. 영역은 내내 비지 않았다.
    assert dwell.look([1], 0.0) == []
    assert dwell.look([2], 4.0) == []
    assert dwell.look([3], 8.0) == []
    assert dwell.look([3], 12.0) == []


def test_잠깐_안_보여도_세던_것은_살아_있다(watch):
    # 따라보기는 사람이 가려지면 한두 장을 놓친다. 그때마다 처음부터 세면 10초가
    # 영영 차지 않는다. 초당 열 장으로 15초, 가운데 1초 동안 가려진 경우.
    dwell = watch.Dwell(hold=10.0, clear=3.0)
    said = []

    for i in range(150):
        at = i / 10
        said += dwell.look([] if 5.0 <= at < 6.0 else [1], at)

    assert said == [1]


def test_오래_안_보이면_잊는다(watch):
    # 나가서 한참 있다 돌아온 것은 머문 것이 아니다.
    dwell = watch.Dwell(hold=10.0, clear=3.0)

    dwell.look([1], 0.0)
    dwell.look([], 9.0)

    assert dwell.look([1], 9.5) == []
    assert dwell.look([1], 18.0) == []
    assert dwell.look([1], 19.6) == [1]


def test_번호가_없는_사람은_배회로_세지_않는다(watch):
    # 갓 나타난 사람은 아직 번호를 못 받는다. 누구인지 모르면 머문 시간도 셀 수 없다.
    people = [Box(0, 0, 10, 10, 0.9), Box(0, 0, 10, 10, 0.9, 7)]

    assert watch.ids_of(people) == [7]


def test_영상_시각이_뒤로_가면_다_잊는다(watch):
    dwell = watch.Dwell(hold=10.0, clear=3.0)

    dwell.look([1], 600.0)

    assert dwell.look([1], 0.1) == []
    assert dwell.look([1], 10.1) == [1]


def test_사건_종류를_골라_적는다(watch):
    caught = [Box(0, 0, 10, 10, 0.5, 3)]

    assert watch.event_of("CAM-001", caught, "yolo11s")["kind"] == "INTRUSION"
    assert watch.event_of("CAM-001", caught, "yolo11s", watch.KIND_LOITERING)["kind"] == "LOITERING"


def test_배회_영역에_오래_머물면_알린다(watch, monkeypatch):
    # 초당 열 장으로 15초. 침입 영역은 두지 않아 배회만 본다.
    sent = []
    frames = [frame_at(i / 10) for i in range(150)]
    monkeypatch.setattr(watch, "frames", lambda url, every: frames)

    watch.watch(Detector([STANDING_IN._replace(track_id=4)]), "yolo11s",
                areas=Areas(loiter=LOWER), post=sent.append)

    assert [e["kind"] for e in sent] == ["LOITERING"]


def test_침입과_배회는_따로_난다(watch, monkeypatch):
    # 들어와서 오래 머물면 둘 다 난다. 대응 절차가 다르기 때문이다.
    sent = []
    frames = [frame_at(i / 10) for i in range(150)]
    monkeypatch.setattr(watch, "frames", lambda url, every: frames)

    watch.watch(Detector([STANDING_IN._replace(track_id=4)]), "yolo11s",
                areas=Areas(intrusion=LOWER, loiter=LOWER), post=sent.append)

    assert [e["kind"] for e in sent] == ["INTRUSION", "LOITERING"]


def test_알린_적_없으면_비었다고_하지_않는다(watch):
    gate = watch.Gate()

    gate.look(False, 0.0)
    gate.look(False, 10.0)

    assert gate.done() is False


def test_알린_뒤_영역이_비면_비었다고_한다(watch):
    gate = watch.Gate(hold=0.5, clear=3.0)

    gate.look(True, 0.0)
    assert gate.look(True, 0.6) is True

    # 비자마자는 아니다. 한 장 비는 것으로 끝났다고 하면, 영역 가에 선 사람 하나가
    # 1초마다 사건을 열고 닫는다.
    gate.look(False, 1.0)
    assert gate.done() is False

    gate.look(False, 4.1)
    assert gate.done() is True


def test_비었다는_말은_한_번만_한다(watch):
    gate = watch.Gate(hold=0.5, clear=3.0)

    gate.look(True, 0.0)
    gate.look(True, 0.6)

    # 비기 시작한 장과 3초를 채운 장, 둘 다 있어야 한다.
    gate.look(False, 4.0)
    gate.look(False, 7.1)

    assert gate.done() is True
    assert gate.done() is False

    gate.look(False, 8.0)
    assert gate.done() is False


def test_영상이_끊기면_알린_사건은_끝난_것으로_본다(watch):
    gate = watch.Gate(hold=0.5)

    gate.look(True, 100.0)
    gate.look(True, 100.6)

    # 다시 붙어 스트림 시각이 0 으로 돌아왔다.
    gate.look(False, 0.0)

    assert gate.done() is True


def test_배회도_알린_사람이_나가야_비었다고_한다(watch):
    dwell = watch.Dwell(hold=1.0, clear=3.0)

    dwell.look([7], 0.0)
    assert dwell.look([7], 1.1) == [7]

    dwell.look([], 2.0)
    assert dwell.done() is False

    dwell.look([], 5.0)
    assert dwell.done() is True


def test_하나만_나가면_빈_것이_아니다(watch):
    dwell = watch.Dwell(hold=1.0, clear=3.0)

    dwell.look([7, 8], 0.0)
    assert sorted(dwell.look([7, 8], 1.1)) == [7, 8]

    # 8 번만 나갔다. 7 번은 아직 서성인다.
    for t in range(20, 60):
        dwell.look([7], t / 10)

    assert dwell.done() is False


def test_영역이_비면_비었다고_보낸다(watch, monkeypatch):
    # 10초를 서 있다가 나간다. 나간 뒤로도 영역이 이어서 비어야 보낸다.
    sent = []
    cleared = []
    monkeypatch.setattr(watch, "frames", lambda url, every: [frame_at(i / 10) for i in range(200)])

    watch.watch(Leaving([STANDING_IN], 100), "yolo11s", areas=Areas(LOWER),
                post=sent.append, clear=cleared.append)

    assert [e["kind"] for e in sent] == ["INTRUSION"]
    assert len(cleared) == 1
    assert cleared[0]["kind"] == "INTRUSION"
    assert cleared[0]["streamKey"] == "CAM-001"
    assert cleared[0]["clearedAt"]


def test_아무도_안_들어왔으면_비었다는_말도_없다(watch, monkeypatch):
    cleared = []
    monkeypatch.setattr(watch, "frames", lambda url, every: [frame_at(i / 10) for i in range(200)])

    watch.watch(Detector([]), "yolo11s", areas=Areas(LOWER), post=[].append, clear=cleared.append)

    assert cleared == []


class Backend:
    """앞의 몇 번은 닿지 못하고, 그 뒤로는 받는다. 받은 것을 차례대로 적어 둔다."""

    def __init__(self, down=0):
        self.down = down
        self.tried = 0
        self.got = []

    def post(self, body):
        self.tried += 1

        if self.tried <= self.down:
            raise urllib.error.URLError("Connection refused")

        self.got.append(body)


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def refused(code):
    def post(body):
        raise urllib.error.HTTPError("http://backend:8080/api/events", code, "no", None, None)

    return post


def test_백엔드가_죽어_있던_동안_난_사건은_살아나면_보낸다(watch):
    # 배포로 백엔드가 다시 뜨는 사이에 난 침입이다. 고치기 전에는 여기서 사라졌다.
    backend = Backend(down=1)
    clock = Clock()
    outbox = watch.Outbox(wait=5, clock=clock)

    outbox.put(backend.post, {"kind": "INTRUSION"}, "침입 사건")

    assert backend.got == []
    assert len(outbox) == 1

    clock.now = 5.0

    assert outbox.flush() is True
    assert backend.got == [{"kind": "INTRUSION"}]
    assert len(outbox) == 0


def test_기다리는_동안에는_다시_두드리지_않는다(watch):
    # 보낼 때마다 영상 보기가 멈춘다. 매 장 두드리면 탐지가 같이 멈춘다.
    backend = Backend(down=100)
    clock = Clock()
    outbox = watch.Outbox(wait=5, clock=clock)

    outbox.put(backend.post, {"kind": "INTRUSION"}, "침입 사건")

    for t in range(1, 50):
        clock.now = t / 10
        outbox.flush()

    assert backend.tried == 1


def test_막혀_있는_동안_새로_난_것도_뒤에_선다(watch):
    backend = Backend(down=1)
    clock = Clock()
    outbox = watch.Outbox(wait=5, clock=clock)

    outbox.put(backend.post, {"n": 1}, "침입 사건")
    clock.now = 1.0
    outbox.put(backend.post, {"n": 2}, "배회 사건")

    # 앞의 것이 막혀 있는 동안에는 새것도 보내 보지 않는다.
    assert backend.tried == 1

    clock.now = 5.0
    outbox.flush()

    assert backend.got == [{"n": 1}, {"n": 2}]


def test_사건보다_비었다는_말이_먼저_닿지_않는다(watch):
    # 뒤바뀌면 백엔드는 닫을 것이 없을 때 비었다는 말을 받고, 뒤늦게 온 사건은 영영
    # 안 닫힌다.
    backend = Backend(down=1)
    clock = Clock()
    outbox = watch.Outbox(wait=5, clock=clock)

    outbox.put(backend.post, {"kind": "INTRUSION"}, "침입 사건")
    clock.now = 4.0
    outbox.put(backend.post, {"clearedAt": "x"}, "침입 영역이 빈 것")
    clock.now = 5.0
    outbox.flush()

    assert backend.got == [{"kind": "INTRUSION"}, {"clearedAt": "x"}]


def test_백엔드가_받지_않겠다고_한_것은_버리고_넘어간다(watch):
    # 모르는 카메라처럼 다시 보내도 같은 답이 오는 것을 붙들면 뒤에 선 것이 못 간다.
    backend = Backend()
    outbox = watch.Outbox(clock=Clock())

    outbox.put(refused(404), {"n": 1}, "침입 사건")
    outbox.put(backend.post, {"n": 2}, "배회 사건")

    assert backend.got == [{"n": 2}]
    assert len(outbox) == 0


def test_백엔드가_탈이_난_것은_남긴다(watch):
    outbox = watch.Outbox(clock=Clock())

    outbox.put(refused(503), {"n": 1}, "침입 사건")

    assert len(outbox) == 1


def test_넘치면_오래된_것부터_버린다(watch):
    backend = Backend(down=100)
    outbox = watch.Outbox(limit=2, clock=Clock())

    for n in range(3):
        outbox.put(backend.post, {"n": n}, "침입 사건")

    assert [body for _, body, _ in outbox.items] == [{"n": 1}, {"n": 2}]


def test_영상을_보다가_밀린_사건을_다시_보낸다(watch, monkeypatch):
    # 영역에 들어오자 사건이 났지만 백엔드가 두 번 받지 않았다. 새 사건이 안 나도
    # 영상을 보는 동안 다시 보낸다.
    backend = Backend(down=2)
    outbox = watch.Outbox(wait=0)
    monkeypatch.setattr(watch, "frames", lambda url, every: [frame_at(t / 10) for t in range(20)])

    watch.watch(Detector([STANDING_IN]), "yolo11s", areas=Areas(LOWER),
                post=backend.post, outbox=outbox)

    assert [e["kind"] for e in backend.got] == ["INTRUSION"]
    assert len(outbox) == 0


def test_다시_붙어도_밀린_것을_잃지_않는다(watch, monkeypatch):
    # 영상이 끊기면 watch 가 돌아 나가고 main 이 다시 부른다. 그 사이에 밀린 것이 사라지면
    # 안 된다.
    backend = Backend(down=100)
    outbox = watch.Outbox(wait=0)
    monkeypatch.setattr(watch, "frames", lambda url, every: [frame_at(t / 10) for t in range(20)])

    watch.watch(Detector([STANDING_IN]), "yolo11s", areas=Areas(LOWER),
                post=backend.post, outbox=outbox)

    assert len(outbox) == 1

    backend.down = 0
    watch.watch(Detector([]), "yolo11s", areas=Areas(LOWER), post=backend.post, outbox=outbox)

    assert [e["kind"] for e in backend.got] == ["INTRUSION"]
