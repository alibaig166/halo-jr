# Build Halo Jr.

Everything you need to make your own lamp: parts, printing, wiring, assembly and software.

## 1. Parts list

### Printed parts
All 18 STL files are in [stl/](stl/), with quantities, infill and where each part goes.
About 1.6 kg of PLA in total.

### Motors
| Part | Qty | Where |
|---|---|---|
| MG996R metal-gear servo | 4 | Base turn (upper base), upper arm (left turret tower), push rod / forearm (right turret tower), head tilt (wrist) |
| MG90S micro servo (SG90 also fits) | 3 | Iris, camera left/right, camera up/down |

### Electronics
| Part | Qty | Used for |
|---|---|---|
| ESP32 dev board (classic ESP32-WROOM DevKit) | 1 | Gets commands from the laptop, drives the servo driver |
| PCA9685 16-channel servo driver | 1 | Drives all 7 servos |
| DC-DC buck converter, 5 A or more | 1 | Turns the adapter's voltage down to about 6 V for the servos |
| 12 V DC power adapter, 3 A or more | 1 | Powers the buck converter |
| Capacitor, 1000 µF, 16 V or more | 1 | Smooths servo current spikes so nothing resets |
| USB webcam (small module) | 1 | Face following and hand gestures; mounts on the camera gimbal |
| Philips WiZ smart bulb | 1 | The lamp's light (the head also has a seat for an LED + heatsink if you prefer a plain LED) |
| Jumper wires, servo extension cables | - | Signal wiring |
| Thick wire (18 AWG or so) | - | Servo power from the buck to the PCA9685 |
| USB data cable | 1 | ESP32 to laptop |

### Metal and hardware
| Part | Qty | Used for |
|---|---|---|
| 12.7 mm (½″) square aluminium tube, 1 mm wall | about 1.3 m | Arm rods (cuts below) |
| Extension spring, about 1.25 N/mm | 1 | Upper arm: boom-yoke lug to the bolt in the left turret wing |
| Extension spring, about 1.45 N/mm | 1 | Forearm: outer lug of the crank yoke to the bolt in the right turret wing |
| Long soft spring, about 0.33 N/mm, plus cord | 1 | Head tilt: hooks on the forearm-hub ear, the cord wraps the Ø22 mm drum on the head yoke |
| Rubber bands | a few | Extra help for the springs holding the arm up |
| Bolts and nuts | - | Hinge pivots, idler bolts and spring anchors |

**Tube cuts** (cut straight and deburr):
| Piece | Qty | Length |
|---|---|---|
| Post | 2 | 131.6 mm |
| Upper arm | 2 | 179.8 mm |
| Forearm | 2 | 171.0 mm |
| Push rod | 1 | 250.0 mm |

**Why springs?** The head is heavy (camera, iris and light). Without springs the forearm servo would need up to
27 kg·cm in some poses, far over what an MG996R can do. With the springs the worst case drops to about 9 kg·cm
(upper arm 24 → 2.5, forearm 27 → 9.3, head 8.7 → 7.1 kg·cm). Pick the nearest stock spring:
- Upper arm: free length about 25 mm hook to hook; works between 45 and 93 mm (pull 25–85 N)
- Forearm: free length about 26 mm; works between 45 and 114 mm (pull 28–129 N)
- Head: stretches 44–78 mm over normal moves (pull 14–25 N)

### Computer
A laptop (Mac or Windows) runs the web app, the AI model, gestures and voice. We used an M4 Pro Mac with 24 GB RAM;
a smaller AI model (qwen2.5:3b) runs on 8–16 GB.

## 2. How the arm works
The arm is a **parallelogram**. The upper-arm tubes and the push rod are the same length (280 mm between pivots)
and both cranks are 40 mm, so the forearm keeps its angle when the upper arm moves. One servo sets the height,
the other sets the forearm angle, and both sit low in the turret, so the arm carries less weight. The head-tilt
servo then tilts the head the opposite way to keep the light pointing where you want.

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
not a breadboard. All grounds must be joined.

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
Before fitting any servo horn, connect the electronics, start the app and set every servo to 90° from the
**Servo test** tab. The two shoulder servos are mirror-mounted, so they turn opposite ways (the app handles this).

**Base**
1. Put the base-turn MG996R in the upper base. Drop the upper base, flat face up, into the lower base lip.
2. Fit the arm mount on the base servo horn and push the two post tubes into it.

**Shoulder**
3. Slide the turret onto the post tubes.
4. Fit the upper-arm MG996R in the left tower and the forearm MG996R in the right tower.
5. Fit the boom yoke (turned 180°) on the left servo and the crank yoke on the right servo, with an idler spacer on each idler bolt.

**Arm**
6. Push the two upper-arm tubes into the boom yoke and fit the elbow block on top.
7. Fit the forearm hub on the elbow block's lug and push the two forearm tubes into it.
8. Put a rod end on each end of the push rod. Connect it from the crank pin to the forearm hub's lever pin.
9. Hook the upper-arm spring (boom-yoke lug → left turret wing bolt) and the forearm spring (crank-yoke outer lug → right turret wing bolt). Add rubber bands if the arm still sags.

**Head**
10. Push the head-tilt MG996R into the wrist housing from its open side and screw its tabs. Fit the wrist housing on top of the forearm tubes.
11. Put the idler spacer on the housing's idler bolt. Fit the head yoke: thick plate on the servo horn, thin plate over the spacer.
12. Fit the light (WiZ bulb, or LED + heatsink in the seat at the back of the head shell). Wires go out through the cable windows.
13. Slide the head shell's back sockets 50 mm onto the head yoke's two posts.
14. Hook the head spring on the forearm-hub ear and wrap its cord around the drum on the head yoke.

**Iris and camera**
15. Push the iris micro servo into its pocket under the rim; its horn pin goes in the iris ring tab.
16. Lay the 8 iris blades on the rim pins, drop the iris ring on (its pins into the blade slots) and screw the iris cover on (4 screws).
17. Put the camera-pan micro servo in the pocket on the side pad. Fit the camera pan bracket on its horn, then the camera-tilt servo, the tilt yoke and the camera.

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
| A servo hums or gets hot | It's pushing against a limit: move that level a few degrees away from 0° or 180° in Settings |
| `PCA9685 NOT FOUND` | Check SDA/SCL/VCC/GND wires (the firmware also tries SDA/SCL swapped) |
| Port busy when uploading | Stop the app first: `lsof -ti :5050 \| xargs kill -9` |
| ESP32 gets hot | Short circuit: check the board isn't shorted on the breadboard |
| Arm sags or drops | Springs too weak or hooked in the wrong place; add rubber bands |
