FROM python:3.13-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 TUNTUN_ONE_DATA=/data
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home -u 10001 app && mkdir /data && chown app:app /data
COPY . .
USER app
EXPOSE 8170
CMD ["python","-B","-X","utf8","server.py","--no-browser","--behind-proxy"]
