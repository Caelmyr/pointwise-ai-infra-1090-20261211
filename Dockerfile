FROM python:3.11-slim
WORKDIR /app
COPY . /app
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1 CHROMAREEL_STATE=/spool
EXPOSE 22350
CMD ["python", "-m", "chromareel", "serve", "--host", "0.0.0.0", "--port", "22350"]
