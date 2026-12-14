FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    OPENBLAS_NUM_THREADS=1 \
    OMP_NUM_THREADS=1

RUN python -m pip install --no-cache-dir \
    grpcio==1.85.3 protobuf==7.36.2 numpy==2.3.1 \
    scipy==1.17.0 opencv-python-headless==4.13.0.92

COPY docker/robofinals/ robofinals/
COPY integration/ integration/
COPY stage4/ stage4/
COPY stage5/ stage5/
COPY stage6/ stage6/
COPY ["ECM Setup Procedure/examples/policy_docker/", "examples/policy_docker/"]

ENTRYPOINT ["python", "-m", "integration.docker_policy"]
