# Secure REST API

[![CI and security checks](https://github.com/extravaganova/secure-rest-api/actions/workflows/ci.yml/badge.svg)](https://github.com/extravaganova/secure-rest-api/actions/workflows/ci.yml)

Учебный проект для лабораторной работы № 1 по дисциплине
«Информационная безопасность».

Цель проекта — разработать защищённый REST API на Python с JWT-аутентификацией,
защитой от SQL-инъекций и XSS, а также автоматическими проверками безопасности
в GitHub Actions.

## Статус

Реализован функциональный API с SQLite, JWT-аутентификацией, пользовательскими
записями, базовыми мерами защиты от SQLi, XSS и ошибок аутентификации, а также
автоматическими тестами и security-сканерами в GitHub Actions.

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
export JWT_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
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

## Реализованные меры защиты

### Защита от SQL-инъекций

Приложение не собирает SQL-запросы конкатенацией строк. Поиск пользователя,
чтение записей и фильтрация по владельцу выполняются через SQLAlchemy. Значения
передаются базе отдельно от текста запроса и обрабатываются как параметры.
Интеграционный тест с логином `' OR 1=1 --` подтверждает, что такая строка не
обходит аутентификацию.

### Защита от XSS

API принимает и возвращает только JSON. Пользовательские поля проверяются по
типу, длине и отсутствию пустых значений. Перед включением в ответ `title` и
`content` экранируются через `markupsafe.escape`, поэтому HTML-теги и обработчики
событий возвращаются как текст, а не активная разметка.

Дополнительно все ответы содержат заголовки `Content-Security-Policy`,
`X-Content-Type-Options`, `X-Frame-Options` и `Referrer-Policy`. Размер тела
запроса ограничен 16 КиБ.

### Защита аутентификации

- Пароли хешируются алгоритмом scrypt с солью и не хранятся в открытом виде.
- Для новых пользователей требуется пароль длиной не менее 12 символов.
- JWT подписывается алгоритмом HS256 и действует 30 минут.
- Токен содержит обязательные `sub`, `iat`, `exp`, `iss`, `aud` и `jti`.
- Сервер проверяет подпись, срок действия, издателя и аудиторию токена.
- Защищённые маршруты принимают JWT только в заголовке `Authorization: Bearer`.
- Для неизвестного пользователя и неправильного пароля возвращается одинаковая
  ошибка, не раскрывающая наличие учётной записи.
- Приложение отказывается запускаться без `JWT_SECRET_KEY` длиной не менее
  32 символов. Секрет задаётся через окружение и не хранится в репозитории.

### Проверки безопасности

Набор интеграционных тестов проверяет SQLi-нагрузку, экранирование XSS,
отклонение повреждённых и просроченных JWT, обязательность секрета, ограничение
размера запроса и наличие защитных HTTP-заголовков.

## CI/CD

Workflow `.github/workflows/ci.yml` автоматически запускается при каждом push в
`main` и при создании или обновлении pull request в `main`. Проверки выполняются
в трёх независимых заданиях:

1. `Tests` запускает интеграционные тесты и измеряет покрытие.
2. `SAST (Bandit)` анализирует Python-код на распространённые небезопасные
   конструкции.
3. `SCA (pip-audit)` сверяет production-зависимости с базой известных
   уязвимостей Python Packaging Advisory Database.

После каждого запуска GitHub Actions сохраняет `coverage.xml`, `bandit.json` и
`pip-audit.json` в разделе Artifacts на 30 дней. Найденная уязвимость или ошибка
теста завершает соответствующее задание с ошибкой.

## Лицензия

Проект распространяется по лицензии MIT.
