"""
영상을 계속 보다가 침입을 백엔드에 알린다.

**따로 도는 프로세스다.** 매뉴얼 질의응답(api.py)과 한 컨테이너에 넣으면 둘의 수명이
묶인다. 탐지가 죽어도 /ask 는 살아야 하고, 반대도 그렇다.

**침입과 배회는 세는 법이 다르다.** 침입은 "영역 안에 누군가 있다"가 이어지면 되는
일이라 누가 누군지 몰라도 선다. 배회는 아니다 — "영역이 10초 동안 비지 않았다"는 열
사람이 차례로 지나가도 참이 된다. 한 사람이 떠나지 않는 것이라서 따라봐야 센다.

**시각은 영상에서 읽는다.** 벽시계로 세면 프레임이 밀렸을 때 0.5초가 아닌 것을 0.5초로
본다. 스트림 시각은 그 장이 실제로 찍힌 때라서, 늦게 도착해도 간격이 그대로 남는다.

**한 번만 알린다.** 들어와 있는 동안 매 장 알리면 10초에 백 건이 쌓인다. 한 번 알린
뒤에는 영역이 몇 초 이어서 비어야 다음 사건을 받는다 — 한 장 비는 것으로 무장을 풀면
영역 가에 선 사람 하나가 1초마다 새 사건을 만든다.

**끝났다는 말은 따로 한다.** 사건을 적는 순간에는 그것이 언제 끝날지 알 수 없다.
영역이 조용해진 것을 보고 나서야 끝난 줄 안다. 그래서 영역이 비면 백엔드에 따로 알리고,
어느 사건을 닫을지는 백엔드가 고른다 — 여기서 사건 번호를 들고 있으면 영상이 끊길
때마다 잃고, 잃은 번호의 사건은 영영 안 닫힌다.

**못 보낸 것은 쌓아 두었다가 다시 보낸다.** 백엔드는 배포 때마다 다시 뜬다. 그 몇십
초 사이에 난 침입을 버리면 기록에 아예 남지 않는다. 난 시각은 보낼 때가 아니라 잡을
때 적어 두므로 늦게 닿아도 그대로다. 비었다는 말도 같은 줄에 세운다 — 그것만 먼저
닿으면, 뒤늦게 닿은 사건은 닫아 줄 말이 이미 지나가 버려 영영 안 닫힌다.

    python -m jobsight.vision.watch
    python -m jobsight.vision.watch --url rtsp://go2rtc:8554/CAM-002
    python -m jobsight.vision.watch --hold 1.0
"""

import argparse
import json
import logging
import os
import time
import urllib.error
import urllib.request
from collections import deque
from datetime import datetime, timezone

from . import area
from .stream import DEFAULT_URL, frames

log = logging.getLogger(__name__)

# 영역 안에 이만큼 이어서 있으면 침입이다. ARGOS·KISA 가 쓰는 값이다. 더 짧게 두면
# 영역 선을 스치고 지나가는 사람이 걸리고, 길게 두면 뛰어 지나가는 사람을 놓친다.
HOLD_SECONDS = 0.5

# 서른 장 중 세 장에 한 번 — 초당 열 장. 0.5초를 보려면 다섯 장이면 넉넉하고,
# 남는 시간은 열과 전력으로 돌려준다. (yolo11s 는 한 장에 9.4ms 다.)
EVERY = 3

# 백엔드의 EventKind 와 글자까지 같아야 한다.
KIND_INTRUSION = "INTRUSION"
KIND_LOITERING = "LOITERING"

# 한 사람이 영역 안에 이만큼 머물면 배회다. 침입의 0.5초와 달리 길게 두는 것은, 짧게
# 두면 서서 전화를 받는 사람까지 걸리기 때문이다.
LOITER_SECONDS = 10.0

# 한 번 알린 뒤 이만큼 이어서 비어야 다음 사건을 받는다. 짧게 두면 영역 가에 선 사람
# 하나가 1초마다 새 사건을 만들고, 길게 두면 나갔다 바로 들어온 것을 한 건으로 묶는다.
CLEAR_SECONDS = 3.0

