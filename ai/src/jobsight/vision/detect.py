"""
프레임에서 사람을 찾는다.

침입과 배회는 모델이 아니라 규칙이 판정한다. 모델이 할 일은 "저기 사람이 있다"
하나뿐이라, 사람 말고는 아예 보지 않게 해 둔다.

thor 에서 같은 40장(사람이 없는 장면)을 네 모델에 먹여 본 값이다.

    모델        한 장        헛것으로 본 사람
    yolo11n    8.7 ms     거의 매 장 (최고 0.39)
    yolo11s    9.4 ms     0 건
    yolo11m   18.9 ms     6 건 (최고 0.42)
    yolo11l   22.1 ms     6 건 (최고 0.37)

**큰 모델이 더 나빴다.** m 과 l 은 의자에 걸쳐 둔 검은 패딩을 사람이라 하고, s 만
한 건도 내지 않는다. 더 빠르기까지 해서 s 를 기본으로 둔다.

다만 이 측정은 한쪽만 본 것이다. 사람이 없는 장면이라 **헛것을 보는지만 쟀고, 진짜
사람을 놓치는지는 재지 못했다.** 큰 모델이 보통 이기는 쪽이 그쪽이므로, 사람이 찍힌
영상이 모이면 다시 견줘야 한다.

**따라보기는 모델이 아니라 추적기가 한다.** ultralytics 가 들고 있는 ByteTrack 을 쓴다.
직접 짜면 사람이 겹치거나 한두 장 놓쳤을 때를 손으로 다뤄야 하는데, 그쪽이 추적에서
틀리기 쉬운 자리 전부다. 이미 들어 있는 것을 쓰는 편이 낫다.

밖에서는 Detector 와 Person 만 보인다. 모델을 갈아타도 추적과 규칙은 그대로 두려는
것이다.
"""

import os
from collections import namedtuple

import numpy as np
from ultralytics import YOLO

# COCO 80클래스에서 사람은 0 번이다.
PERSON = 0

# 이미지에 받아 둔 가중치. compose 가 YOLO_WEIGHTS 로 덮을 수 있다.
DEFAULT_WEIGHTS = "/app/ai/weights/yolo11s.pt"

# 640 과 속도가 같았다. 멀리 있는 사람은 큰 쪽이 유리하다.
DEFAULT_IMGSZ = 960

# 겉모습을 보지 않아 빠르다. botsort 는 사람 생김새로도 잇지만, 고정 카메라에서 한
# 구역을 보는 일이라 그만큼의 값을 치를 이유가 아직 없다. 바꿀 일이 생기면 YOLO_TRACKER
# 로 덮는다.
DEFAULT_TRACKER = "bytetrack.yaml"

# 기본값 0.25 는 너무 낮다. 다만 이 값은 아직 사람이 찍힌 영상으로 맞춘 것이 아니다.
# 사건이 흐르기 시작하면 오탐 기록을 보고 다시 정해야 한다.
DEFAULT_CONF = 0.4

# 상자 하나. 좌표는 원본 프레임 기준이다. track_id 는 따라볼 때만 붙는다.
Person = namedtuple("Person", "x1 y1 x2 y2 confidence track_id", defaults=(None,))


def people_of(boxes):
    """YOLO 결과를 우리 모양으로 옮긴다. 모델 없이 시험할 수 있게 떼어 뒀다."""

    people = []

    for box in boxes:
        x1, y1, x2, y2 = (float(v) for v in box.xyxy[0])
        people.append(Person(x1, y1, x2, y2, float(box.conf[0]), id_of(box)))

    return people


def id_of(box):
    """
    추적 번호.

    따라보지 않은 상자에는 없고, 따라보는 중이라도 갓 나타난 사람은 아직 번호를 못
    받는다. 둘 다 None 이다 - 누구인지 모르는 것은 같다.
    """

    found = getattr(box, "id", None)

    return None if found is None else int(found[0])


class Detector:
    """사람을 찾는 일 하나만 한다."""

    def __init__(self, weights=None, imgsz=DEFAULT_IMGSZ, conf=DEFAULT_CONF, tracker=None):
        self.weights = weights or os.getenv("YOLO_WEIGHTS") or DEFAULT_WEIGHTS
        self.imgsz = imgsz
        self.conf = conf
        self.tracker = tracker or os.getenv("YOLO_TRACKER") or DEFAULT_TRACKER
        self.model = YOLO(self.weights)

        # 첫 몇 장은 커널이 준비되느라 느리다. 빈 그림으로 미리 한 번 돌려 둔다.
        # 세우는 데 몇 초 더 걸리지만, 켜자마자 들어온 첫 사건이 느려지지 않는다.
        self._run(np.zeros((imgsz, imgsz, 3), dtype=np.uint8))

    def find(self, image):
        """프레임 한 장에서 사람을 찾는다. 없으면 빈 목록이다."""

        return people_of(self._run(image).boxes)

    def follow(self, image):
        """
        같은 사람을 프레임 너머로 이어 본다. 사람마다 track_id 가 붙는다.

        배회는 "영역이 10초 동안 비지 않았다" 가 아니다 - 열 사람이 차례로 지나가도
        그렇게 된다. 한 사람이 떠나지 않는 것이라서 누가 누군지 알아야 센다.

        **앞 장을 기억한다.** persist 를 끄면 매 장이 첫 장이 되어 번호가 계속 새로
        난다. 그래서 이 메서드는 한 영상에 하나씩만 두고 순서대로 먹여야 한다.
        """

        return people_of(self._follow(image).boxes)

    def _follow(self, image):
        return self.model.track(
            image,
            imgsz=self.imgsz,
            conf=self.conf,
            classes=[PERSON],
            persist=True,
            tracker=self.tracker,
            verbose=False,
        )[0]

    def _run(self, image):
        return self.model.predict(
            image,
            imgsz=self.imgsz,
            conf=self.conf,
            classes=[PERSON],
            verbose=False,
        )[0]
