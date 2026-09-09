# 🔊 Altavoz — Control por Serial

## Arquitectura

```
Frontend (index.html)  →  {"cmd":"altavoz",...}  →  Servidor (index.ts)
        →  WS  →  Puente (puente_altavoz.py)  →  Serial  →  Dispositivo (firmware)
```

El estado del altavoz (on/off + frecuencia) es global en el servidor y se
sincroniza con todos los frontends conectados (evento `altavoz`). Al
reconectarse el dispositivo, el servidor le reenvía el último estado.

## Registro

El puente se registra con el tipo de cliente **`altavoz`** (slot propio del
servidor; coexiste con `arduino` del ADC y no lo expulsa):

```
altavoz
```

## Comando al dispositivo

El servidor envía al puente una línea JSON por comando y el puente la escribe
en el puerto serie **terminada en `\n`** (lista para `readStringUntil('\n')`):

```json
{"cmd":"altavoz","activo":true,"frecuencia":440}
```

| Campo         | Tipo   | Valores                                        |
| ------------- | ------ | ---------------------------------------------- |
| `activo`      | bool   | `true` = encender tono, `false` = apagar       |
| `frecuencia`  | int    | 0–20000 Hz (el servidor la recorta y redondea) |

## Firmware del dispositivo (ejemplo Arduino)

```cpp
#define PIN_ALTAVOZ 8

void setup() {
  Serial.begin(115200);
  pinMode(PIN_ALTAVOZ, OUTPUT);
}

void loop() {
  if (Serial.available()) {
    String linea = Serial.readStringUntil('\n');
    linea.trim();

    // Parseo manual (NO usar sscanf con %f en AVR; ver memoria del repo)
    // Formato: {"cmd":"altavoz","activo":true,"frecuencia":440}
    int idxActivo = linea.indexOf("\"activo\":");
    int idxFreq   = linea.indexOf("\"frecuencia\":");
    if (idxActivo > 0 && idxFreq > 0) {
      bool activo = linea.substring(idxActivo + 9).startsWith("true");
      int freq = linea.substring(idxFreq + 13).toInt();
      if (activo && freq >= 31 && freq <= 20000) {
        tone(PIN_ALTAVOZ, freq);
      } else {
        noTone(PIN_ALTAVOZ);
      }
    }
  }
}
```

> `tone()` en AVR admite de 31 Hz a 65535 Hz; se filtra a ≤ 20000 Hz porque
> la web limita el rango a 0–20000.

## Respuestas del dispositivo (opcional)

Cualquier línea de texto que el firmware escriba por serial se reenvía al
servidor y aparece en el terminal de la web como evento `altavoz_msg`:

```
ALT_ON:440
ALT_OFF
```

## Ejecución del puente

```bash
pip install pyserial websocket-client
python puente_altavoz.py   # editar PUERTO (COM) y WS_URL arriba del archivo
```

## Vista web

La vista **Altavoz** del dashboard ofrece:

- Chip de estado: `SIN CONEXIÓN` / `CONECTADO` / `ENVIADO ✓` / `OFFLINE ❌`.
- Toggle de encendido/apagado (al encender se reenvía la frecuencia guardada).
- Slider + campo numérico de frecuencia (0–20000 Hz, paso 1), con throttle de
  60 ms al arrastrar y envío final asegurado al soltar.
- LED de estado en el sidebar (verde = dispositivo conectado).

## Prueba end-to-end (sin hardware)

Con el servidor corriendo (`pnpm run dev`):

```bash
node test-altavoz.mjs
```

Simula el dispositivo `altavoz` + un frontend y verifica el comando, el
broadcast de estado, el ack y los eventos de conexión/desconexión.
