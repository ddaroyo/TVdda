FROM python:3.12-alpine

RUN apk add --no-cache ffmpeg libva-intel-driver

WORKDIR /app

COPY server.py .
COPY public/ ./public/

EXPOSE 8080

CMD ["python", "-u", "server.py"]
