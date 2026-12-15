# ParentControl sync server — stdlib only, no dependencies.
FROM python:3.12-slim
WORKDIR /app
COPY server.py .
EXPOSE 8000
CMD ["python3", "server.py"]
