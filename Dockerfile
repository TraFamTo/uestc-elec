FROM python:3.11-slim-bookworm AS assets
WORKDIR /src
COPY common.py manual.py portal.py ledger.js app.js tariff.js style.css rand0.py rand0.js index.html ./
COPY quote_api.py quote_card.py quote_schedule.py quote_store.py quote_worker.py quote_ui.js ./
COPY THIRD_PARTY.md weather_store.py weather_data.py weather_regions.json weather_ui.js weather_panel.html ./
COPY nas/ nas/
WORKDIR /src/nas
RUN python -c "from deploy import source; from pathlib import Path; out=Path('/assets'); out.mkdir(); [(out/k).write_bytes(v) for k,v in source().items() if k!='Dockerfile']"

# Runtime image
FROM python:3.11-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources \
 && printf 'Acquire::ForceIPv4 "true";\nAcquire::Retries "1";\nAcquire::https::Timeout "20";\n' > /etc/apt/apt.conf.d/80elec \
 && apt-get update -o APT::Update::Error-Mode=any && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    chromium xvfb x11vnc novnc websockify fonts-wqy-zenhei fonts-noto-cjk ca-certificates openssl libatomic1 \
 && rm -rf /var/lib/apt/lists/* \
 && pip install --no-cache-dir --only-binary=:all: --timeout 30 --retries 1 playwright==1.58.0 pillow==11.3.0
RUN useradd -m -u 10001 elec && install -d -m 700 -o elec -g elec /data /profile
WORKDIR /app
USER elec
RUN python -c "from playwright.sync_api import sync_playwright; p=sync_playwright().start(); b=p.chromium.launch(executable_path='/usr/bin/chromium'); print(b.version); b.close(); p.stop()"

# Dashboard files
COPY --from=assets /assets/ /app/
RUN python -c "import server,collector,rand0,quote_card; quote_card._font(18,False); quote_card._font(18,True)" && test -f /usr/share/novnc/core/rfb.js
CMD ["python","server.py"]
