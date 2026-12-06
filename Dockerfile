# free signals: https://194-242-56-10.sslip.io/m/gh
FROM python:3.12-slim
WORKDIR /app
LABEL org.opencontainers.image.version="1.6.1"
COPY requirements.txt /app/
RUN pip install --no-cache-dir -r requirements.txt
COPY mining.py i18n.py i18n.js artwork.py updates.py autopilot.py core.py core.html core.css core.js activity-trading.svg activity-salvage.svg activity-mining.svg activity-refueling.svg activity-scouting.svg app.py connect_api.py connect.html connected.py intelligence.py capacity.py mixed_mission.py index.html login.html manifest.webmanifest sw.js verse-icon.svg ship-placeholder.svg verse-orbit.svg verse-orbit-mobile.svg /app/
ENV DATA_DIR=/data PORT=8090 PYTHONUNBUFFERED=1
EXPOSE 8090
CMD ["python","/app/app.py"]