TIMEOUT_SECONDS = 5

# 영상이 끊겼을 때 다시 붙기까지 기다리는 시간.
RECONNECT_SECONDS = 5

# 못 보낸 것을 다시 보내 보기까지 기다리는 시간. 보낼 때마다 영상 보기가 멈추므로,
# 백엔드가 죽어 있는 동안 매 장 두드리면 탐지가 같이 멈춘다.
RETRY_SECONDS = 5

# 쌓아 둘 수 있는 만큼. 넘치면 가장 오래된 것부터 버린다. 몇 초에 한 건이 나도 한
# 시간은 넉넉히 버틴다 — 그보다 길게 죽어 있으면 사건보다 백엔드가 먼저 문제다.
OUTBOX_LIMIT = 1000


def events_url():
    """침입을 적어 보낼 주소."""

    base = os.getenv("BACKEND_URL") or area.DEFAULT_BACKEND
    return base.rstrip("/") + "/api/events"


def clear_url():
    """영역이 빈 것을 적어 보낼 주소."""

    return events_url() + "/clear"


def key_of(url):
    """주소에서 카메라 이름을 뽑는다. rtsp://go2rtc:8554/CAM-001 -> CAM-001"""

    return url.rstrip("/").rsplit("/", 1)[-1]


class Watcher:
    """
    영역 하나를 지켜보는 것들의 바탕.

    비었다는 말은 한 번만 해야 한다. 매 장 하면 1초에 열 번 같은 말을 보내고, 아예 안
    하면 사건이 영영 안 닫힌다. 그래서 할 말을 쌓아 두었다가, 묻는 쪽이 한 번 가져간다.
    """

    over = False

    def done(self):
        """비었다고 말할 차례인가. 한 번 알린 영역이 조용해졌을 때만 한 번 참이다."""

        if not self.over:
            return False

        self.over = False
        return True


class Stay:
    """한 사람이 영역 안에 머문 기록."""

    def __init__(self, at):
        self.since = at
        self.last = at
        self.fired = False


class Dwell(Watcher):
    """
    사람마다 영역 안에 머문 시간을 세고, 오래 머물면 한 번 알린다.

    **Gate 와 달리 누가 누군지 알아야 한다.** 침입은 영역이 비지 않는 것으로 서지만,
    배회는 한 사람이 떠나지 않는 것이다. 열 사람이 차례로 지나간 것과 한 사람이 열 번
    서성인 것은 전혀 다른 일이다.

    **사람마다 한 번만 알린다.** 10초를 넘긴 뒤로도 계속 알리면 서 있는 동안 사건이
    쌓인다.

    **잠깐 안 보여도 세던 것은 지우지 않는다.** 따라보기는 사람이 가려지면 한두 장을
    놓친다. 그때마다 처음부터 세면 10초가 영영 차지 않는다.

    **오래 안 보이면 잊는다.** 번호는 사람이 지나갈 때마다 새로 난다. 들고만 있으면
    하루에 수천 개가 쌓인다. 잊은 사람이 다시 오면 그때는 새 사람으로 센다 — 나가서
    한참 있다 돌아온 것은 머문 것이 아니다.
    """

    def __init__(self, hold=LOITER_SECONDS, clear=CLEAR_SECONDS):
        self.hold = hold
        self.clear = clear
        self.seen = {}
        self.over = False
        self.at = None

    def look(self, inside, now_s):
        """지금 영역 안에 있는 사람들의 번호를 넣는다. 알릴 번호들을 돌려준다."""

        if self.at is not None and now_s < self.at:
            if any(s.fired for s in self.seen.values()):
                self.over = True

            self.seen.clear()

        self.at = now_s

        say = []

        for track_id in inside:
            stay = self.seen.get(track_id)

            if stay is None:
                stay = Stay(now_s)
                self.seen[track_id] = stay

            stay.last = now_s

            if not stay.fired and now_s - stay.since >= self.hold:
                stay.fired = True
                say.append(track_id)

        gone = [k for k, s in self.seen.items() if now_s - s.last >= self.clear]
        told = any(self.seen[k].fired for k in gone)

        for track_id in gone:
            del self.seen[track_id]

        # 알린 사람이 다 나가고 영역까지 비어야 비었다고 한다. 둘이 서성이다 하나만
        # 나간 것은 빈 것이 아니다.
        if told and not self.seen:
            self.over = True

        return say


