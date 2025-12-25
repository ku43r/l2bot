import os
import time, random, serial, serial.tools.list_ports, ctypes
import cv2, numpy as np
from PIL import ImageGrab
from enum import Enum

# --- Автопоиск Arduino ---
def find_arduino_port():
    ports = serial.tools.list_ports.comports()
    for port in ports:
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
    time.sleep(0.01)

# --- WinAPI курсор ---
class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

def get_cursor_pos():
    pt = POINT()
    ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y

# --- Плавное движение к абсолютной цели ---
def smooth_move_to(x, y, steps=25, delay=0.01):
    cur_x, cur_y = get_cursor_pos()
    dx_total = x - cur_x
    dy_total = y - cur_y
    step_dx = dx_total / steps
    step_dy = dy_total / steps
    for i in range(steps):
        send_cmd(f"MOVE {int(step_dx)} {int(step_dy)}")
        time.sleep(delay)
    # финальная коррекция
    final_x, final_y = get_cursor_pos()
    dx_fix = x - final_x
    dy_fix = y - final_y
    if dx_fix or dy_fix:
        send_cmd(f"MOVE {dx_fix} {dy_fix}")

# --- Скриншоты и шаблоны ---
def screenshot_bgr():
    img = ImageGrab.grab()
    return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)

def template_visible(template_path, threshold=0.85):
    tmpl = cv2.imread(template_path, cv2.IMREAD_COLOR)
    scr = screenshot_bgr()
    res = cv2.matchTemplate(scr, tmpl, cv2.TM_CCOEFF_NORMED)
    _, max_val, _, _ = cv2.minMaxLoc(res)
    return max_val >= threshold

def find_template_center(template_path, threshold=0.85, timeout=5):
    tmpl = cv2.imread(template_path, cv2.IMREAD_COLOR)
    th, tw = tmpl.shape[:2]
    deadline = time.time() + timeout
    while time.time() < deadline:
        scr = screenshot_bgr()
        res = cv2.matchTemplate(scr, tmpl, cv2.TM_CCOEFF_NORMED)
        _, max_val, _, max_loc = cv2.minMaxLoc(res)
        if max_val >= threshold:
            cx, cy = max_loc[0] + tw // 2, max_loc[1] + th // 2
            return cx, cy, max_val
        time.sleep(0.2)
    return None

def click_template(template_path, threshold=0.85, timeout=5):
    found = find_template_center(template_path, threshold=threshold, timeout=timeout)
    if not found:
        print(f"[FAIL] Шаблон {template_path} не найден за {timeout}s")
        return False
    cx, cy, score = found
    print(f"[OK] Найден шаблон {template_path} → цель @ {cx},{cy}, score={score:.3f}")
    smooth_move_to(cx, cy, steps=30, delay=0.01)
    time.sleep(0.05)
    send_cmd("CLICK")
    return True



# --- FSM ---
class State(Enum):
    IDLE = 0
    DEAD = 1
    CONFIRM_COINS = 2
    CONFIRM_OK = 3
    RESPAWN = 4
    FIGHT = 5

TEMPLATES = {
    "death": "death_screen1.png",
    "coins": "coins_button1.png",
    "ok": "ok_button.png"
}

def wait_until(cond_fn, timeout=8, poll=0.3, label=None):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if cond_fn():
            return True
        time.sleep(poll)
    if label:
        print(f"[WAIT] Таймаут ожидания: {label} (timeout={timeout}s)")
    return False

class Bot:
    def __init__(self):
        self.state = State.IDLE

    def update(self):
        # IDLE → DEAD (проверка death-экрана)
        if self.state == State.IDLE:
            if template_visible(TEMPLATES["death"]):
                print("[FSM] Обнаружен экран смерти → DEAD")
                self.state = State.DEAD

        # DEAD: нажимаем «За Монеты L 100%», ждём подтверждение по шаблонам
        elif self.state == State.DEAD:
            print("[FSM] DEAD → кликаем 'За Монеты L 100%'")
            if click_template(TEMPLATES["coins"], threshold=0.88, timeout=5):
                # Ждём, что coins исчезнет ИЛИ появится окно OK
                ok_shown = wait_until(lambda: template_visible(TEMPLATES["ok"], threshold=0.85),
                                      timeout=5, poll=0.3, label="ok появится")
                coins_gone = wait_until(lambda: not template_visible(TEMPLATES["coins"], threshold=0.88),
                                        timeout=5, poll=0.3, label="coins исчезнет")
                if ok_shown or coins_gone:
                    print("[FSM] Подтверждение клика получено → CONFIRM_COINS")
                    self.state = State.CONFIRM_COINS
                else:
                    print("[WARN] Нет подтверждения клика (ok не появился, coins не исчез) — остаёмся в DEAD")

        # CONFIRM_COINS: небольшой делей, затем переходим к ENTER
        elif self.state == State.CONFIRM_COINS:
            print("[FSM] CONFIRM_COINS → небольшая задержка перед подтверждением")
            time.sleep(0.7)
            self.state = State.CONFIRM_OK

        # CONFIRM_OK: нажимаем ENTER, ждём исчезновения окна OK/экрана смерти
        elif self.state == State.CONFIRM_OK:
            print("[FSM] CONFIRM_OK → подтверждаем ENTER")
            send_cmd("ENTER")
            # Ждём закрытия диалога OK ИЛИ исчезновения death-экрана
            ok_closed = wait_until(lambda: not template_visible(TEMPLATES["ok"], threshold=0.85),
                                   timeout=6, poll=0.3, label="ok закроется")
            death_gone = wait_until(lambda: not template_visible(TEMPLATES["death"], threshold=0.85),
                                    timeout=10, poll=0.4, label="death исчезнет")
            if ok_closed or death_gone:
                print("[FSM] Подтверждение прошло → RESPAWN")
                self.state = State.RESPAWN
            else:
                print("[WARN] ENTER не дал результата — остаёмся в CONFIRM_OK")

        # RESPAWN: делей 10 сек, затем телепорт и проверка
        elif self.state == State.RESPAWN:
            print("[FSM] RESPAWN → задержка 10 сек перед телепортом")
            time.sleep(10.0)
            print("[FSM] RESPAWN → телепорт (F2)")
            send_cmd("F2")
            # Ждём, что death-экран не виден
            if wait_until(lambda: not template_visible(TEMPLATES["death"], threshold=0.85),
                          timeout=8, poll=0.4, label="death исчезнет после F2"):
                self.state = State.FIGHT
            else:
                print("[WARN] Death всё ещё виден после F2 — остаёмся в RESPAWN")

        # FIGHT: включаем автобой
        elif self.state == State.FIGHT:
            print("[FSM] FIGHT → включаем автобой (Z)")
            time.sleep(5.0)
            send_cmd("Z")
            time.sleep(1.0)
            send_cmd("MOVE 0 -135")
            time.sleep(0.2)
            self.state = State.IDLE

def main():
    print("[BOOT] FSM bot started")
    bot = Bot()
    while True:
        bot.update()
        time.sleep(0.5)

if __name__ == "__main__":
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
