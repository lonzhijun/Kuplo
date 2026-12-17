FROM python:3.13-slim
WORKDIR /app
RUN pip install --no-cache-dir gunicorn==27.0.1 && mkdir /data && chown 65532:65532 /data
COPY Agentcore/lib/creatorops/providers/tiktok_data.py /app/creatorops/providers/
COPY Agentcore/lib/creatorops/providers/social.py /app/creatorops/providers/
COPY Agentcore/lib/creatorops/providers/tikhub.py /app/creatorops/providers/
COPY services/discovery/gateway.py /app/
ENV DISCOVERY_DB=/data/attempts.sqlite PYTHONDONTWRITEBYTECODE=1
USER 65532:65532
EXPOSE 8080
CMD ["gunicorn","--bind=0.0.0.0:8080","--workers=2","--threads=4","--timeout=35","gateway:application"]
