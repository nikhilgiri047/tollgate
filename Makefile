PYTHON ?= python
SRC := src

.PHONY: install test lint fmt run seed docker

install:
	$(PYTHON) -m pip install -e ".[dev]"

test:
	PYTHONPATH=$(SRC) $(PYTHON) -m pytest tests -q

lint:
	PYTHONPATH=$(SRC) $(PYTHON) -m ruff check src tests

fmt:
	PYTHONPATH=$(SRC) $(PYTHON) -m ruff format src tests

run:
	PYTHONPATH=$(SRC) $(PYTHON) -m uvicorn tollgate.main:app --reload --port 8000

seed:
	PYTHONPATH=$(SRC) $(PYTHON) -m tollgate.cli seed

docker:
	docker build -t tollgate:latest .

benchmark:
	PYTHONPATH=$(SRC) $(PYTHON) scripts/benchmark.py
