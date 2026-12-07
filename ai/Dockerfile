FROM nvcr.io/nvidia/pytorch:25.08-py3

WORKDIR /app/ai

RUN python -c "import torch, numpy; print('torch==' + torch.__version__); print('numpy==' + numpy.__version__)" > /tmp/pins.txt

RUN pip install --no-cache-dir -c /tmp/pins.txt \
    fastapi \
    "uvicorn[standard]" \
    "psycopg[binary]" \
    python-dotenv \
    pymupdf \
    sentence-transformers \
    av \
    ultralytics

RUN pip uninstall -y opencv-python \
 && pip install --no-cache-dir -c /tmp/pins.txt opencv-python-headless

RUN python -c "import torch; assert torch.version.cuda, 'torch가 CPU 휠로 바뀌었다'" \
 && python -c "import numpy; assert numpy.__version__.startswith('1.'), 'numpy 가 2 로 올라갔다'" \
 && python -c "import cv2, ultralytics"

ENV YOLO_CONFIG_DIR=/app/ai/weights
ENV YOLO_WEIGHTS=/app/ai/weights/yolo11s.pt

RUN mkdir -p /app/ai/weights \
 && cd /app/ai/weights \
 && python -c "from ultralytics import YOLO; YOLO('yolo11s.pt')"

COPY ai/pyproject.toml ./
COPY ai/config ./config
COPY ai/src ./src

ENV PYTHONPATH=/app/ai/src

EXPOSE 8099

CMD ["python", "-m","uvicorn","jobsight.api:app", \
    "--host","0.0.0.0","--port","8099","--app-dir","src"]
