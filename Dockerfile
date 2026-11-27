FROM python:3.12-alpine

WORKDIR /app

COPY server.py .
COPY public/ ./public/

EXPOSE 8080

CMD ["python", "-u", "server.py"]
