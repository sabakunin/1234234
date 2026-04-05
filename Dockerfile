FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1
COPY bot-requirements.txt .
RUN pip install --no-cache-dir -r bot-requirements.txt
COPY bot.py admin_bot.py .
CMD ["python", "bot.py"]
