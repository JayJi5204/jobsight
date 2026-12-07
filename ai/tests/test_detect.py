import numpy as np
import pytest


@pytest.fixture
def detect(light_import):
    return light_import("jobsight.vision.detect")


class FakeBox:
    """ultralytics 의 Boxes 가 내놓는 모양만 흉내 낸다."""

    def __init__(self, xyxy, conf):
        self.xyxy = [xyxy]
        self.conf = [conf]


def test_상자를_우리_모양으로_옮긴다(detect):
    people = detect.people_of([FakeBox([10.4, 20.6, 110.0, 300.2], 0.88)])

    assert len(people) == 1
    assert people[0] == detect.Person(10.4, 20.6, 110.0, 300.2, 0.88)


def test_사람이_없으면_빈_목록이다(detect):
    assert detect.people_of([]) == []


def test_넘파이_값을_파이썬_값으로_바꾼다(detect):
    # 넘파이 값을 그대로 들고 가면 사건을 JSON 으로 보낼 때 터진다.
    boxes = [FakeBox(np.array([1, 2, 3, 4], dtype=np.float32), np.float32(0.5))]
    person = detect.people_of(boxes)[0]

    assert type(person.x1) is float
    assert type(person.confidence) is float
