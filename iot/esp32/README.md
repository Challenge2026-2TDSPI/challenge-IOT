# ESP32

Firmware para DHT22 e LDR com envio de leituras por MQTT.

| Sensor | Pino |
|---|---|
| DHT22 | GPIO 15 |
| LDR (analógico) | GPIO 34 |

O circuito está em `diagram.json`. Bibliotecas: WiFi (ESP32), PubSubClient, DHT sensor library e Adafruit Unified Sensor.

Configure Wi-Fi, broker e tópico em `sketch.ino`. O tópico padrão é `clyvo/pet/ambiente`; o firmware publica temperatura, umidade e luminosidade a cada cinco segundos.

```json
{"temperatura": 25, "umidade": 60, "luminosidade": 1800}
```

A ponte `python -m integracao.mqtt_ingest`, executada na raiz do projeto, associa o payload a `CLYVO_PET_ID` e o encaminha à API. Consulte o [README](../../README.md) para configuração e execução.
