"""Halo Jr. lamp logic: settings, pose <-> servo maths, moves, and the USB link to the ESP32."""
import json

from wiz import WizBulb
import math
import os
import re
import socket
import threading
import time

try:
    import serial
    import serial.tools.list_ports
except ImportError:          # the app still runs (simulator only) without pyserial
    serial = None

HERE = os.path.dirname(os.path.abspath(__file__))
SETTINGS_FILE = os.path.join(HERE, "settings.json")            # your saved settings (not in git)
DEFAULTS_FILE = os.path.join(HERE, "settings.default.json")    # defaults that come with updates
JOINTS = ["base", "upper", "pushrod", "head"]
SMALL = ["iris", "cam_pan", "cam_tilt"]
NCH = 16          # PCA9685 has 16 channels (0-15)


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def load_settings():
    """Defaults first, then your saved values on top, so a git pull never wipes your settings
    and new options from an update still show up."""
    with open(DEFAULTS_FILE) as f:
        s = json.load(f)
    if os.path.exists(SETTINGS_FILE):
        with open(SETTINGS_FILE) as f:
            mine = json.load(f)
        if mine.get("gestures_v") != s.get("gestures_v"):   # gesture meanings changed in an update
            mine.pop("gestures", None)
            mine["gestures_v"] = s.get("gestures_v")
        if isinstance(mine.get("levels"), list):            # only levels 1-3 are used now (keeps your tuned values)
            mine["levels"] = mine["levels"][:s.get("max_levels", 3)]
        sp = mine.get("speeds")
        if isinstance(sp, dict) and sp.get("iris") == 60:   # old default iris speed -> new fast default
            sp["iris"] = s["speeds"]["iris"]
        if mine.get("pinout") != s.get("pinout"):          # wiring changed in an update: take the new channel numbers
            mine.pop("channels", None)
            if isinstance(mine.get("small"), dict):
                mine["small"].pop("channels", None)
            mine["pinout"] = s.get("pinout")
        for k, v in mine.items():
            if isinstance(v, dict) and isinstance(s.get(k), dict):
                s[k] = {**s[k], **v}
            else:
                s[k] = v
    return s


_save_lock = threading.Lock()


def save_settings(s):
    with _save_lock:                                   # two clicks at once used to clash over the temp file
        tmp = "%s.%d.tmp" % (SETTINGS_FILE, threading.get_ident())
        with open(tmp, "w") as f:
            json.dump(s, f, indent=2)
        os.replace(tmp, SETTINGS_FILE)


class TcpLink:
    """The ESP32 over Wi-Fi (TCP port 3333). Looks like a serial port to the rest of the app."""
    def __init__(self, host, port=3333):
        self.sock = socket.create_connection((host, port), timeout=3)
        self.sock.settimeout(0.05)
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

    def read(self, n):
        try:
            data = self.sock.recv(n)
        except socket.timeout:
            return b""
        if data == b"":
            raise OSError("Wi-Fi connection closed")
        return data

    def write(self, data):
        self.sock.sendall(data)

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


