FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY reconcile.py report.html.j2 ./
ENTRYPOINT ["python","reconcile.py"]


COPY licenses /app/licenses
