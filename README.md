# TaskBoard – projekt końcowy Docker (Lab 9–10)

Wielokontenerowa aplikacja do zarządzania zadaniami (Express + MongoDB) za reverse proxy nginx,
monitorowana przez Zabbix 7.0. Całość uruchamiana jednym poleceniem Docker Compose.

## Uruchomienie

Wymagany Docker Desktop (Windows/macOS) lub Docker Engine z pluginem Compose (Linux).

```bash
docker compose up -d --build
docker compose ps
docker compose logs -f zabbix-init   # konfiguracja Zabbixa, pierwszy start ok. 1–3 min
```

| Usługa         | Adres                     | Dane logowania     |
|----------------|---------------------------|--------------------|
| TaskBoard      | http://localhost:8080     | –                  |
| Zabbix (web)   | http://localhost:8081     | Admin / zabbix     |

Porty i hasła można zmienić, kopiując `.env.example` do `.env` (plik jest opcjonalny).

## Struktura

```
compose.yml            definicja całego stosu
app/                   aplikacja Node.js (Dockerfile, src/, public/)
nginx/nginx.conf       reverse proxy + stub_status dla Zabbixa
zabbix-init/           skrypt konfigurujący Zabbix przez API (host, scenariusz web, wyzwalacze)
```

## Przykład użycia (API)

```bash
curl -X POST localhost:8080/api/tasks -H "Content-Type: application/json" -d '{"title":"Oddać projekt","priority":"wysoki"}'
curl localhost:8080/api/tasks
curl localhost:8080/api/stats
curl localhost:8080/health
```

W PowerShell zamiast `curl` użyj `curl.exe` (alias `curl` to `Invoke-WebRequest`).

## Test awarii

```bash
docker compose stop mongo     # po ok. 1–2 min w Zabbix: problem "MongoDB: port 27017 niedostępny" i awaria scenariusza web
docker compose start mongo    # problemy zostają rozwiązane automatycznie
```

## Zatrzymanie

```bash
docker compose down        # zostawia dane w wolumenach
docker compose down -v     # usuwa również dane
```