class SerialLink:
    """USB serial connection to the ESP32. Without a port it runs as a simulator."""

    def __init__(self):
        self.ser = None
        self.port = ""
        self.lock = threading.Lock()
        self.log = []                 # last lines sent / received, shown in the app
        self.running = True
        self.want = ""                # the port the user picked: we keep coming back to it
        self.on_restart = None        # called after the ESP32 restarts or we reconnect (re-sends positions)
        self.last_ask = 0.0
        self.waiting_since = None     # first command the ESP32 hasn't answered yet
        self.heard = False            # has this connection ever answered?
        threading.Thread(target=self._reader, daemon=True).start()
        threading.Thread(target=self._watchdog, daemon=True).start()

    def _drop(self, s, why):
        """The link died by itself (cable, power dip, Wi-Fi): forget it, the watchdog reconnects."""
        with self.lock:
            if self.ser is not s:
                return
            self.ser, self.port = None, ""
        try:
            s.close()
        except Exception:
            pass
        self._note("! lost the connection to the ESP32 (%s). Reconnecting by itself..." % why)

    def _restarted(self):
        cb = self.on_restart
        if cb:
            time.sleep(0.3)
            try:
                cb()
            except Exception as e:
                self._note("resync error: %s" % e)

    def _watchdog(self):
        while self.running:
            time.sleep(1.5)
            port = self.want
            w = self.waiting_since
            if self.ser is not None and self.heard and w and time.time() - w > 4:
                self._drop(self.ser, "the ESP32 stopped answering (froze, probably a power dip). Restarting it")
                continue
            if not port or self.ser is not None:
                continue
            if not port.startswith("wifi://") and serial is not None:
                if port not in [p.device for p in serial.tools.list_ports.comports()]:
                    continue                      # not plugged back in yet
            try:
                self.connect(port)
            except Exception:
                self.want = port                  # keep trying
                continue
            self._note("reconnected to " + port)
            self._restarted()

    @staticmethod
    def ports(wifi_host="192.168.4.1"):
        out = [{"device": "wifi://%s" % wifi_host, "desc": "Wi-Fi (HaloJr)"}]
        if serial is None:
            return out
        for p in serial.tools.list_ports.comports():
            name = p.device
            if "Bluetooth" in name or "debug-console" in name or "wlan-debug" in name:
                continue
            if name.startswith("/dev/tty."):      # Mac lists every port twice; /dev/cu.* is the one to use
                continue
            out.append({"device": name, "desc": p.description or ""})
        return out

    def connect(self, port):
        self.disconnect()
        self.last_ask = time.time() + 5           # the boot message after our own reset is not a "restart"
        self.waiting_since, self.heard = None, False
        if serial is None:
            raise RuntimeError("pyserial is not installed (pip install pyserial)")
        if not port:
            raise RuntimeError("no port picked. Plug in the ESP32 and press the refresh button")
        if port.startswith("wifi://"):
            host = port[len("wifi://"):]
            try:
                s = TcpLink(host)
            except OSError as e:
                raise RuntimeError("can't reach the ESP32 at %s over Wi-Fi (%s). Is this laptop connected "
                                   "to the \"HaloJr\" Wi-Fi (password halojr123)?" % (host, e))
            with self.lock:
                self.ser, self.port = s, port
            self._note("connected over Wi-Fi to " + host)
            self._hello()
            self.want = port
            return
        s = serial.Serial()
        s.port, s.baudrate, s.timeout = port, 115200, 0.05
        s.write_timeout = 0.5         # if the ESP32 freezes, don't freeze the whole app with it
        s.dtr = False                 # keep GPIO0 high so the ESP32 never boots into "download mode"
        s.rts = False
        try:
            s.open()
        except (OSError, serial.SerialException) as e:
            # some USB chips (CP2102 on a Mac) refuse the DTR/RTS setting at open: open plainly instead
            if "Invalid argument" not in str(e) and getattr(e, "errno", None) != 22:
                raise
            s = serial.Serial(port, 115200, timeout=0.05, write_timeout=0.5)
        try:
            s.rts = True              # tap EN (reset) once so the firmware starts fresh...
            time.sleep(0.12)
            s.rts = False             # ...and let it run
        except OSError:               # some USB adapters can't do this; fine
            pass
        time.sleep(1.8)
        with self.lock:
            self.ser, self.port = s, port
        self._note("connected to " + port)
        self._hello()
        self.want = port

    def _hello(self):
        self.send("?")                # the firmware answers "HALO OK ..."
        for _ in range(15):
            time.sleep(0.1)
            after = self.log[max(i for i, l in enumerate(self.log) if l.endswith("> ?")):]
            if any("HALO" in l for l in after):
                self.firmware = next((l for l in after if "HALO" in l), "")
                return
        self._note("! The ESP32 is not answering. Upload firmware/HaloJr_firmware once, "
                   "close the Arduino IDE, then press EN on the ESP32 and Connect again.")

    def disconnect(self):
        self.want = ""                            # the user asked: stop reconnecting
        with self.lock:
            if self.ser is not None:
                try:
                    self.ser.close()
                except Exception:
                    pass
            self.ser, self.port = None, ""

    @property
    def connected(self):
        return self.ser is not None

    def send(self, line):
        self._note("> " + line)
        if line == "?":
            self.last_ask = max(self.last_ask, time.time())
        with self.lock:
            s = self.ser
            if s is None:
                return
            if self.waiting_since is None:
                self.waiting_since = time.time()
            try:
                s.write((line + "\n").encode())
                return
            except Exception as e:
                err = e
        self._drop(s, err)

    def _note(self, text):
        self.log.append(time.strftime("%H:%M:%S ") + text)
        del self.log[:-60]

    def _reader(self):
        buf = b""
        while self.running:
            s = self.ser
            if s is None:
                time.sleep(0.1)
                continue
            try:
                data = s.read(256)
            except Exception as e:
                self._drop(s, e)                  # cable out / power dip / Wi-Fi gone
                time.sleep(0.1)
                continue
            if not data:
                continue
            self.waiting_since = None
            self.heard = True
            buf += data
            while b"\n" in buf:
                raw, buf = buf.split(b"\n", 1)
                text = raw.decode(errors="replace").strip()
                if text and text != "OK":
                    self._note("< " + text)
                if "Brownout" in text or text.startswith("rst:"):
                    self._note("! The ESP32 restarted: its power dipped. Usually servos pulling too much "
                               "current. Give the servos their own supply (buck) and join the GNDs.")
                elif "HALO OK" in text and time.time() - self.last_ask > 3:
                    self._note("! The ESP32 restarted by itself. Sending all positions again.")
                    threading.Thread(target=self._restarted, daemon=True).start()


