FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# Mount the raw files:
#   docker run --rm -v "$PWD/raw:/app/raw" -v "$PWD/out:/out" valorant-pipeline
CMD ["sh", "-c", "python pipeline.py --db /out/valorant.db && python analyze.py --db /out/valorant.db --chart /out/comeback_rate.png"]
