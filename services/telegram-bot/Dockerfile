FROM python:3.12-slim

WORKDIR /app
RUN pip install --no-cache-dir fastapi uvicorn httpx

COPY telegram-bot/bot.py /app/bot.py

EXPOSE 8095
CMD ["uvicorn", "bot:app", "--host", "0.0.0.0", "--port", "8095"]
