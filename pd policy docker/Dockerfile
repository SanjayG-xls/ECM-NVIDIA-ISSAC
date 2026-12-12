FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
COPY requirements.txt .
RUN python -m pip install --no-cache-dir --extra-index-url https://download.pytorch.org/whl/cu128 -r requirements.txt && python -m pip check
COPY LICENSE .
COPY robofinals robofinals
COPY examples examples
COPY model model
USER 65534:65534
ENTRYPOINT ["python", "-m", "examples.policy_docker.act_policy", "--checkpoint", "/app/model", "--ensemble-window", "15"]
