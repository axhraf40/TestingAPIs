# Image unique pour les trois services (API cible, plateforme, tableau de bord).
FROM python:3.11-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd --create-home appuser && mkdir -p /app/data && chown -R appuser /app
USER appuser
EXPOSE 8000 8001 8501
CMD ["uvicorn", "plateforme.app:app", "--host", "0.0.0.0", "--port", "8000"]
