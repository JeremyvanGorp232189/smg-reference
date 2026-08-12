.PHONY: up down dataset ingest extract eval eval-gate figures baseline smoke test lint

up:
	docker compose up -d --build

down:
	docker compose down

dataset:
	python scripts/download_dataset.py

ingest:
	python scripts/ingest_msmarco.py --target 200000 --queries 500

# builds the graph lane (typed entities + co-occurrence edges) via Claude;
# needs ANTHROPIC_API_KEY + EXTRACTION_ENABLED=true. --eval-first prioritises the
# judged chunks so the graph lane is populated where the benchmark measures it.
# Without this the fused number reproduces without the graph lane's contribution.
extract:
	python scripts/extract_entities.py --eval-first

eval:
	python eval/run_eval.py --limit 200

eval-gate:
	python eval/run_eval.py --limit 200 --gate

figures:
	python eval/make_figures.py

# after a completed full ingest: deploy latest API, set the drift baseline,
# render the report figures
baseline:
	docker compose up -d --build memory-api
	python eval/run_eval.py --limit 200 --gate
	python eval/make_figures.py

smoke:
	bash scripts/smoke.sh

test:
	cd memory-service && python -m pytest tests/ -q

lint:
	cd memory-service && ruff check app/ tests/ && mypy app/
