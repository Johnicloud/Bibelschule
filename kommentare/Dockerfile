FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY kommentare_app ./kommentare_app
EXPOSE 8000
CMD ["uvicorn", "kommentare_app.main:app", "--host", "0.0.0.0", "--port", "8000"]
