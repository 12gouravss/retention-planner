FROM python:3.12 AS full
FROM python:3.12-slim
# LightGBM needs this system library. The full Python image has it, so nothing has to be installed.
COPY --from=full /usr/lib/*/libgomp.so.1 /usr/local/lib/
RUN ldconfig
WORKDIR /app
COPY requirements.txt requirements-azure.txt ./
RUN pip install --no-cache-dir -r requirements-azure.txt
COPY . .
RUN useradd --create-home planner
USER planner
EXPOSE 8001
CMD ["uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8001"]
