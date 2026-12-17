FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY bibliothek_app ./bibliothek_app
EXPOSE 8000
CMD ["uvicorn", "bibliothek_app.main:app", "--host", "0.0.0.0", "--port", "8000"]