class Gate(Watcher):
    """
    영역 안에 사람이 머문 시간을 세고, 알릴 때를 한 번 말해 준다.

    **한 번 알린 뒤에는 영역이 조용해질 때까지 다시 알리지 않는다.** 한 장이라도 비면
    곧바로 무장을 풀면, 한 사람이 서 있는 동안 1초마다 새 사건이 난다. thor 에서 실제로
    그랬다 — 영역 가에 선 사람 하나가 31초에 일곱 건을 만들었다.

        06:59:48.203  침입
        06:59:48.910  침입   0.7초 뒤
        06:59:50.108  침입   1.2초 뒤
        06:59:50.899  침입   0.8초 뒤

    발 위치가 영역 가에서 흔들리거나 모델이 한 장을 놓치면 "비었다"가 한 장 끼고, 그
    한 장이 무장을 풀어 버린 것이다. 그래서 비어 있는 것도 이어져야 센다.

    **그 사이에 세던 시간은 지우지 않는다.** 한 장 놓친 것 때문에 0.5초를 처음부터 다시
    세면, 모델이 가끔 놓치는 자리에서는 아무도 잡지 못한다.

    **영상 시각이 뒤로 가면 처음부터 다시 센다.** 영상이 끊겨 다시 붙으면 스트림 시각이
    0 부터 시작한다. 그대로 두면 since 가 끊기기 전 값으로 남아, 그 시각을 다시 지나기
    까지 몇 분 동안 아무도 잡지 못한다.
    """

    def __init__(self, hold=HOLD_SECONDS, clear=CLEAR_SECONDS):
        self.hold = hold
        self.clear = clear
        self.since = None
        self.empty_since = None
        self.fired = False
        self.over = False
        self.at = None

    def look(self, inside, now_s):
        """영역 안에 사람이 있나와 영상 시각을 넣는다. 알릴 때면 True 를 한 번 준다."""

        if self.at is not None and now_s < self.at:
            # 다시 붙은 것이다. 그 전에 알린 사건은 여기서 끝난 것으로 본다 — 영상이
            # 끊긴 동안 그 사람이 나갔는지는 알 길이 없고, 모르는 채로 두면 테두리가
            # 영영 깜빡인다.
            if self.fired:
                self.over = True

            self.since = None
            self.empty_since = None
            self.fired = False

        self.at = now_s

        if not inside:
            if self.empty_since is None:
                self.empty_since = now_s

            # 이만큼 이어서 비었으면 그 사건은 끝난 것이다. 다음 사람을 받는다.
            if now_s - self.empty_since >= self.clear:
                if self.fired:
                    self.over = True

                self.since = None
                self.fired = False

            return False

        self.empty_since = None

        if self.since is None:
            self.since = now_s

        if self.fired or now_s - self.since < self.hold:
            return False

        self.fired = True
        return True


def ids_of(people):
    """따라본 번호들. 번호가 없는 사람은 누구인지 모르므로 배회로 세지 않는다."""

    return [p.track_id for p in people if p.track_id is not None]


def event_of(stream_key, caught, model, kind=KIND_INTRUSION, at=None):
    """
    백엔드에 보낼 한 건.

    신뢰도는 걸린 사람 중 가장 높은 것을 적는다. 여럿이 들어와도 사건은 하나이고,
    나중에 문턱값을 다시 정할 때 보고 싶은 것은 가장 확실했던 쪽이다.
    """

    return {
        "streamKey": stream_key,
        "kind": kind,
        "detectedAt": (at or datetime.now(timezone.utc)).isoformat(),
        "model": model,
        "confidence": round(max(p.confidence for p in caught), 3) if caught else None,
    }


