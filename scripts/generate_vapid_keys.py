"""Genera el par de claves VAPID para Web Push (issue #96).

Uso: python3 scripts/generate_vapid_keys.py

Imprime dos lineas, `VAPID_PUBLIC_KEY=...` y `VAPID_PRIVATE_KEY=...`, para copiarlas al `.env` del
entorno (o a las variables del stack de despliegue). Se ejecuta una sola vez por entorno. Rotar las
claves invalida todas las suscripciones existentes.

ATENCION: la clave privada se imprime a proposito, y es la unica salida donde aparece. No la guardes en
logs, en ficheros versionados ni en el historial de la terminal compartida.
"""

import base64

from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

PRIVATE_KEY_BYTES = 32


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def main() -> None:
    key = ec.generate_private_key(ec.SECP256R1())
    private_raw = key.private_numbers().private_value.to_bytes(PRIVATE_KEY_BYTES, "big")
    public_raw = key.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    print(f"VAPID_PUBLIC_KEY={_b64url(public_raw)}")
    print(f"VAPID_PRIVATE_KEY={_b64url(private_raw)}")


if __name__ == "__main__":
    main()
