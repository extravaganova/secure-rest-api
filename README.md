# Secure REST API

Учебный проект для лабораторной работы № 1 по дисциплине
«Информационная безопасность».

Цель проекта — разработать защищённый REST API на Python с JWT-аутентификацией,
защитой от SQL-инъекций и XSS, а также автоматическими проверками безопасности
в GitHub Actions.

## Статус

Реализован функциональный API с SQLite, JWT-аутентификацией и пользовательскими
записями. Меры защиты и CI/CD будут дополнены на следующих этапах.

## Стек

- Python 3.12+
- Flask
- SQLAlchemy и SQLite
- PyJWT
- scrypt для хеширования паролей
- unittest и Coverage

## Локальный запуск

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
export JWT_SECRET_KEY='replace-with-a-random-secret-at-least-32-bytes'
flask --app secure_rest_api create-user admin
secure-rest-api
```

Сервер будет доступен по адресу `http://127.0.0.1:5000`.

## API

### `POST /auth/login`

Проверяет логин и пароль и возвращает JWT:

```bash
curl -X POST http://127.0.0.1:5000/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"your-password"}'
```

### `GET /api/data`

Возвращает записи текущего пользователя. Требует JWT:

```bash
curl http://127.0.0.1:5000/api/data \
  -H "Authorization: Bearer $TOKEN"
```

### `POST /api/data`

Создаёт новую запись текущего пользователя. Требует JWT:

```bash
curl -X POST http://127.0.0.1:5000/api/data \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"title":"Первая запись","content":"Данные лабораторной работы"}'
```

## Тесты

```bash
python -m coverage run -m unittest discover -s tests -v
python -m coverage report
```

## Лицензия

Проект распространяется по лицензии MIT.
