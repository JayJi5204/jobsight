"""
사람이 정해진 영역 안에 서 있는지 본다.

침입은 모델이 판정하지 않는다. "사람이 있다"는 YOLO 가 말해 주고, "들어오면 안 되는
곳에 있다"는 여기서 가린다. 그래서 모델을 갈아타도 이 파일은 그대로 남는다.

**발 위치로 본다.** 상자 한가운데를 쓰면 영역 밖에 서 있어도 머리나 어깨가 선을
넘는 순간 침입이 된다. 사람이 실제로 딛고 선 자리는 상자의 아래 가운데다.

**좌표는 0~1 비율이다.** 픽셀로 적어 두면 해상도를 바꾸거나 모델 입력 크기를 손댈 때
영역이 통째로 어긋난다. 비율로 두면 화면 크기와 무관하게 같은 자리를 가리킨다.

**영역은 백엔드가 쥐고 있다.** 설정 화면에서 그린 것이 DB 에 들어가고 여기서는 받아
쓴다. 현장마다 다른 값이라 파일에 적어 두면 고칠 때마다 다시 올려야 한다.
"""

import json
import logging
import os
import time
import urllib.error
import urllib.request

log = logging.getLogger(__name__)

DEFAULT_BACKEND = "http://backend:8080"

TIMEOUT_SECONDS = 5

# 영역을 다시 받는 간격. 그린 사람이 저장하고 나서 이만큼 안에 판정에 반영된다.
REFRESH_SECONDS = 30

INTRUSION = "intrusion"
LOITER = "loiter"


def endpoint_of():
    """영역을 받을 주소를 짠다."""

    # compose 는 .env 에 없는 이름을 빈 글자로 넘긴다. 없는 것과 같이 다룬다.
    base = os.getenv("BACKEND_URL") or DEFAULT_BACKEND
    return base.rstrip("/") + "/api/cameras/areas"


def fetch(url=None):
    """백엔드가 쥔 영역을 전부 받는다. 카메라 이름이 열쇠다."""

    with urllib.request.urlopen(url or endpoint_of(), timeout=TIMEOUT_SECONDS) as response:
        return json.loads(response.read())


def area_of(areas, stream_key, kind=INTRUSION):
    """그 카메라의 그 영역. 없으면 None 이고, 그러면 그 종류를 판정하지 않는다."""

    return (areas.get(stream_key) or {}).get(kind) or None


def intrusion_of(areas, stream_key):
    """그 카메라의 침입 영역."""

    return area_of(areas, stream_key, INTRUSION)


def loiter_of(areas, stream_key):
    """그 카메라의 배회 영역."""

    return area_of(areas, stream_key, LOITER)


class Areas:
    """
    영역을 들고 있다가 가끔 다시 받는다.

    **못 받으면 들고 있던 것을 그대로 쓴다.** 백엔드가 잠깐 끊긴 것과, 영역이 없어서
    아무도 못 잡는 것은 전혀 다른 일이다. 끊긴 동안 들어온 사람을 놓치면 안 된다.

    프레임마다 묻지 않는다. 초당 서른 장이 들어오는데 매 장 물으면 백엔드가 그 횟수를
    그대로 받는다.
    """

    def __init__(self, every=REFRESH_SECONDS, clock=time.monotonic, source=fetch):
        self.every = every
        self.clock = clock
        self.source = source
        self.areas = {}
        self.at = None

    def current(self):
        """지금 쓸 영역. 때가 되면 다시 받는다."""

        now = self.clock()

        if self.at is not None and now - self.at < self.every:
            return self.areas

        try:
            self.areas = self.source()
        except (urllib.error.URLError, OSError, ValueError) as reason:
            # 다음 차례까지는 다시 묻지 않는다. 백엔드가 죽어 있으면 매번 기다리게 된다.
            log.warning("영역을 받지 못했습니다. 들고 있던 것을 씁니다 - %s", reason)

        self.at = now

        return self.areas

    def of(self, stream_key, kind=INTRUSION):
        """그 카메라의 그 영역."""

        return area_of(self.current(), stream_key, kind)


def foot_of(person, width, height):
    """사람이 딛고 선 자리를 0~1 비율로 돌려준다. 상자의 아래 가운데다."""

    x = (person.x1 + person.x2) / 2 / width
    y = person.y2 / height

    return x, y


def inside(polygon, x, y):
    """
    점이 다각형 안에 있나.

    점에서 오른쪽으로 광선을 하나 쏴서 변을 몇 번 지나는지 센다. 홀수면 안, 짝수면
    밖이다. 다각형이 오목하든 볼록하든 통한다.
    """

    crossings = 0
    count = len(polygon)

    for i in range(count):
        ax, ay = polygon[i]
        bx, by = polygon[(i + 1) % count]

        # 점의 높이가 변의 두 끝 사이에 있을 때만 그 변을 지날 수 있다.
        if (ay > y) == (by > y):
            continue

        # 그 높이에서 변이 놓인 x 를 구한다. 점보다 오른쪽이면 한 번 지난 것이다.
        at = ax + (y - ay) * (bx - ax) / (by - ay)
        if at > x:
            crossings += 1

    return crossings % 2 == 1


def intruders(polygon, people, width, height):
    """영역 안에 서 있는 사람만 고른다. 영역이 없으면 아무도 고르지 않는다."""

    if not polygon:
        return []

    return [p for p in people if inside(polygon, *foot_of(p, width, height))]
