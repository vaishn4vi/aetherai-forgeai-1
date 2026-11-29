.PHONY: install docs test check demos ui api
install:
	pip install -r requirements.txt
docs:
	python scripts/make_synthetic_docs.py
test:
	python -m pytest
check:
	python -m aether.cli check
demos:
	python scripts/run_demos.py
ui:
	streamlit run ui/app.py
api:
	uvicorn api.main:app --reload
