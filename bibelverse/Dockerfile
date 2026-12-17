FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY bibelverse_app ./bibelverse_app
EXPOSE 8000
CMD ["uvicorn", "bibelverse_app.main:app", "--host", "0.0.0.0", "--port", "8000"]
