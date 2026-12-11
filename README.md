# Halo Jr. 💡

An open-source, 3D-printed robot desk lamp you control with your **voice** and **hand signs**.

Halo Jr. was built for people who can't easily get up, reach a switch or use a phone, such as
people with paralysis or limited mobility. Everything works hands-free: say "Hey GWM" or show a
hand sign to the camera.

It also runs a full AI model locally on the laptop (no cloud), so it isn't just a lamp: it's a personal desk
assistant you can talk to.

Programming for AI project, FAST NUCES Islamabad.

## What it does
- **Personal desk assistant:** a local AI model (Ollama) you talk to by voice; it answers out loud, controls the lamp, the light and your music, and is being extended to read and reply to emails and to flash a colour when an important notification arrives
- **Voice control:** wake word "Hey GWM", offline speech recognition (Whisper) and a local LLM (Ollama) that can move the lamp, change the light and talk back
- **Hand gestures:** palm = on, fist = off, point up/down = brighter/dimmer, three fingers = next colour, two fingers spread/pressed = iris open/closed, "I love you" = party mode, thumbs up/down = nod/shake
- **Face following:** a camera on a two-servo gimbal keeps your face in the middle
- **Moving arm:** a two-rod arm with 3 height levels; the head tilts to keep the light pointing the same way
- **Iris:** a small motorised iris in the head opens and closes ("Hey GWM, open the sunroof")
- **Smart light:** Philips WiZ bulb (on/off, brightness, 7 favourite colours, party mode)
- **Dance to music:** the bulb changes colour on every beat
- **Spotify by voice:** play, pause, skip, volume; the music fades when you talk to Halo
- **Web app:** controls and settings for everything, no re-uploading code to change anything
- **Works without a router:** the ESP32 makes its own Wi-Fi, or use a USB cable

## How it fits together
```
Webcam + mic -> Laptop (Python web app: AI, gestures, voice) -> USB or Wi-Fi -> ESP32 -> PCA9685 -> 7 servos
                                                     \-> Philips WiZ bulb (Wi-Fi)
```
The laptop does the thinking; the ESP32 only moves the servos.

## Build your own
- **Parts list, printing and wiring:** [BUILD.md](BUILD.md)
- **3D print files (STL):** [stl/](stl/): all 18 parts with quantities, infill and where each one goes
- **Software (web app + ESP32 firmware):** [halo_app/](halo_app/README.md)

Quick start:
```
cd halo_app
pip3 install -r requirements.txt
python3 server.py
```
Then open http://localhost:5050

## Repositories
- **[alibaig166/halo-jr](https://github.com/alibaig166/halo-jr)**: the full lamp: web app, ESP32 firmware, voice assistant, build guide and STL files (this repo)
- **[khubaibahmed-19/pai-project](https://github.com/khubaibahmed-19/pai-project)**: where it started: the hand-gesture and face-tracking experiments with MediaPipe

## Team
Ali(team lead) and Aasiya (hardware,electrical), Khubaib and Abdullah (software), Laiba (design and iris).

## License
MIT: free to use, change and build. See [LICENSE](LICENSE).

