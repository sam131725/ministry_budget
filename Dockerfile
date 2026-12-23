FROM python:3.12-slim
WORKDIR /app
RUN useradd --create-home app && chown app /app
USER app
ENV PATH=/home/app/.local/bin:$PATH REQUIRE_PASSWORD=1

COPY --chown=app requirements.lock .
RUN pip install --no-cache-dir --user -r requirements.lock

COPY --chown=app ministry_budget ministry_budget
COPY --chown=app .streamlit .streamlit
COPY --chown=app app.py .
# downloads the official data and the embedding model, so the container starts ready
RUN python -m ministry_budget.ingest

EXPOSE 8501
CMD ["sh", "-c", "streamlit run app.py --server.address 0.0.0.0 --server.port ${PORT:-8501} --server.headless true"]
