"""
사람이 정해진 영역 안에 서 있는지 본다.

침입은 모델이 판정하지 않는다. "사람이 있다"는 YOLO 가 말해 주고, "들어오면 안 되는
곳에 있다"는 여기서 가린다. 그래서 모델을 갈아타도 이 파일은 그대로 남는다.

**발 위치로 본다.** 상자 한가운데를 쓰면 영역 밖에 서 있어도 머리나 어깨가 선을
넘는 순간 침입이 된다. 사람이 실제로 딛고 선 자리는 상자의 아래 가운데다.

**좌표는 0~1 비율이다.** 픽셀로 적어 두면 해상도를 바꾸거나 모델 입력 크기를 손댈 때
영역이 통째로 어긋난다. 비율로 두면 화면 크기와 무관하게 같은 자리를 가리킨다.

지금은 파일에서 읽는다. 나중에 설정 화면에서 그려 DB 에 넣게 되면 읽는 자리만 바뀌고
판정하는 쪽은 그대로다.
"""

import json
import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]

# compose 에서 AREAS_PATH 로 다른 파일을 물릴 수 있다. 다시 빌드하지 않고 바꾸려는 것이다.
AREAS_PATH = Path(os.getenv("AREAS_PATH") or REPO_ROOT / "ai" / "config" / "areas.json")


def load(path=None):
    """카메라별 영역을 읽는다. 파일이 없으면 영역이 없는 것으로 본다."""

    target = Path(path) if path else AREAS_PATH

    if not target.exists():
        return {}

    return json.loads(target.read_text(encoding="utf-8"))


def intrusion_of(areas, stream_key):
    """그 카메라의 침입 영역. 없으면 None 이고, 그러면 침입 판정을 하지 않는다."""

    return (areas.get(stream_key) or {}).get("intrusion")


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
