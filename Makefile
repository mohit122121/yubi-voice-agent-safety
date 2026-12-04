export PYTHONPATH := src
export VOICEAUDIT_LOG_LEVEL ?= WARNING
.PHONY: run test bench sample
run:
	python3 -m voiceaudit.cli demo --n 20000
test:
	python3 -m pytest -q --cov=voiceaudit --cov-report=term-missing
bench:
	python3 -m voiceaudit.cli bench --n 100000
