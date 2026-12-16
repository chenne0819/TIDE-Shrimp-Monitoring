FROM python:3.12.12-slim-bookworm AS api-base
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /srv/tide/web/backend
COPY web/backend/requirements-lock.txt ./
RUN --mount=type=cache,target=/root/.cache/pip python -m pip install -r requirements-lock.txt
RUN useradd --uid 10001 --create-home tide \
    && install -d -o tide -g tide /srv/tide/web/storage
USER tide
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

# Keep application edits out of the worker's Python and OpenCV installation layers.
FROM scratch AS application
COPY web/backend/alembic.ini /backend/
COPY web/backend/migrations/ /backend/migrations/
COPY web/backend/app/ /backend/app/
COPY web/agent/skills/ /agent/skills/

FROM python:3.14.1-slim-bookworm AS tracking-python

FROM tracking-python AS analyzer-wheels
ARG TORCH_WHEELS=cpu
COPY tracking/requirements.txt /tmp/tracking-requirements.txt
RUN --mount=type=cache,target=/root/.cache/pip \
    case "$TORCH_WHEELS" in cpu|cu126) ;; *) exit 2 ;; esac \
    && sed "s/cu126/$TORCH_WHEELS/g" /tmp/tracking-requirements.txt > /tmp/analyzer-requirements.txt \
    && python -m pip wheel --wheel-dir=/wheels -r /tmp/analyzer-requirements.txt

FROM api-base AS worker
USER root
# Keep the analyzer interpreter and its site-packages separate from the queue worker.
COPY --from=tracking-python /usr/local/ /opt/python314/
# Pin the OpenCV runtime libraries and their transitive dependencies to one Debian snapshot.
RUN rm -f /etc/apt/sources.list /etc/apt/sources.list.d/debian.sources \
    && printf '%s\n' 'deb [check-valid-until=no] https://snapshot.debian.org/archive/debian/20260301T000000Z bookworm main' \
        'deb [check-valid-until=no] https://snapshot.debian.org/archive/debian-security/20260301T000000Z bookworm-security main' > /etc/apt/sources.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && printf '%s\n' /opt/python314/lib > /etc/ld.so.conf.d/tracking-python.conf \
    && ldconfig \
    && /opt/python314/bin/python3.14 -m venv /opt/analyzer
RUN --mount=type=bind,from=analyzer-wheels,source=/wheels,target=/wheels \
    /opt/analyzer/bin/python -m pip install --no-index /wheels/*.whl \
    && /opt/analyzer/bin/python -c "import cv2, torch, torchvision; print(cv2.__version__, torch.__version__, torchvision.__version__)"
COPY tracking/general_track/ /srv/tide/tracking/general_track/
COPY tracking/shrimp_monitoring/ /srv/tide/tracking/shrimp_monitoring/
COPY web/backend/scripts/worker_health.py scripts/
COPY --from=application / /srv/tide/web/
ENV ANALYZER_ROOT=/srv/tide/tracking ANALYZER_PYTHON=/opt/analyzer/bin/python MPLBACKEND=Agg
USER tide
CMD ["python", "-m", "app.worker"]

FROM api-base AS api
COPY --from=application / /srv/tide/web/
