FROM python:3.12-slim
WORKDIR /app
COPY . .
RUN pip install --no-cache-dir .
EXPOSE 8471
CMD ["jalid", "serve", "--port", "8471", "--db", "/data/jalid.db"]
