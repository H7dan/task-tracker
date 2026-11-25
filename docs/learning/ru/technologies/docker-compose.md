# Docker Compose

Docker Compose запускает контейнеры, описанные в YAML-файле. Здесь он запускает только PostgreSQL; Django работает из venv.

## Что делает [compose.yaml](../../../../compose.yaml)

- `image: postgres:18` — официальный образ PostgreSQL 18.
- `environment` — `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` создают базу и пользователя при первом запуске. Значения берутся из `.env`: Compose автоматически читает `.env` в папке проекта, поэтому у Django и контейнера один источник настроек.
- `ports: "${POSTGRES_PORT:-5432}:5432"` — открывает порт контейнера на хосте. `:-5432` значит «5432, если переменная не задана». Поменяйте `POSTGRES_PORT`, если порт 5432 занят локальным PostgreSQL.
- `volumes: postgres-data:/var/lib/postgresql` — именованный том сохраняет данные при удалении контейнера. Образы PostgreSQL 18 хранят данные в подпапке с номером версии внутри этого пути, поэтому том подключён на уровень выше, чем в старых инструкциях.
- `healthcheck` с `pg_isready` — Docker периодически спрашивает PostgreSQL, принимает ли он подключения. `$$` экранирует `$`, чтобы переменную раскрыл контейнер, а не Compose.

## Команды

```powershell
docker compose up -d --wait   # запустить в фоне и дождаться готовности
docker compose ps             # статус
docker compose logs db        # логи базы
docker compose stop           # остановить, данные сохраняются
docker compose down -v        # удалить контейнер И том с данными (чистая база)
```

`--wait` опирается на healthcheck: без него `migrate` мог бы запуститься раньше, чем PostgreSQL готов.

Так как Compose читает `.env`, символ `$` в значении воспринимается как переменная. Поэтому README просит секретный ключ без `$`.
