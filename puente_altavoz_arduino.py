"""
Puente Altavoz (Arduino): WebSocket → Puerto serie
==================================================
Conecta al servidor como cliente "altavoz" (slot propio, no expulsa al
puente del ADC), recibe los eventos de la vista Altavoz de la web:

    {"cmd":"altavoz","activo":true,"frecuencia":440}

y los traduce al protocolo del firmware Arduino:

    <frecuencia>D<1|0>\\n
    ej: "440D1" → tone(7, 440)   ·   "440D0" → noTone(7)

El Arduino hace Serial.readStringUntil('\\n'), busca la letra 'D':
izquierda = frecuencia, derecha = activador (1 = sonar, 0 = apagar).

Dependencias:
    pip install pyserial websocket-client

Configuración:
    PUERTO   → variable de entorno PUERTO_ALTAVOZ o la constante de abajo
    WS_URL   → variable de entorno WS_URL o la constante de abajo
"""

import json
import os
import socket
import threading
import time

import serial
import websocket

# =======================================================================
# CONFIGURACIÓN
# =======================================================================
PUERTO = os.environ.get("PUERTO_ALTAVOZ", "COM7")  # Puerto COM del Arduino (CH340)
BAUDIOS = 9600  # Igual que Serial.begin(9600) del firmware
WS_URL = os.environ.get("WS_URL", "wss://arduino.libardo-apps.es")

REINTENTO_WS = 3  # segundos entre reintentos de conexión al WS
PING_INTERVALO = 15  # segundos entre pings de keepalive (evita timeouts de proxy)

# =======================================================================
# Estado global
# =======================================================================
ser = None  # puerto serie (se reabre solo si se desconecta)
lock_serial = threading.Lock()  # evita escrituras simultáneas desde varios hilos


def abrir_serial():
    """Abre el puerto serie del Arduino. Devuelve el objeto o None."""
    try:
        s = serial.Serial(PUERTO, BAUDIOS, timeout=1)
        time.sleep(2)  # el Arduino se reinicia al abrir el puerto (DTR)
        print(f"[SER] Arduino conectado en {PUERTO} @ {BAUDIOS}")
        return s
    except serial.SerialException as e:
        print(f"[SER] No se pudo abrir {PUERTO}: {e}")
        return None


def enviar_altavoz(activo, frecuencia):
    """Envía '<frecuencia>D<1|0>' por el puerto serie."""
    global ser
    linea = f"{int(frecuencia)}D{1 if activo else 0}\n"
    with lock_serial:
        if ser is None or not ser.is_open:
            print(f"[SER] ⚠ Sin puerto abierto — descartado: {linea.strip()}")
            return
        try:
            ser.write(linea.encode("ascii"))
            print(f"[SER] → {linea.strip()}")
        except serial.SerialException as e:
            print(f"[SER] Error al escribir: {e}")


def procesar_mensaje(cmd):
    """Interpreta un mensaje del WS; si es un comando de altavoz, lo envía al serial."""
    try:
        datos = json.loads(cmd)
    except (ValueError, TypeError):
        print(f"[WS] Mensaje no JSON — ignorado: {cmd}")
        return

    if not isinstance(datos, dict) or datos.get("cmd") != "altavoz":
        print(f"[WS] Comando desconocido — ignorado: {cmd}")
        return

    activo = bool(datos.get("activo", False))
    frecuencia = int(datos.get("frecuencia", 0))
    # La web ya limita a 0-20000; doble seguridad por si llega otro emisor
    frecuencia = max(0, min(20000, frecuencia))
    if activo and frecuencia < 31:
        print(f"[WS] ⚠ tone() no suena por debajo de 31 Hz (recibido {frecuencia})")
    enviar_altavoz(activo, frecuencia)


def main():
    global ser
    ser = abrir_serial()

    while True:
        ws = None
        try:
            ws = websocket.WebSocket()
            ws.connect(WS_URL, timeout=10)
            ws.send("altavoz")  # registro obligatorio del protocolo (slot propio)
            ws.settimeout(None)  # recv va en hilo aparte → los envíos no caducan
            # Nagle off (latencia) + keepalive TCP (detectar caídas)
            try:
                ws.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                ws.sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
            except Exception:
                pass
            print(f"[WS] Conectado a {WS_URL} y registrado como 'altavoz'")

            def lector():
                """Recibe los comandos de la web y los manda al Arduino."""
                while True:
                    try:
                        cmd = ws.recv()
                    except Exception:
                        break
                    if not cmd:
                        break  # el servidor cerró la conexión
                    print(f"[WS] ← {cmd}")
                    procesar_mensaje(cmd)

            hilo = threading.Thread(target=lector, daemon=True)
            hilo.start()

            # Hilo principal: keepalive + reapertura del serial si se desconecta
            while hilo.is_alive():
                try:
                    ws.ping()
                except Exception:
                    break
                if ser is None or not ser.is_open:
                    print("[SER] Intentando reabrir el puerto...")
                    ser = abrir_serial()
                time.sleep(PING_INTERVALO)
        except Exception as e:
            print(f"[WS] Desconectado ({e}). Reintentando en {REINTENTO_WS}s...")
        finally:
            if ws is not None:
                try:
                    ws.close()
                except Exception:
                    pass
        time.sleep(REINTENTO_WS)


if __name__ == "__main__":
    main()
