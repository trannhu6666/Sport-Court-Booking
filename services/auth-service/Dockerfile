FROM python:3.12-slim
WORKDIR /app
COPY services/auth-service/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY services/auth-service/main.py ./services/auth-service/main.py
COPY database/auth ./database/auth
ENV AUTH_DATABASE_URL=sqlite:////data/auth.sqlite3
EXPOSE 8000
WORKDIR /app/services/auth-service
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
