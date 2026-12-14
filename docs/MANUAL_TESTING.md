# Протокол ручного тестирования API

Дата проверки: 14 декабря 2026 года.

Тестирование выполнено на локальном Flask-сервере с отдельной временной
SQLite-базой. Для проверки создан пользователь `admin`; тестовый пароль и JWT
после завершения проверки не используются.

## 1. Доступ без JWT

```bash
curl -i http://127.0.0.1:5000/api/data
```

Результат: `401 Unauthorized`.

```json
{"error":"Bearer token is required"}
```

## 2. Аутентификация

```bash
curl -i -X POST http://127.0.0.1:5000/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"<test-password>"}'
```

Результат: `200 OK`; сервер вернул `access_token` и тип `Bearer`.

## 3. Создание записи

```bash
curl -i -X POST http://127.0.0.1:5000/api/data \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"title":"Ручная проверка","content":"API работает корректно"}'
```

Результат: `201 Created`.

```json
{
  "id": 1,
  "title": "Ручная проверка",
  "content": "API работает корректно"
}
```

## 4. Получение записей

```bash
curl -i http://127.0.0.1:5000/api/data \
  -H "Authorization: Bearer $TOKEN"
```

Результат: `200 OK`; массив `items` содержит созданную запись с `id: 1`.

## Вывод

Аутентификация работает, доступ без JWT запрещён, защищённые методы создания и
чтения данных возвращают ожидаемые HTTP-коды и содержимое.
