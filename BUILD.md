# Build Halo Jr.

Everything you need to make your own lamp: parts, printing, wiring, assembly and software.

## 1. Parts list

### Electronics
| Part | Qty | Used for |
|---|---|---|
| ESP32 dev board (classic, e.g. ESP32-WROOM DevKit) | 1 | Receives commands from the laptop and drives the servo driver |
| PCA9685 16-channel servo driver | 1 | Drives all 7 servos |
| Large metal-gear servo (MG996R or similar) | 4 | Base turn, upper arm, push rod, head |
| MG90S micro servo | 3 | Iris, camera left/right, camera up/down |
| DC-DC buck converter, 5 A or more | 1 | Turns the power supply down to about 6 V for the servos |
| 12 V DC power adapter, 3 A or more | 1 | Powers the buck converter |
| Capacitor, 1000 µF, 16 V or more | 1 | Smooths servo current spikes (stops resets) |
| USB webcam | 1 | Face following and hand gestures |
| Philips WiZ smart bulb | 1 | The lamp's light |
| Jumper wires, servo extension cables, thick wire for servo power | - | Connections |
| USB data cable for the ESP32 | 1 | Upload code and control over USB |

### Mechanical
| Part | Qty | Used for |
|---|---|---|
| PLA filament | about 1 kg | All printed parts |
| Springs | (fill in) | Help the arm hold its weight |
| Rubber bands | (fill in) | (fill in) |
| Screws and nuts | (fill in) | Joints and mounting |

### Computer
A laptop (Mac or Windows) runs the app, the AI model, gestures and voice. We used an M4 Pro Mac with 24 GB RAM;
a smaller AI model (qwen2.5:3b) runs fine on 8–16 GB.

## 2. Print the parts
All STL files are in [stl/](stl/).

- Material: **PLA**
- Infill: **15% for the base** (heavier, keeps the lamp stable), **10% for everything else** (lighter arm)

## 3. Wiring

### ESP32 → PCA9685 (signal)
| ESP32 | PCA9685 |
|---|---|
| GPIO 25 | SDA |
| GPIO 26 | SCL |
| 3V3 | VCC |
| GND | GND |

### Power (servos)
| From | To |
|---|---|
| 12 V adapter | Buck converter input |
| Buck output + (set to about 6 V) | PCA9685 **V+** (green screw terminal) |
| Buck output − | PCA9685 **GND** (screw terminal) **and** ESP32 GND |
| 1000 µF capacitor | Across the screw terminal (+ to V+, stripe to GND) |

Never connect the buck's + to the ESP32 or to the PCA9685's VCC pin. Use thick wires for servo power,
not the breadboard. All grounds must be joined.

### Servos → PCA9685 channels (default)
| Channel | Servo |
|---|---|
| 0 | Base turn |
| 2 | Upper arm |
| 4 | Push rod |
| 6 | Head |
| 8 | Iris |
| 10 | Camera left/right |
| 12 | Camera up/down |

Plug direction: brown/black wire to GND (board edge), red to V+, orange/yellow to PWM.
Channels and directions can be changed later in the app (Settings tab), no code changes needed.

## 4. Assembly
1. Mount the base turn servo in the printed base.
2. Fit the two arm servos (upper arm and push rod) on the turntable. The two rods form a parallelogram:
   the upper arm sets the height, the push rod sets the forearm angle.
3. Attach the head servo at the end of the forearm. The app tilts it to keep the light pointing the same way.
4. Build the iris in the head with one MG90S.
5. Mount the webcam on the two-servo gimbal (left/right and up/down) on the head.
6. Fit the WiZ bulb in the head.
7. Add the springs (and rubber bands) to help the arm carry its weight.

(Detailed photos and steps: fill in.)

Before attaching the servo horns, centre every servo at 90° from the app's **Servo test** tab.

## 5. Software
1. **ESP32 firmware:** open `halo_app/firmware/HaloJr_firmware/HaloJr_firmware.ino` in the Arduino IDE,
   install the **Adafruit PWM Servo Driver Library**, pick **ESP32 Dev Module** and upload once.
   The Serial Monitor (115200) should show `HALO OK v5 (PCA9685 found)`.
2. **Web app:** follow [halo_app/README.md](halo_app/README.md):
   ```
   cd halo_app
   pip3 install -r requirements.txt
   pip3 install -r requirements-voice.txt
   python3 server.py
   ```
   Open http://localhost:5050 and press Connect.
3. **AI model:** install Ollama from ollama.com, then `ollama pull qwen2.5:7b`.
4. **Bulb:** in the WiZ phone app turn on *Allow local communication*, then press **Find bulb** in the Control tab.
5. **Spotify (optional, needs Premium):** see the Music section in [halo_app/README.md](halo_app/README.md).

## Troubleshooting
| Problem | Fix |
|---|---|
| Servos go limp after a while | Power: bigger buck (5 A), capacitor on V+, thick GND wires |
| `PCA9685 NOT FOUND` | Check SDA/SCL/VCC/GND wires (the firmware also tries SDA/SCL swapped) |
| Port busy when uploading | Stop the app first: `lsof -ti :5050 \| xargs kill -9` |
| ESP32 gets hot | Short circuit: check the board isn't shorted on the breadboard |
