import time, serial, serial.tools.list_ports, ctypes, os
import cv2, numpy as np
from PIL import ImageGrab
from enum import Enum
import random, time

# --- Arduino ---
def find_arduino_port():
    for port in serial.tools.list_ports.comports():
        desc = (port.description or "").lower()
        if "arduino" in desc or "micro" in desc or "leonardo" in desc:
            return port.device
    raise RuntimeError("Arduino не найден")

arduino_port = find_arduino_port()
ser = serial.Serial(arduino_port, 9600, timeout=1)
print(f"[INFO] Подключено к {arduino_port}")

def send_cmd(cmd):
    print(f"[SERIAL] → {cmd}")
    ser.write((cmd + "\n").encode())
    ser.flush()
    time.sleep(0.003)

# --- WinAPI курсор ---
class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]
def get_cursor_pos():
    pt = POINT()

    ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y

# --- Движение мыши через Arduino ---
def smooth_move_to(x2, y2, step_size=7, delay=0.003):
    x1, y1 = get_cursor_pos()
    dx = abs(x2 - x1)
    dy = abs(y2 - y1)
    sx = 1 if x1 < x2 else -1
    sy = 1 if y1 < y2 else -1
    err = dx - dy

    cx, cy = x1, y1
    acc_x = acc_y = 0
    while cx != x2 or cy != y2:
        e2 = 2 * err
        if e2 > -dy:
            err -= dy
            cx += sx
            acc_x += sx
        if e2 < dx:
            err += dx
            cy += sy
            acc_y += sy

        # каждые step_size шагов отправляем накопленное
        if abs(acc_x) >= step_size or abs(acc_y) >= step_size:
            print(f"[MOVE] dx={acc_x}, dy={acc_y}")
            send_cmd(f"MOVE {acc_x} {acc_y}")
            acc_x = acc_y = 0
            time.sleep(delay)

    # добиваем остаток
    if acc_x or acc_y:
        print(f"[MOVE] dx={acc_x}, dy={acc_y}")
        send_cmd(f"MOVE {acc_x} {acc_y}")


# --- Шаблоны ---
def screenshot_bgr():
    img = ImageGrab.grab()
    return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)

def template_visible(path, thr=0.8):
    tmpl = cv2.imread(path, cv2.IMREAD_COLOR)
    if tmpl is None: return False
    scr = screenshot_bgr()
    res = cv2.matchTemplate(scr, tmpl, cv2.TM_CCOEFF_NORMED)
    _, max_val, _, _ = cv2.minMaxLoc(res)
    print(f"[DEBUG] {os.path.basename(path)} score={max_val:.3f}")
    return max_val >= thr

def find_template_center(path, thr=0.8, timeout=3):
    tmpl = cv2.imread(path, cv2.IMREAD_COLOR)
    if tmpl is None: return None
    th, tw = tmpl.shape[:2]
    deadline = time.time() + timeout
    while time.time() < deadline:
        scr = screenshot_bgr()
        res = cv2.matchTemplate(scr, tmpl, cv2.TM_CCOEFF_NORMED)
        _, max_val, _, max_loc = cv2.minMaxLoc(res)
        if max_val >= thr:
            return max_loc[0]+tw//2, max_loc[1]+th//2, max_val
        time.sleep(0.15)
    return None

def any_visible(templates, thr=0.8):
    return any(template_visible(t, thr) for t in templates)

def click_from_templates(templates, thr=0.8, timeout=3, label=""):
    for tpl in templates:
        found = find_template_center(tpl, thr, timeout)
        if found:
            cx, cy, score = found
            print(f"[OK] {label} {os.path.basename(tpl)} → {cx},{cy}, score={score:.3f}")
            smooth_move_to(cx, cy)
            send_cmd("CLICK")
            return True
    return False

# --- FSM ---
class State(Enum):
    IDLE=0; DEAD=1; CONFIRM_COINS=2; CONFIRM_OK=3; RESPAWN=4; FIGHT=5

