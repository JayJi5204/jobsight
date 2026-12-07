"""
카메라 영상을 프레임으로 뽑는다.

카메라에 직접 붙지 않고 go2rtc 가 중계하는 것을 받는다. 접속이 늘면 카메라가 먼저
지치고, 비밀번호를 여기까지 들고 올 이유도 없다. 녹화기(MediaMTX)도 같은 자리에서
받아 가므로 한 대에서 둘이 나눠 쓰는 모양이 된다.

H.264 는 앞 프레임이 있어야 뒤를 풀 수 있어서 **프레임을 골라 받을 수는 없다.**
그래서 다 풀기는 하고, 넘파이로 옮기는 일만 골라서 한다 — 색을 바꾸고 복사하는
그쪽이 비싼 일이다. 침입·배회 판정에 30장은 필요 없으니 이 차이가 그대로 남는다.

av(PyAV)를 쓰는 이유는 ffmpeg 을 품은 채로 와서 아무것도 건드리지 않기 때문이다.
opencv 를 넣으면 numpy 를 1.26 에서 2.5 로 올려 버리는데, 이 컨테이너의 torch 는
그 numpy 에 맞춰 세워진 것이다.
"""

import time
from collections import namedtuple

import av

# 같은 compose 안에서 부르는 주소. 컨테이너 이름이 그대로 호스트 이름이 된다.
DEFAULT_URL = "rtsp://go2rtc:8554/CAM-001"

# UDP 로 받으면 망이 바쁠 때 조각이 조용히 빠진다. 녹화와 같은 길로 간다.
TRANSPORT = "tcp"

# 이만큼 아무것도 안 오면 끊긴 것으로 본다. ffmpeg 은 마이크로초로 받는다.
TIMEOUT_SECONDS = 10

# 프레임 한 장과, 그 장에 붙은 시각들.
#   image       넘파이 BGR. 고르지 않은 장에서는 None 이다
#   stream_s    카메라가 붙인 시각. 스트림이 시작한 뒤 몇 초째 그림인지
#   got_at      우리 손에 들어온 시각(monotonic). 벽시계와 견주려고 둔다
#   index       몇 번째로 풀린 장인지. 고르기(every)의 기준이다
#   convert_ms  넘파이로 옮기는 데 걸린 시간. 고르지 않은 장에서는 0 이다
Frame = namedtuple("Frame", "image stream_s got_at index convert_ms")


def options_of():
    """av 에 넘길 설정. RTSP 는 길과 끊김 판정을 여기서 정한다."""

    return {
        "rtsp_transport": TRANSPORT,
        "timeout": str(TIMEOUT_SECONDS * 1_000_000),
    }


def frames(url=None, every=1):
    """
    프레임을 하나씩 내놓는다.

    every 가 5 면 다섯 장 중 한 장만 넘파이로 옮긴다. 나머지 장도 index 와 시각은
    그대로 나오므로, 빠진 장을 세거나 따라가는지 보는 데는 다 쓸 수 있다.
    """

    container = av.open(url or DEFAULT_URL, options=options_of())

    try:
        stream = container.streams.video[0]
        # 여러 갈래로 풀게 둔다. 1080p 를 한 갈래로 풀면 코어 하나가 꽉 찬다.
        stream.thread_type = "AUTO"

        index = 0
        for packet in container.demux(stream):
            for frame in packet.decode():
                image = None
                convert_ms = 0.0

                if index % every == 0:
                    # 옮기는 값을 여기서 잰다. 부르는 쪽에서는 이미 끝난 일이라 잴 수 없다.
                    before = time.perf_counter()
                    image = frame.to_ndarray(format="bgr24")
                    convert_ms = (time.perf_counter() - before) * 1000

                yield Frame(image, float(frame.time or 0.0), time.monotonic(), index, convert_ms)
                index += 1
    finally:
        container.close()


def size_of(url=None):
    """영상 크기와 초당 장수를 본다. 풀기 전에 규격만 알고 싶을 때 쓴다."""

    container = av.open(url or DEFAULT_URL, options=options_of())

    try:
        stream = container.streams.video[0]
        # RTSP 는 초당 장수를 알려 주지 않을 때가 많다. 그러면 ffmpeg 이 어림한 값을 쓴다.
        rate = stream.average_rate or stream.guessed_rate

        return {
            "width": stream.codec_context.width,
            "height": stream.codec_context.height,
            "codec": stream.codec_context.name,
            "fps": float(rate) if rate else None,
        }
    finally:
        container.close()
