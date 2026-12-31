FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV PYTHONUNBUFFERED=1 OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2
RUN python -m src.run_demo
EXPOSE 8501
CMD ["streamlit","run","dashboard/app.py","--server.address=0.0.0.0"]