IMG_DIR = "../img"
DEATH_TEMPLATES = [
    os.path.join(IMG_DIR, "death_screen1.png"),
    os.path.join(IMG_DIR, "death_screen3.png"),
]
COINS_TEMPLATES = [
    os.path.join(IMG_DIR, "coins_button1.png"),
]
OK_TEMPLATES = [
    os.path.join(IMG_DIR, "ok_button.png"),
    os.path.join(IMG_DIR, "ok_button1.png"),
]


def wait_until(cond, timeout=5, poll=0.15, label=""):
    deadline=time.time()+timeout
    while time.time()<deadline:
        if cond(): return True
        time.sleep(poll)
    if label: print(f"[WAIT] Таймаут: {label}")
    return False

class Bot:
    def __init__(self): self.state=State.IDLE
    def update(self):
        print(f"[FSM] Состояние: {self.state.name}")
        if self.state==State.IDLE:
            if any_visible(DEATH_TEMPLATES): self.state=State.DEAD

        elif self.state==State.DEAD:
            if click_from_templates(COINS_TEMPLATES,label="COINS"):
                if wait_until(lambda:any_visible(OK_TEMPLATES),3,label="ok появится") \
                   and wait_until(lambda:not any_visible(COINS_TEMPLATES),3,label="coins исчезнет"):
                    self.state=State.CONFIRM_COINS

        elif self.state==State.CONFIRM_COINS:
            if wait_until(lambda:any_visible(OK_TEMPLATES),3,label="ok подтверждение"):
                self.state=State.CONFIRM_OK

        elif self.state==State.CONFIRM_OK:
            send_cmd("ENTER")
            if wait_until(lambda:not any_visible(OK_TEMPLATES),5,label="ok закроется") \
               and wait_until(lambda:not any_visible(DEATH_TEMPLATES),8,label="death исчезнет"):
                self.state=State.RESPAWN

        elif self.state==State.RESPAWN:
            print("[FSM] RESPAWN → бафы (фикс 10 сек)")
            time.sleep(10)
            send_cmd("F2")
            if wait_until(lambda:not any_visible(DEATH_TEMPLATES),8,label="death исчезнет после F2"):
                self.state=State.FIGHT

        elif self.state==State.FIGHT:
            time.sleep(3)
            send_cmd("Z")
            time.sleep(0.5)
            send_cmd("MOVE 0 -115")
            self.state=State.IDLE

def main():
    bot=Bot()
    while True:
        bot.update()
        time.sleep(0.2)

if __name__=="__main__":
    main()


#include <Keyboard.h>
#include <Mouse.h>

# void setup() {
#   Serial.begin(9600);
#   Keyboard.begin();
#   Mouse.begin();
# }
#
# void loop() {
#   if (Serial.available()) {
#     String cmd = Serial.readStringUntil('\n');
#     cmd.trim();
#
#     if (cmd == "ENTER") {
#       Keyboard.press(KEY_RETURN);
#       delay(80);
#       Keyboard.releaseAll();
#     }
#     else if (cmd == "F2") {
#       Keyboard.press(KEY_F2);
#       delay(80);
#       Keyboard.releaseAll();
#     }
#     else if (cmd == "Z") {
#       Keyboard.press('z');
#       delay(80);
#       Keyboard.releaseAll();
#     }
#     else if (cmd == "CLICK") {
#       Mouse.click(MOUSE_LEFT);
#     }
#     else if (cmd.startsWith("MOVE")) {
#       int space = cmd.indexOf(' ');
#       int space2 = cmd.indexOf(' ', space + 1);
#       if (space > 0 && space2 > space) {
#         int dx = cmd.substring(space + 1, space2).toInt();
#         int dy = cmd.substring(space2 + 1).toInt();
#         Mouse.move(dx, dy);
#       }
#     }
#   }
# }
