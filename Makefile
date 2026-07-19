.PHONY: install run lint db-create db-drop

install:
	pip install -r requirements.txt

run:
	python main.py

lint:
	ruff check . && mypy .

# Создать БД вручную (один раз)
db-create:
	psql -U postgres -c "CREATE DATABASE chatgpt_bot;"

db-drop:
	psql -U postgres -c "DROP DATABASE IF EXISTS chatgpt_bot;"