def clear_of(stream_key, kind, at=None):
    """
    영역이 비었다고 보낼 한 마디.

    어느 사건을 닫을지는 적지 않는다. 카메라와 종류만 보내면 백엔드가 아직 안 닫힌
    것을 모두 닫는다. 그래서 다시 붙어 세던 것을 다 잃은 뒤에도, 영역이 한 번 비기만
    하면 묵은 사건까지 함께 풀린다.
    """

    return {
        "streamKey": stream_key,
        "kind": kind,
        "clearedAt": (at or datetime.now(timezone.utc)).isoformat(),
    }


def send(event, url=None):
    """침입 한 건을 백엔드에 적는다."""

    request = urllib.request.Request(
        url or events_url(),
        data=json.dumps(event).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        return response.status


def send_clear(body, url=None):
    """영역이 비었다고 백엔드에 적는다."""

    return send(body, url or clear_url())


class Outbox:
    """
    백엔드에 보낼 것들을 줄 세워 두고, 앞에서부터 보낸다.

    **앞의 것이 안 가면 뒤의 것도 보내지 않는다.** 사건과 비었다는 말이 뒤바뀌어 닿으면
    사건이 안 닫힌다. 하나라도 막히면 거기서 멈추고 다음 차례를 기다린다.

    **백엔드가 받지 않겠다고 한 것은 버린다.** 4xx 는 다시 보내도 같은 답이 온다 — 모르는
    카메라, 모양이 틀린 몸통. 그것을 붙들고 있으면 뒤에 선 것이 영영 못 간다. 5xx 와
    닿지 못한 것은 백엔드가 다시 뜨면 받을 수 있으니 남긴다.
    """

    def __init__(self, wait=RETRY_SECONDS, limit=OUTBOX_LIMIT, clock=time.monotonic):
        self.wait = wait
        self.items = deque()
        self.limit = limit
        self.clock = clock
        self.next_try = None

    def __len__(self):
        return len(self.items)

    def put(self, post, body, name):
        """줄 끝에 세우고 보내 본다. 앞에 막힌 것이 있으면 그 차례까지 기다린다."""

        if len(self.items) >= self.limit:
            _, _, dropped = self.items.popleft()
            log.warning("쌓아 둔 것이 %d 건을 넘어 가장 오래된 %s 을 버립니다", self.limit, dropped)

        self.items.append((post, body, name))
        self.flush()

    def flush(self):
        """보낼 차례면 앞에서부터 보낸다. 다 보냈으면 True."""

        if not self.items:
            return True

        if self.next_try is not None and self.clock() < self.next_try:
            return False

        late = self.next_try is not None
        sent = 0

        while self.items:
            post, body, name = self.items[0]

            try:
                post(body)
            except urllib.error.HTTPError as reason:
                if not 400 <= reason.code < 500:
                    return self._stuck(name, reason)

                log.warning("%s 을 백엔드가 받지 않아 버립니다 - %s", name, reason)
            except (urllib.error.URLError, OSError) as reason:
                return self._stuck(name, reason)

            self.items.popleft()
            sent += 1

        if late:
            log.info("밀려 있던 %d 건을 다시 보냈습니다", sent)

        self.next_try = None
        return True

    def _stuck(self, name, reason):
        self.next_try = self.clock() + self.wait
        log.warning("%s 을 적지 못했습니다. %g초 뒤에 다시 보냅니다 (밀린 것 %d 건) - %s",
                    name, self.wait, len(self.items), reason)
        return False


def tell(outbox, post, stream_key, caught, model, kind, name):
    """사건 하나를 알린다."""

    log.info("%s %s - %d 명, 신뢰도 %.2f", stream_key, name, len(caught),
             max(p.confidence for p in caught))

    outbox.put(post, event_of(stream_key, caught, model, kind), name + " 사건")


def quiet(outbox, clear, stream_key, gate, dwell):
    """비워진 영역이 있으면 비었다고 알린다."""

    for watcher, kind, name in ((gate, KIND_INTRUSION, "침입"), (dwell, KIND_LOITERING, "배회")):
        if not watcher.done():
            continue

        log.info("%s %s 영역이 비었습니다", stream_key, name)

        outbox.put(clear, clear_of(stream_key, kind), name + " 영역이 빈 것")


def watch(detector, model, url=None, every=EVERY, stream_key=None,
          gate=None, dwell=None, areas=None, post=send, clear=send_clear, outbox=None):
    """
    영상이 끊길 때까지 보면서 침입과 배회를 알린다.

    detector 와 model 을 밖에서 받는 것은, 이 함수를 시험할 때 GPU 를 세우지 않으려는
    것이다. 끊기면 그대로 돌아 나간다 — 다시 붙는 일은 main 이 한다. outbox 도 main 이
    들고 있어야 다시 붙는 사이에 밀린 것을 잃지 않는다.
    """

    url = url or DEFAULT_URL
    stream_key = stream_key or key_of(url)
    gate = gate or Gate()
    dwell = dwell or Dwell()
    areas = areas or area.Areas()
    outbox = outbox if outbox is not None else Outbox()

    for frame in frames(url, every=every):
        # 새 사건이 안 나도 밀린 것은 보낸다. 차례가 아니면 바로 돌아온다.
        outbox.flush()

        if frame.image is None:
            continue

        intrusion = areas.of(stream_key, area.INTRUSION)
        loiter = areas.of(stream_key, area.LOITER)

        # 영역이 하나도 없으면 모델을 돌릴 이유가 없다. 세고 있던 것도 접는다 — 그리던
        # 사람이 영역을 지웠는데 이미 센 시간으로 알리면, 없는 영역에서 사건이 난 것이
        # 된다.
        if not intrusion and not loiter:
            gate.look(False, frame.stream_s)
            dwell.look([], frame.stream_s)
            quiet(outbox, clear, stream_key, gate, dwell)
            continue

        height, width = frame.image.shape[:2]
        people = detector.follow(frame.image)

        caught = area.intruders(intrusion, people, width, height)

        if gate.look(bool(caught), frame.stream_s):
            tell(outbox, post, stream_key, caught, model, KIND_INTRUSION, "침입")

        staying = area.intruders(loiter, people, width, height)

        # 한 사람씩 따로 난다. 둘이 같이 서성여도 각자의 10초를 센 것이다.
        for track_id in dwell.look(ids_of(staying), frame.stream_s):
            tell(outbox, post, stream_key, [p for p in staying if p.track_id == track_id],
                 model, KIND_LOITERING, "배회")

        quiet(outbox, clear, stream_key, gate, dwell)


def main():
    parser = argparse.ArgumentParser(description="영상을 보다가 침입을 알린다")
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--every", type=int, default=EVERY)
    parser.add_argument("--hold", type=float, default=HOLD_SECONDS)
    parser.add_argument("--loiter", type=float, default=LOITER_SECONDS)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    # 여기서만 부른다. 위에 두면 이 파일을 불러오는 것만으로 numpy 와 torch 가 따라온다.
    from .detect import Detector

    detector = Detector()
    model = os.path.basename(detector.weights).removesuffix(".pt")
    stream_key = key_of(args.url)
    gate = Gate(hold=args.hold)
    dwell = Dwell(hold=args.loiter)
    areas = area.Areas()
    outbox = Outbox()

    log.info("%s 를 봅니다 - %s, 침입 %g초 · 배회 %g초, 세 장 중 한 장",
             stream_key, model, args.hold, args.loiter)

    while True:
        try:
            watch(detector, model, url=args.url, every=args.every,
                  stream_key=stream_key, gate=gate, dwell=dwell, areas=areas,
                  outbox=outbox)
            log.warning("영상이 끝났습니다. 다시 붙습니다")
        except Exception:
            log.exception("보다가 멈췄습니다. 다시 붙습니다")

        time.sleep(RECONNECT_SECONDS)


if __name__ == "__main__":
    main()