class Lamp:
    """Pose = lamp angles: yaw (base turn), lean (upper arm), fore (forearm), trim (beam up/down).
    Servo values are the real angles sent to each PCA9685 channel."""

    def __init__(self, link):
        self.link = link
        if hasattr(link, "on_restart"):
            link.on_restart = self.resync           # ESP32 restarted / reconnected: put every servo back
        self.s = load_settings()
        self.lock = threading.Lock()
        lv = self.s["levels"][min(self.s["start_level"], len(self.s["levels"])) - 1]
        self.target = {"yaw": 0.0, "lean": lv[0], "fore": lv[1], "trim": 0.0}
        start = self.servos_for(self.target)
        self.from_sv, self.to_sv = dict(start), dict(start)
        self.t0, self.dur = time.time(), {j: 0.0 for j in JOINTS}   # each servo has its own move time
        self.light_on = False
        self.brightness = self.s["light"]["brightness"]
        self.move_thread = None
        self.move_stop = threading.Event()
        self.status = "ready"
        self.sent_once = False
        self.wiz = WizBulb()
        self.small = dict(self.s["small"]["start"])

    # ---------- maths ----------
    def _inv(self, joint, a):
        return 180 - a if self.s["invert"][joint] else a

    def servos_for(self, p):
        s = self.s
        base = s["offsets"]["base"] + p["yaw"]
        upper = p["lean"] + s["offsets"]["upper"]
        push = p["fore"] + s["offsets"]["pushrod"]
        head = s["head"]["center"] + p["trim"]
        if s["head"]["gimbal"]:
            head -= p["fore"] - s["head"]["fore_at_level1"]
        raw = {"base": base, "upper": upper, "pushrod": push, "head": head}
        return {j: round(self._inv(j, clamp(raw[j], 0, 180)), 1) for j in JOINTS}

    def pose_for(self, sv):
        s = self.s
        base, upper, push, head = (self._inv(j, sv[j]) for j in JOINTS)
        fore = push - s["offsets"]["pushrod"]
        trim = head - s["head"]["center"]
        if s["head"]["gimbal"]:
            trim += fore - s["head"]["fore_at_level1"]
        # beam direction for the 3D view: 90 = straight ahead
        aim = 90 + (head - s["head"]["center"]) + (fore - s["head"]["fore_at_level1"])
        return {"yaw": base - s["offsets"]["base"], "lean": upper - s["offsets"]["upper"],
                "fore": fore, "trim": trim, "aim": aim}

    def check(self, p):
        """Return an error string if the pose would jam the arm, else None."""
        L = self.s["limits"]
        elbow = p["fore"] - p["lean"]
        if not L["lean"][0] <= p["lean"] <= L["lean"][1]:
            return "upper arm out of range (%d)" % p["lean"]
        if not L["fore"][0] <= p["fore"] <= L["fore"][1]:
            return "forearm out of range (%d)" % p["fore"]
        if not L["elbow"][0] <= elbow <= L["elbow"][1]:
            return "elbow would be %d deg (must be %d..%d, the arm would jam)" % (elbow, *L["elbow"])
        return None

    def legal(self, p):
        L = self.s["limits"]
        p = dict(p)
        p["yaw"] = clamp(p["yaw"], *L["yaw"])
        p["lean"] = clamp(p["lean"], *L["lean"])
        p["fore"] = clamp(p["fore"], max(L["fore"][0], p["lean"] + L["elbow"][0]), min(L["fore"][1], p["lean"] + L["elbow"][1]))
        p["trim"] = clamp(p["trim"], *L["trim"])
        return p

    # ---------- current state (interpolated like the ESP32 does) ----------
    def current_servos(self):
        with self.lock:
            out = {}
            for j in JOINTS:
                if self.dur[j] <= 0:
                    out[j] = self.to_sv[j]
                    continue
                u = clamp((time.time() - self.t0) / self.dur[j], 0, 1)
                k = 0.5 - 0.5 * math.cos(math.pi * u)
                out[j] = self.from_sv[j] + (self.to_sv[j] - self.from_sv[j]) * k
            return out

    def moving(self):
        return time.time() - self.t0 < max(self.dur.values())

    # ---------- commands ----------
    def speed_of(self, name):
        """deg/s for one servo (camera = both camera servos)."""
        return max(1, self.s.get("speeds", {}).get(name, self.s["speed"]))

    def _send_targets(self, sv, ms_by_joint, joints=None):
        """Send only the servos in `joints` (others keep doing what they were doing)."""
        ch = self.s["channels"]
        joints = list(JOINTS) if joints is None else list(joints)
        if not self.sent_once:
            p = self.s["pulse"]
            self.link.send("C %d %d" % (p["min"], p["max"]))
            if not self.link.connected:
                ms_by_joint = {j: 0 for j in JOINTS}
            joints = list(JOINTS)                     # very first command: tell the ESP32 about every servo
            self.sent_once = self.link.connected
        groups = {}                                   # servos with the same move time go in one command
        for j in joints:
            groups.setdefault(int(ms_by_joint[j]), []).append(j)
        for ms, js in groups.items():
            vals = [-1] * NCH
            for j in js:
                vals[ch[j]] = sv[j]
            self.link.send("T %d %s" % (ms, " ".join("%.1f" % v if v >= 0 else "-1" for v in vals)))

    def go_servos(self, sv, ms=None):
        now = time.time()
        now_sv = self.current_servos()
        if ms is None:
            # only servos whose target changed get a command; each uses its own speed from Settings
            changed = [j for j in JOINTS if abs(sv[j] - self.to_sv[j]) >= 0.05]
            if not self.sent_once:
                changed = list(JOINTS)
            ms_j = {}
            for j in JOINTS:
                if j in changed:
                    d = abs(sv[j] - now_sv[j])
                    ms_j[j] = 0 if d < 0.05 else max(self.s["min_move_ms"], d / self.speed_of(j) * 1000)
                else:                                   # untouched: let it finish its current move
                    ms_j[j] = max(0.0, self.dur[j] - (now - self.t0)) * 1000
            # upper arm and push rod must finish together, or the elbow can jam in the middle of a move
            if "upper" in changed or "pushrod" in changed:
                pair = max(ms_j["upper"], ms_j["pushrod"])
                ms_j["upper"] = ms_j["pushrod"] = pair
                for j in ("upper", "pushrod"):
                    if j not in changed:
                        changed.append(j)
        else:
            changed = list(JOINTS)
            ms_j = {j: ms for j in JOINTS}
        with self.lock:
            self.from_sv, self.to_sv = now_sv, dict(sv)
            self.t0, self.dur = now, {j: ms_j[j] / 1000.0 for j in JOINTS}
        if changed:
            self._send_targets(sv, ms_j, changed)
        return max([ms_j[j] for j in changed] or [0])

    def go(self, pose, ms=None):
        p = self.legal({**self.target, **pose})
        self.target = p
        return self.go_servos(self.servos_for(p), ms)

    def set_servo(self, joint, value):
        sv = dict(self.to_sv)
        sv[joint] = clamp(float(value), 0, 180)
        p = self.pose_for(sv)
        if joint in ("upper", "pushrod"):
            err = self.check(p)
            if err:
                return "Refused: " + err
        self.target = {k: p[k] for k in ("yaw", "lean", "fore", "trim")}
        self.go_servos(sv)
        return None

    def set_small(self, name, value, ms=None):
        """Iris and camera servos: moved on their own, no arm maths."""
        v = clamp(float(value), 0, 180)
        if ms is None:
            d = abs(v - self.small[name])
            ms = d / self.speed_of("iris" if name == "iris" else "camera") * 1000
        self.small[name] = v
        vals = [-1] * NCH
        vals[self.s["small"]["channels"][name]] = v
        self.link.send("T %d %s" % (ms, " ".join("%.1f" % x if x >= 0 else "-1" for x in vals)))

    def iris(self, open_):
        self.set_small("iris", self.s["small"]["iris_open" if open_ else "iris_closed"])

    def level(self, n):
        lean, fore = self.s["levels"][n - 1]
        self.stop_move()
        self.go({"lean": lean, "fore": fore})

    def wiz_via_esp(self):
        """Send bulb commands down the USB cable to the ESP32, which passes them to the bulb on its own Wi-Fi."""
        w = self.s.get("wiz", {})
        route = w.get("route", "auto")
        if route == "esp":
            return True
        if route == "direct":
            return False
        return self.link.connected and w.get("ip", "").startswith("192.168.4.")

    def _wiz_relay(self):
        ip = self.s.get("wiz", {}).get("ip", "")
        return lambda msg: self.link.send("W %s %s" % (ip, json.dumps(msg, separators=(",", ":"))))

    def find_wiz_via_esp(self, wait=2.6):
        """Ask the ESP32 which WiZ bulbs are on its Wi-Fi. Returns [{'ip':...}]."""
        if not self.link.connected:
            raise RuntimeError("Connect the ESP32 first (USB or Wi-Fi).")
        self.link.send("F")
        t0 = time.time()
        while time.time() - t0 < wait:
            time.sleep(0.2)
            tail = self.link.log[-25:]
            idx = max((i for i, l in enumerate(tail) if l.endswith("> F")), default=None)
            if idx is not None and any("OK found" in l for l in tail[idx:]):
                break
        tail = self.link.log[-25:]
        idx = max((i for i, l in enumerate(tail) if l.endswith("> F")), default=0)
        ips = []
        for l in tail[idx:]:
            m = re.search(r"< WIZ (\d+\.\d+\.\d+\.\d+)", l)
            if m and m.group(1) not in ips:
                ips.append(m.group(1))
        if not any("OK found" in l or "WIZ" in l for l in tail[idx:]):
            raise RuntimeError("The ESP32 didn't answer. Upload the latest firmware (v4) to it.")
        return [{"ip": ip, "mac": ""} for ip in ips]

    def esp_wifi(self, name, password):
        """Rename the ESP32's own Wi-Fi (saved on the ESP32)."""
        if not self.link.connected:
            raise RuntimeError("Connect the ESP32 first.")
        name = name.strip()
        if not name or len(name) > 32 or "|" in name or (password and len(password) < 8):
            raise RuntimeError("Name 1-32 characters; password 8 or more characters (or empty for an open network).")
        self.link.send("N %s|%s" % (name, password))

    # ---------- light extras (gestures: palm on, fist off, point up/down brighter/dimmer,
    #            peace sign = next of your 7 colours, "I love you" = party) ----------
    def brighter(self):
        """20% brighter each time, up to full."""
        self.party(False)
        b = min(255, self.brightness + 51) if self.light_on else max(51, self.brightness)
        self.light(on=True, brightness=b)

    def dimmer(self):
        """20% dimmer each time, down to 10%."""
        self.party(False)
        self.light(on=True, brightness=max(26, self.brightness - 51))

    def next_color(self):
        """Next of the 7 colours picked in the app (Control tab -> WiZ bulb -> My colours)."""
        self.party(False)
        w = self.s.setdefault("wiz", {})
        pal = w.get("palette") or ["#ffb060"]
        cur = w.get("color", "").lower() if w.get("mode") == "color" else ""
        i = next((k for k, c in enumerate(pal) if c.lower() == cur), -1)
        w["mode"], w["color"] = "color", pal[(i + 1) % len(pal)]
        self.light(on=True)
        save_settings(self.s)                 # remember the colour for next time

    # ---------- dance: colours jump on every beat of the music ----------
    # The web page listens to the room with the microphone, finds the bass kicks and calls beat().
    def dance(self, on=None):
        on = (not getattr(self, "dance_on", False)) if on is None else bool(on)
        if on == getattr(self, "dance_on", False):
            return on
        w = self.s.setdefault("wiz", {})
        if on:
            self._party_on = False
            self._dance_old = (w.get("mode", "temp"), w.get("temp", 2700), w.get("color", "#ffb060"))
            self._dance_hue, self._dance_last = 0.0, 0.0
            self.dance_on = True
            self.light(on=True)
        else:
            self.dance_on = False
            if getattr(self, "_dance_old", None):
                w["mode"], w["temp"], w["color"] = self._dance_old   # back to the colour from before
            self.wiz.last_colour = None
            if self.light_on:
                self.light()
        return on

    def beat(self, level=1.0):
        """One beat: jump to a new colour, brighter for a harder hit. Returns what happened (shown in the app)."""
        if not getattr(self, "dance_on", False):
            return "dance mode is off"
        if not self.light_on:
            return "the light is off (show your palm or press Light on)"
        now = time.time()
        if now - self._dance_last < 0.25:                        # WiZ bulbs choke on more than ~4 changes a second
            return "ok"
        self._dance_last = now
        import colorsys
        self._dance_hue = (self._dance_hue + 0.38) % 1          # big jump round the colour wheel each beat
        r, g, b = colorsys.hsv_to_rgb(self._dance_hue, 1, 1)
        dim = int(45 + 55 * max(0.0, min(1.0, level)))           # 45..100 %
        w = self.s.get("wiz", {})
        ip = w.get("ip", "")
        if not ip:
            return "no bulb IP set (Control > Philips WiZ bulb)"
        msg = {"method": "setPilot", "params": {"state": True, "r": int(r * 255), "g": int(g * 255),
                                                 "b": int(b * 255), "dimming": dim}}
        self.wiz.ip = ip
        self.wiz.last_colour = None
        if self.wiz_via_esp():
            self.link.send("W %s %s" % (ip, json.dumps(msg, separators=(",", ":"))))
            how = "through the ESP32"
        else:
            threading.Thread(target=self._beat_send, args=(ip, msg), daemon=True).start()
            how = "over Wi-Fi"
        return "beat -> colour sent to %s %s%s" % (ip, how, (" (last error: %s)" % self.wiz.error) if self.wiz.error else "")

    def _beat_send(self, ip, msg):
        import socket
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.sendto(json.dumps(msg).encode(), (ip, 38899))   # one packet: a lost beat doesn't matter
            s.close()
            self.wiz.error = ""
        except OSError as e:
            self.wiz.error = str(e)

    def party(self, on=None):
        """Colours slowly cycle through the rainbow until it's switched off (or another light gesture)."""
        running = getattr(self, "_party_on", False)
        on = (not running) if on is None else on
        self._party_on = on
        if on and getattr(self, "dance_on", False):
            self.dance(False)
        if not on or running:
            return
        def run():
            import colorsys
            h = 0.0
            w = self.s.setdefault("wiz", {})
            old = (w.get("mode", "temp"), w.get("temp", 2700), w.get("color", "#ffb060"))
            self.light(on=True)
            while self._party_on and self.light_on:
                r, g, b = colorsys.hsv_to_rgb(h, 1, 1)
                w["mode"], w["color"] = "color", "#%02x%02x%02x" % (int(r * 255), int(g * 255), int(b * 255))
                self.light()
                h = (h + 1 / 12) % 1
                time.sleep(1.5)
            w["mode"], w["temp"], w["color"] = old              # back to the colour from before the party
            self._party_on = False
            if self.light_on:
                self.light()
        threading.Thread(target=run, daemon=True).start()

    def light(self, on=None, brightness=None):
        if on is not None:
            self.light_on = bool(on)
        if brightness is not None:
            self.brightness = int(clamp(brightness, 0, 255))
        self.link.send("L %d" % (self.brightness if self.light_on else 0))
        # the Philips WiZ bulb follows the same on/off and brightness
        w = self.s.get("wiz", {})
        self.wiz.ip = w.get("ip", "")
        self.wiz.relay = self._wiz_relay() if self.wiz_via_esp() else None
        self.wiz.apply(self.light_on, self.brightness, w.get("mode", "temp"), w.get("temp", 2700), w.get("color", "#ffb060"))

    def release(self):
        self.stop_move()
        self.link.send("X")
        self.sent_once = False

    def resync(self):
        """Re-send pulse range and where every servo should be (after connecting or changing settings)."""
        self.sent_once = False
        self.go_servos(self.servos_for(self.target), self.s["min_move_ms"])
        for name in SMALL:
            self.set_small(name, self.small[name])
        self.light()

    # ---------- moves ----------
    def moves(self):
        return ["wake", "sleep", "nod", "shake", "look", "stretch"]

    def _keys(self, name):
        t = dict(self.target)
        lv = self.s["levels"]
        if name == "wake":
            return [({"lean": lv[0][0], "fore": lv[0][1], "trim": -20}, 1500), ({"lean": lv[2][0], "fore": lv[2][1], "trim": 15}, 2500),
                    ({"trim": 0}, 900), ({"yaw": -35}, 1400), ({"yaw": 25}, 1800), ({"yaw": 0}, 1200)]
        if name == "sleep":
            return [({"yaw": 0, "lean": lv[0][0], "fore": lv[0][1], "trim": 0}, 3000), ({"trim": -35}, 1800)]
        if name == "nod":
            return [({"trim": t["trim"] + 15}, 350), ({"trim": t["trim"] - 10}, 350)] * 3 + [({"trim": t["trim"]}, 400)]
        if name == "shake":
            return [({"yaw": t["yaw"] - 18}, 350), ({"yaw": t["yaw"] + 18}, 450)] * 3 + [({"yaw": t["yaw"]}, 400)]
        if name == "look":
            return [({"trim": t["trim"] + 10, "yaw": -50}, 2000), ({"yaw": 50}, 3500), ({"yaw": t["yaw"], "trim": t["trim"]}, 2000)]
        if name == "stretch":
            return [({"lean": lv[-1][0], "fore": lv[-1][1], "trim": 25}, 2500), ({"trim": -10}, 1200), ({"trim": 0}, 900)]
        return []

    def run_move(self, name):
        self.stop_move()
        keys = self._keys(name)
        if name == "wake":
            self.light(on=True)
        stop = self.move_stop = threading.Event()

        def worker():
            self.status = name
            for pose, ms in keys:
                if stop.is_set():
                    return
                self.go(pose, ms)
                if stop.wait(ms / 1000.0):
                    return
            if name == "sleep":
                self.light(on=False)
            self.status = "ready"

        self.move_thread = threading.Thread(target=worker, daemon=True)
        self.move_thread.start()

    def stop_move(self):
        self.move_stop.set()
        self.status = "ready"

    def moving_by_move(self):
        return self.move_thread is not None and self.move_thread.is_alive() and not self.move_stop.is_set()

    # ---------- state for the web page ----------
    def state(self):
        sv = self.current_servos()
        return {"servos": {j: round(sv[j], 1) for j in JOINTS}, "target_servos": self.to_sv,
                "pose": {k: round(v, 1) for k, v in self.pose_for(sv).items()},
                "target": {k: round(v, 1) for k, v in self.target.items()},
                "small": {k: round(v, 1) for k, v in self.small.items()},
                "moving": self.moving(), "status": self.status,
                "light": {"on": self.light_on, "brightness": self.brightness},
                "dance": getattr(self, "dance_on", False)}
