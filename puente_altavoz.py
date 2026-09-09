"""
Puente Altavoz: Servidor WebSocket → Puerto serie
=================================================
Recibe los comandos del frontend (vía el servidor) para encender/apagar un
altavoz y fijar su frecuencia, y los reenvía por el puerto serie al
dispositivo. También reenvía al servidor las líneas de texto que el
dispositivo escriba (acks/telemetría), que aparecen en el terminal de la web.

Registro: el primer mensaje al servidor es "altavoz" (tipo de cliente
propio, distinto de "arduino" para no expulsar al puente del ADC).

Protocolo hacia el dispositivo (una línea JSON por comando, terminada en \\n):
    {"cmd":"altavoz","activo":true,"frecuencia":440}\\n
    activo:     true → tono activo, false → apagar.
    frecuencia: 0-20000 Hz (el servidor ya la recorta al rango audible).

Dependencias:
    pip install pyserial websocket-client
"""

import queue
import socket
import threading
import time

import serial
import websocket

PUERTO = "COM12"                # Puerto COM del dispositivo con altavoz
BAUDIOS = 115200
WS_URL = "wss://arduino.libardo-apps.es"  # Producción: "wss://arduino.libardo-apps.es"

REINTENTO_WS = 3  # segundos entre reintentos de conexión al WS
PING_INTERVALO = 15  # segundos entre pings de keepalive (evita timeouts de proxy)

# Cola de mensajes hacia el WebSocket (texto: líneas que escribe el dispositivo)
cola_ws = queue.Queue(maxsize=200)

ser = None  # puerto serie (compartido con el hilo del WS)


def encolar_mensaje(msg):
    """Encuela una línea de texto (str) hacia el WS."""
    try:
        cola_ws.put_nowait(msg)
    except queue.Full:
        pass  # si el servidor va lento, se descarta esta línea


def hilo_websocket():
    """Mantiene la conexión WS: envía las líneas del dispositivo y recibe comandos.

    La recepción (recv) va en un hilo aparte, así el envío de líneas nunca se
    bloquea ni caduca por timeout, y el cierre por parte del servidor se
    detecta al instante para reconectar.
    """
    global ser
    while True:
        ws = None
        try:
            ws = websocket.WebSocket()
            ws.connect(WS_URL, timeout=10)
            ws.send("altavoz")  # registro obligatorio del protocolo (slot propio)
            # Bloqueante: los send no caducan por timeout (recv va en otro hilo)
            ws.settimeout(None)
            # Nagle off (latencia) + keepalive TCP (detectar caídas)
            try:
                ws.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                ws.sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
            except Exception:
                pass
            print(f"[WS] Conectado a {WS_URL} y registrado como 'altavoz'")

            cerrado = threading.Event()
            ultimo_ping = time.monotonic()

            def lector():
                """Recibe comandos del frontend y los escribe en el serial."""
                try:
                    while not cerrado.is_set():
                        cmd = ws.recv()  # bloqueante; auto-responde los pings
                        if not cmd:
                            break       # el servidor cerró la conexión
                        print(f"[WS] Comando del frontend: {cmd}")
                        if ser is not None:
                            # Una línea JSON terminada en \n para readStringUntil
                            ser.write(cmd.encode("ascii") + b"\n")
                except Exception:
                    pass
                finally:
                    cerrado.set()
                    try:
                        ws.shutdown()  # interrumpe el envío del hilo principal
                    except Exception:
                        try:
                            ws.sock.shutdown(socket.SHUT_RDWR)
                        except Exception:
                            pass

            threading.Thread(target=lector, daemon=True).start()

            while not cerrado.is_set():
                try:
                    msg = cola_ws.get(timeout=0.05)
                    ws.send(msg)
                except queue.Empty:
                    # Sin datos pendientes: ping de keepalive periódico
                    if time.monotonic() - ultimo_ping > PING_INTERVALO:
                        ultimo_ping = time.monotonic()
                        ws.ping()
                except Exception:
                    cerrado.set()
                    raise
        except Exception as e:
            print(f"[WS] Desconectado ({e}). Reintentando en {REINTENTO_WS}s...")
        finally:
            if ws is not None:
                try:
                    ws.close()
                except Exception:
                    pass
        time.sleep(REINTENTO_WS)


def main():
    global ser
    try:
        ser = serial.Serial(PUERTO, BAUDIOS, timeout=1)
    except serial.SerialException as e:
        print(f"Error de conexión: {e}")
        return

    # Hilo que mantiene la conexión WebSocket
    threading.Thread(target=hilo_websocket, daemon=True).start()

    print(f"--- Puente altavoz: {PUERTO} ⇄ {WS_URL} ---\n")

    try:
        while True:
            try:
                linea = ser.readline()
            except Exception:
                time.sleep(0.05)
                continue
            if not linea:
                continue
            texto = linea.decode("utf-8", errors="replace").strip()
            if not texto:
                continue
            print(f"[SER] {texto}")
            # Reenviar al servidor → aparece en el terminal de la web (evento altavoz_msg)
            encolar_mensaje(texto)
    except KeyboardInterrupt:
        print("\nConexión finalizada por el usuario.")
    finally:
        if ser.is_open:
            ser.close()


if __name__ == "__main__":
    main()
