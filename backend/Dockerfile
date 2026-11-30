FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
ENV TIMESLEW_DB=/data/timeslew.db
EXPOSE 12400
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "12400"]
