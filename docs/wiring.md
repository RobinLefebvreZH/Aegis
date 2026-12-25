# Wiring

![Wiring on the real boards](wiring.png)

| Part | Pin | Pico 2 | Physical pin |
|---|---|---|---|
| Screen | VCC | 3V3 | 36 |
| Screen | LED | GP9 | 12 |
| Screen | GND | GND | 38 |
| Screen | CS | GP17 | 22 |
| Screen | RESET | GP15 | 20 |
| Screen | DC | GP20 | 26 |
| Screen | SDI (MOSI) | GP19 | 25 |
| Screen | SCK | GP18 | 24 |
| Screen | SDO (MISO) | not connected | |
| Touch | T_CLK | GP10 | 14 |
| Touch | T_DIN | GP11 | 15 |
| Touch | T_DO | GP12 | 16 |
| Touch | T_CS | GP21 | 27 |
| Touch | T_IRQ | GP22 | 29 |
| Approve | one leg / other leg | GP14 / GND | 19 / 18 |
| Reject | one leg / other leg | GP13 / GND | 17 / 13 |
| ESP32 (not used yet) | VIN | VBUS | 40 |
| ESP32 (not used yet) | GND | GND | 8 |
| ESP32 (not used yet) | D16 | GP4 | 6 |
| ESP32 (not used yet) | D17 | GP5 | 7 |

Never connect the ESP32's own USB while its VIN is wired to the Pico: two 5 V supplies would meet. The screen, touch and button wiring has been tested. The ESP32 link has not.
