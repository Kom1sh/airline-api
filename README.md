# Авиакомпания · REST API

[Демо бронирования](https://kom1sh.github.io/airline-api/) · [Swagger UI](https://kom1sh.github.io/airline-api/api.html) · [Проверка в GitHub Actions](https://github.com/Kom1sh/airline-api/actions/workflows/tests.yml)

Финальное задание по Backend. Вариант 5, № 15 в списке группы.

Сервис ищет рейсы, показывает число свободных мест и текущую погоду в пункте назначения. В одном аккаунте можно зарегистрировать нескольких пассажиров, забронировать места и приложить посадочные талоны в PDF.

**Стек** · Python 3.12, FastAPI, Pydantic, SQLAlchemy 2, asyncpg, PostgreSQL 16, HTTPX, aioboto3, MinIO. Ввод-вывод асинхронный. Вычисления bcrypt вынесены в рабочий поток.

## Что можно проверить без установки

В [демо](https://kom1sh.github.io/airline-api/) выберите дату, рейс и свободное место. После бронирования обновите страницу и откройте «Мои брони». Отмените бронь и проверьте, что кресло снова доступно. Расписание вымышленное, записи хранятся в браузере. Статическая страница не отправляет запросов в FastAPI.

В [публичной копии Swagger](https://kom1sh.github.io/airline-api/api.html) доступны схемы и параметры всех 30 операций. Запросы к серверу можно выполнять через `/docs` после запуска проекта. В GitHub Actions при изменениях кода запускаются контейнеры, проверяется доступность Swagger и выполняются интеграционные тесты.

## Запуск

Нужны Docker с Compose v2 или новее, Make и OpenSSL. Для примеров ниже также нужны Bash, curl и jq.

```bash
git clone https://github.com/Kom1sh/airline-api.git
cd airline-api
make init
docker compose up -d --build
docker compose logs -f api
```

Дождитесь `Application startup complete`. Ctrl+C завершит просмотр логов. Откройте [Swagger UI](http://127.0.0.1:8000/docs) или [схему OpenAPI](http://127.0.0.1:8000/openapi.json).

- `make init` создаёт локальный `.env` со случайными паролями и ключом JWT. Повторный запуск сохраняет файл. Без Make скопируйте [.env.example](.env.example) в `.env` и замените каждое `GENERATE` отдельным результатом `openssl rand -hex 32`.
- Compose задаёт `DATABASE_URL` и поднимает PostgreSQL, MinIO и API. Таблицы и закрытый бакет создаются при старте. Данные сохраняются в именованных томах. Наружу открыт только локальный порт 8000.
- Для остановки выполните `docker compose down`. Для повторного запуска используйте `docker compose up -d`. Сохраните исходный `.env` для подключения к существующей БД.
- В учебном стеке используется архивная сборка MinIO от Bitnami. Для публичного развёртывания используйте поддерживаемое S3-хранилище, отдельные ключи с ограниченными правами и HTTPS.

## Проверка через Swagger

1. В `POST /auth/register` передайте email и пароль. В `POST /auth/login` отправьте те же данные. Нажмите **Authorize** и вставьте значение `access_token` без префикса.
2. Для создания расписания назначьте администратора из терминала. Подставьте email зарегистрированного пользователя.

   ```bash
   docker compose exec api python -m app.promote demo@example.com
   ```

3. Создайте два аэропорта и рейс между ними. Даты указывайте с часовым поясом, например `2030-07-14T09:00:00+03:00`. Для бронирования используйте идентификаторы из ответов API.
4. Создайте пассажира и бронь. Загрузите файл через `POST /bookings/{pk}/boarding-pass`. Проверьте скачивание через GET по тому же адресу.

## Сквозной пример с curl

Запускайте команды по порядку в одной Bash-сессии на пустой базе. Идентификаторы берутся из ответов сервера. Для повторного входа сохраните значение переменной `PASSWORD` локально.

```bash
API=http://127.0.0.1:8000
PASSWORD=$(openssl rand -hex 16)
DATA=$(jq -nc --arg p "$PASSWORD" '{email:"demo@example.com",password:$p}')
curl -fsS -X POST "$API/auth/register" -H 'Content-Type: application/json' -d "$DATA"
docker compose exec -T api python -m app.promote demo@example.com
TOKENS=$(curl -fsS "$API/auth/login" -H 'Content-Type: application/json' -d "$DATA")
TOKEN=$(jq -r .access_token <<< "$TOKENS")
request() {
  curl -fsS -H "Authorization: Bearer $TOKEN" "$@"
}
post() {
  request "$API/$1" -H 'Content-Type: application/json' -d "$2"
}

FROM=$(post airports '{"iata":"SVO","name":"Шереметьево","city":"Москва","latitude":55.97,"longitude":37.41}' | jq -r .id)
TO=$(post airports '{"iata":"AER","name":"Сочи","city":"Сочи","latitude":43.45,"longitude":39.95}' | jq -r .id)
FLIGHT=$(post flights "$(jq -nc --argjson a "$FROM" --argjson b "$TO" \
  '{number:"SU123",origin_id:$a,destination_id:$b,capacity:120,
    departure:((now+86400)|todate),arrival:((now+97200)|todate)}')" | jq -r .id)
request "$API/flights?destination_id=$TO&only_available=true&limit=10&offset=0"
request "$API/flights/$FLIGHT/seats"
request "$API/flights/$FLIGHT/weather"

PAX=$(post passengers '{"full_name":"Иван Петров"}' | jq -r .id)
BODY=$(jq -nc --argjson f "$FLIGHT" --argjson p "$PAX" '{flight_id:$f,passenger_id:$p,seat:12}')
BOOKING=$(post bookings "$BODY" | jq -r .id)
request "$API/bookings/$BOOKING"
```

Если рядом с README лежит файл `pass.pdf`, загрузите его и сравните с копией из MinIO.

```bash
request "$API/bookings/$BOOKING/boarding-pass" -F 'file=@pass.pdf;type=application/pdf'
request "$API/bookings/$BOOKING/boarding-pass" -o downloaded.pdf
cmp pass.pdf downloaded.pdf
```

Для обновления пары передайте текущий refresh-токен один раз.

```bash
TOKENS=$(post auth/refresh "$(jq -c '{refresh_token}' <<< "$TOKENS")")
TOKEN=$(jq -r .access_token <<< "$TOKENS")
request "$API/users/me"
```

## Ресурсы и права

| Ресурс | Операции | Доступ |
|---|---|---|
| `/auth/register`, `/auth/login`, `/auth/refresh` | POST | Без авторизации |
| `/users/me` | GET, PUT, DELETE | Свой аккаунт, создание через регистрацию |
| `/airports`, `/flights` | GET, POST на коллекции и GET, PUT, DELETE по ID | Просмотр с токеном, изменения администратором |
| `/passengers`, `/bookings` | GET, POST на коллекции и GET, PUT, DELETE по ID | Только свои записи |
| `/flights/{pk}/seats` | GET | Список номеров свободных мест без данных пассажиров |
| `/flights/{pk}/weather` | GET | Текущая погода [Open-Meteo](https://open-meteo.com/) в аэропорту прилёта, время UTC, °C и км/ч |
| `/bookings/{pk}/boarding-pass` | POST, GET | Только владелец, multipart-поле `file`, PDF до 5 МиБ |

У списков есть `limit` (1–100, по умолчанию 20) и `offset` (от 0). Рейсы фильтруются по `origin_id`, `destination_id`, `number`, `departure_from` включительно, `departure_to` исключительно и `only_available`. Последний фильтр исключает вылетевшие и заполненные рейсы. Для аэропортов есть фильтр `city`, для бронирований — `flight_id`.

## Правила и ошибки

- `Flight` связан с двумя `Airport`. `Booking` ссылается на `Flight` и `Passenger`, а `Passenger` принадлежит `User`. Удаление связанных записей ограничено внешними ключами.
- Номера мест идут от 1 до вместимости. С момента вылета поле `available` равно 0, а `/seats` возвращает пустой список. Бронь доступна до вылета. На рейсе у пассажира одно место. При записи сервис блокирует строку рейса до конца транзакции. Уникальные пары «рейс, место» и «рейс, пассажир» защищены в PostgreSQL.
- PUT бронирования меняет место при прежних `flight_id` и `passenger_id`. При смене места или отмене старый PDF удаляется. Для переноса на другой рейс отмените бронь и создайте новую. Рейс и пассажира с бронью редактировать нельзя.
- Пароль содержит минимум 8 символов и максимум 72 байта UTF-8. JWT доступа действует 15 минут, refresh — 7 дней. Вход и обновление заменяют предыдущий refresh-токен аккаунта. Изменение аккаунта отзывает обе разновидности токенов.
- Проверяются MIME-тип PDF и начальная и конечная сигнатуры. Антивирусной проверки нет. Операции S3 и PostgreSQL не объединены в распределённую транзакцию.
- Ответы об ошибках содержат тот же идентификатор, что заголовок `X-Request-ID` и журнал запроса. Для поиска выполните `docker compose logs api | grep ID`, подставив значение из ответа.

```json
{
  "error": {"code": "conflict", "message": "Место уже занято", "fields": []},
  "request_id": "113a8af751b1457ba930a4b48999661a"
}
```

Коды ошибок включают 401 для недействительного токена, 403 для недостаточных прав, 404 для отсутствующего или чужого объекта, 409 для конфликта, 413 и 415 для файлов, 422 для данных запроса и 502 при ошибке внешнего сервиса.

## Как обрабатывается бронь

1. [Роут](app/routes/travel.py) получает проверенные `flight_id`, `passenger_id` и `seat`. Зависимость `Trips` берёт ID владельца из авторизованного аккаунта.
2. [Сервис](app/services/travel.py) блокирует запись рейса на время транзакции. Проверяет, кому принадлежит пассажир, не наступило ли время вылета и существует ли кресло.
3. [Репозиторий](app/repositories/store.py) ищет на этом рейсе совпадения по месту или пассажиру. При смене места текущая бронь исключается из поиска.
4. Если место занято, сервис возвращает ошибку 409. Иначе сохраняет бронь. После завершения транзакции следующий запрос увидит актуальные данные.

В [тесте](tests/test_api.py) `test_reservations` два пассажира одновременно запрашивают одно место. Ожидаемые ответы — один 201 и один 409.

## Архитектура и тесты

- [Роуты](app/routes) принимают параметры и вызывают [сервисы](app/services). Зависимости собираются через [Depends](app/dependencies.py).
- [Репозитории](app/repositories) выполняют запросы SQLAlchemy. На HTTP-запрос открывается одна транзакция с автоматическим откатом при исключении. [Модели БД](app/models.py) и [схемы Pydantic](app/schemas.py) разделены.
- [Адаптеры](app/adapters) изолируют Open-Meteo и S3. [Middleware и обработчики ошибок](app/main.py) отвечают за журналирование и формат ответов.

```bash
make test
```

[Тесты](tests/test_api.py) используют отдельную схему PostgreSQL для каждого сценария и настоящий MinIO. Проверяются CRUD, роли, ротация JWT, фильтры, гонка за место, запрет брони с момента вылета, доступ к PDF, CORS и Swagger. Ответы погоды в тестах подменяются через HTTPX, включая ошибку провайдера. Реальный запрос есть в примере выше.
