FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1
WORKDIR /code
COPY requirements.txt /code/
RUN pip install --no-cache-dir -r requirements.txt
COPY . /code/

RUN chmod +x /code/entrypoint.dev.sh /code/entrypoint.prod.sh