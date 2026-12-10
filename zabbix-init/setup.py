"""
Automatyczna konfiguracja Zabbixa dla projektu TaskBoard (przez Zabbix API).

Tworzy:
  - grupę hostów "TaskBoard",
  - host "TaskBoard" z interfejsem agenta (zabbix-agent:10050),
  - szablony: "Docker by Zabbix agent 2" (kontenery), "Nginx by HTTP" (reverse proxy),
  - scenariusz web sprawdzający stronę główną i /health,
  - prostą kontrolę portu MongoDB (27017),
  - elementy HTTP agent odczytujące statystyki aplikacji (/api/stats),
  - wyzwalacze (triggers) dla awarii.

Skrypt jest idempotentny: jeżeli host "TaskBoard" już istnieje, nic nie zmienia.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

API_URL = os.environ.get("ZBX_API_URL", "http://zabbix-web:8080/api_jsonrpc.php")
ZBX_USER = os.environ.get("ZBX_USER", "Admin")
ZBX_PASSWORD = os.environ.get("ZBX_PASSWORD", "zabbix")

HOST = "TaskBoard"
GROUP = "TaskBoard"
SCENARIO = "TaskBoard"
TEMPLATES = ["Docker by Zabbix agent 2", "Nginx by HTTP"]

_req_id = 0
_token = None


class ApiError(Exception):
    pass


def call(method, params):
    global _req_id
    _req_id += 1
    body = json.dumps({"jsonrpc": "2.0", "method": method, "params": params, "id": _req_id}).encode()
    headers = {"Content-Type": "application/json-rpc"}
    if _token and method not in ("apiinfo.version", "user.login"):
        headers["Authorization"] = f"Bearer {_token}"
    req = urllib.request.Request(API_URL, data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read())
    if "error" in data:
        raise ApiError(f"{method}: {data['error'].get('data') or data['error'].get('message')}")
    return data["result"]


def wait_for_api(timeout=600):
    """Czeka, aż frontend Zabbixa i baza będą gotowe (pierwszy start trwa ~1-2 min)."""
    start = time.time()
    while time.time() - start < timeout:
        try:
            version = call("apiinfo.version", {})
            # Udane logowanie oznacza, że schemat bazy jest już utworzony
            login()
            print(f"Zabbix API gotowe (wersja {version})")
            return
        except Exception as exc:  # noqa: BLE001
            print(f"Czekam na Zabbix API... ({exc})")
            time.sleep(10)
    sys.exit("Zabbix API nie odpowiedziało w wyznaczonym czasie")


def login():
    global _token
    _token = call("user.login", {"username": ZBX_USER, "password": ZBX_PASSWORD})


def get_or_create_group():
    found = call("hostgroup.get", {"filter": {"name": [GROUP]}, "output": ["groupid"]})
    if found:
        return found[0]["groupid"]
    return call("hostgroup.create", {"name": GROUP})["groupids"][0]


def find_templates():
    found = call("template.get", {"filter": {"host": TEMPLATES}, "output": ["templateid", "host"]})
    names = {t["host"] for t in found}
    for name in TEMPLATES:
        if name not in names:
            print(f"UWAGA: nie znaleziono szablonu '{name}', pomijam go")
    return [{"templateid": t["templateid"]} for t in found]


def create_host(groupid, templates):
    result = call("host.create", {
        "host": HOST,
        "name": HOST,
        "description": "Aplikacja TaskBoard (nginx + Node.js + MongoDB) uruchomiona w Docker Compose",
        "groups": [{"groupid": groupid}],
        "interfaces": [{
            "type": 1, "main": 1, "useip": 0, "ip": "", "dns": "zabbix-agent", "port": "10050"
        }],
        "templates": templates,
        "macros": [
            {"macro": "{$NGINX.STUB_STATUS.HOST}", "value": "nginx"},
            {"macro": "{$NGINX.STUB_STATUS.PATH}", "value": "nginx_status"},
            {"macro": "{$NGINX.STUB_STATUS.PORT}", "value": "80"},
        ],
    })
    return result["hostids"][0]


def create_checks(hostid):
    interfaceid = call("hostinterface.get", {"hostids": hostid, "output": ["interfaceid"]})[0]["interfaceid"]

    # 1. Dostępność portu MongoDB (sprawdzana bezpośrednio przez Zabbix Server)
    call("item.create", {
        "hostid": hostid, "interfaceid": interfaceid,
        "name": "MongoDB: port 27017 dostępny",
        "key_": "net.tcp.service[tcp,mongo,27017]",
        "type": 3, "value_type": 3, "delay": "30s",
        "tags": [{"tag": "component", "value": "mongodb"}],
    })

    # 2. Statystyki aplikacji z /api/stats (HTTP agent + JSONPath)
    for key, name, path in [
        ("taskboard.tasks.total", "TaskBoard: liczba wszystkich zadań", "$.total"),
        ("taskboard.tasks.open", "TaskBoard: liczba otwartych zadań", "$.open"),
    ]:
        call("item.create", {
            "hostid": hostid, "name": name, "key_": key,
            "type": 19, "value_type": 3, "delay": "1m",
            "url": "http://nginx/api/stats",
            "preprocessing": [{"type": 12, "params": path, "error_handler": 0, "error_handler_params": ""}],
            "tags": [{"tag": "component", "value": "app"}],
        })

    # 3. Scenariusz web: strona główna + endpoint /health przez nginx
    call("httptest.create", {
        "name": SCENARIO, "hostid": hostid, "delay": "30s", "retries": 1,
        "steps": [
            {"no": 1, "name": "Index", "url": "http://nginx/", "status_codes": "200",
             "required": "TaskBoard", "timeout": "5s"},
            {"no": 2, "name": "Health", "url": "http://nginx/health", "status_codes": "200",
             "required": "\"status\":\"ok\"", "timeout": "5s"},
        ],
        "tags": [{"tag": "component", "value": "app"}],
    })

    # 4. Wyzwalacze
    call("trigger.create", [
        {
            "description": "TaskBoard: aplikacja niedostępna (scenariusz web)",
            "expression": f"last(/{HOST}/web.test.fail[{SCENARIO}])<>0",
            "priority": 4,
            "comments": "Strona główna lub /health przez nginx nie zwraca 200 albo oczekiwanej treści.",
        },
        {
            "description": "TaskBoard: wolna odpowiedź strony głównej (>1 s przez 5 min)",
            "expression": f"avg(/{HOST}/web.test.time[{SCENARIO},Index,resp],5m)>1",
            "priority": 2,
        },
        {
            "description": "MongoDB: port 27017 niedostępny",
            "expression": f"max(/{HOST}/net.tcp.service[tcp,mongo,27017],#3)=0",
            "priority": 4,
        },
    ])


def disable_default_host():
    """Domyślny host 'Zabbix server' szuka agenta na 127.0.0.1, którego tu nie ma - wyłączamy go."""
    found = call("host.get", {"filter": {"host": ["Zabbix server"]}, "output": ["hostid"]})
    if found:
        call("host.update", {"hostid": found[0]["hostid"], "status": 1})


def main():
    wait_for_api()
    if call("host.get", {"filter": {"host": [HOST]}, "output": ["hostid"]}):
        print(f"Host '{HOST}' już istnieje - konfiguracja była wykonana wcześniej.")
        return
    groupid = get_or_create_group()
    templates = find_templates()
    hostid = create_host(groupid, templates)
    create_checks(hostid)
    disable_default_host()
    print(f"Konfiguracja Zabbixa zakończona: host {HOST}, scenariusz web, kontrola MongoDB, "
          f"statystyki aplikacji, podpięte szablony: {len(templates)}.")


if __name__ == "__main__":
    try:
        main()
    except ApiError as exc:
        sys.exit(f"Błąd Zabbix API: {exc}")
