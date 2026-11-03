"""Ponte MQTT -> API. Mantém compatibilidade com o payload original do ESP32."""

import json
import logging
import os
from datetime import datetime, timezone
import paho.mqtt.client as mqtt
from integracao.api_client import APIClient
from api.validacao import ambiente, pet_id as validar_id


def converter_payload(payload, default_pet):
    if not isinstance(payload, dict):
        raise ValueError("Payload MQTT deve ser objeto.")
    pet = validar_id(payload.get("pet_id", default_pet))
    leitura = ambiente(
        {
            "temperatura_c": payload.get("temperatura_c", payload.get("temperatura")),
            "umidade_percentual": payload.get(
                "umidade_percentual", payload.get("umidade")
            ),
            "luminosidade": payload.get("luminosidade"),
            "timestamp": payload.get(
                "timestamp", datetime.now(timezone.utc).isoformat()
            ),
            "origem": "esp32_mqtt"
            if payload.get("timestamp")
            else "esp32_mqtt_recebimento",
        }
    )
    return pet, leitura


def main():
    logging.basicConfig(level=logging.INFO)
    api = APIClient(timeout=5)
    default_pet = os.getenv("CLYVO_PET_ID", "PET-001")
    topic = os.getenv("MQTT_TOPIC", "clyvo/pet/ambiente")
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

    def on_connect(client, userdata, flags, reason_code, properties):
        if reason_code == 0:
            client.subscribe(topic)
            logging.info("MQTT conectado; tópico %s", topic)

    def on_message(client, userdata, message):
        try:
            if len(message.payload) > 16_000:
                raise ValueError("Payload MQTT muito grande.")
            pet, leitura = converter_payload(
                json.loads(message.payload.decode()), default_pet
            )
            api.chamar("POST", f"/api/pets/{pet}/ambiente", leitura)
            logging.info("Leitura ambiental registrada para %s", pet)
        except (ValueError, RuntimeError, UnicodeError) as exc:
            logging.warning("Leitura recusada: %s", exc)

    def on_connect_fail(client, userdata):
        logging.warning("Broker indisponível; tentando conectar novamente...")

    client.on_connect_fail = on_connect_fail
    client.on_connect = on_connect
    client.on_message = on_message
    client.reconnect_delay_set(1, 30)
    client.connect_async(
        os.getenv("MQTT_BROKER", "broker.hivemq.com"),
        int(os.getenv("MQTT_PORT", "1883")),
        60,
    )
    try:
        client.loop_forever(retry_first_connection=True)
    except KeyboardInterrupt:
        pass
    finally:
        client.disconnect()


if __name__ == "__main__":
    main()
