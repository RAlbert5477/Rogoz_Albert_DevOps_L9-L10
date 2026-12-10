FROM python:3.12-alpine
WORKDIR /init
COPY setup.py .
# Kontener jednorazowy: konfiguruje Zabbix przez API i kończy działanie
CMD ["python", "-u", "setup.py"]
