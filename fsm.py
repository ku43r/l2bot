import time, random, os
from enum import Enum
from vision import any_visible, click_from_templates
from arduino import send_cmd
from mouse_control import smooth_move_to

# --- FSM States ---
class State(Enum):
    IDLE = 0
    DEAD = 1
    CONFIRM_COINS = 2
    CONFIRM_OK = 3
    RESPAWN = 4
    FIGHT = 5

IMG_DIR = "IMG"

DEATH_TEMPLATES = [os.path.join(IMG_DIR, "death_screen1.png")]
COINS_TEMPLATES = [os.path.join(IMG_DIR, "coins_button1.png")]
OK_TEMPLATES    = [os.path.join(IMG_DIR, "ok_button.png")]

# --- Helpers ---
def wait_until(cond_fn, timeout=5, poll=0.1, label=""):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if cond_fn():
            return True
        time.sleep(poll)
    if label:
        print(f"[WAIT] Таймаут: {label}")
    return False

def random_mouse_wiggle():
    dx, dy = random.randint(-150,150), random.randint(-150,150)
    print(f"[WIGGLE] dx={dx}, dy={dy}")
    send_cmd(f"MOVE {dx} {dy}")

def safe_transition(cond_fn, timeout, fail_state, label=""):
    if wait_until(cond_fn, timeout=timeout, poll=0.1, label=label):
        return True
    else:
        print(f"[SAFE] '{label}' не выполнено → возврат в {fail_state.name}")
        random_mouse_wiggle()
        return False

# --- FSM Bot ---
class Bot:
    def __init__(self):
        self.state = State.IDLE

    def reset(self):
        print("[FSM] Сброс в IDLE")
        self.state = State.IDLE

    def update(self):
        print(f"[FSM] Состояние: {self.state.name}")

        if self.state == State.IDLE:
            if any_visible(DEATH_TEMPLATES):
                print("[FSM] Обнаружен экран смерти → DEAD")
                self.state = State.DEAD

        elif self.state == State.DEAD:
            print("[FSM] DEAD → кликаем 'За Монеты'")
            if click_from_templates(COINS_TEMPLATES, label="COINS"):
                ok_ready = safe_transition(lambda:any_visible(OK_TEMPLATES,0.6) or
                                                     not any_visible(COINS_TEMPLATES,0.8),
                                           timeout=5, fail_state=State.IDLE,
                                           label="OK или исчезновение COINS")
                if ok_ready:
                    self.state = State.CONFIRM_COINS
                else:
                    self.reset()

        elif self.state == State.CONFIRM_COINS:
            print("[FSM] CONFIRM_COINS → проверка OK")
            if safe_transition(lambda:any_visible(OK_TEMPLATES,0.6) or
                                         not any_visible(COINS_TEMPLATES,0.8),
                               timeout=5, fail_state=State.IDLE,
                               label="OK подтверждение"):
                self.state = State.CONFIRM_OK
            else:
                self.reset()

        elif self.state == State.CONFIRM_OK:
            print("[FSM] CONFIRM_OK → ENTER")
            send_cmd("ENTER")

            ok_closed = safe_transition(lambda:not any_visible(OK_TEMPLATES,0.6),
                                        timeout=4, fail_state=State.IDLE,
                                        label="OK закроется")
            death_gone = safe_transition(lambda:not any_visible(DEATH_TEMPLATES,0.8),
                                         timeout=6, fail_state=State.IDLE,
                                         label="Death исчезнет")

            if ok_closed or death_gone:
                self.state = State.RESPAWN
            else:
                self.reset()

        elif self.state == State.RESPAWN:
            print("[FSM] RESPAWN → бафы (10 сек)")
            time.sleep(10)
            send_cmd("F2")
            if safe_transition(lambda:not any_visible(DEATH_TEMPLATES,0.8),
                               timeout=8, fail_state=State.IDLE,
                               label="Death исчезнет после F2"):
                self.state = State.FIGHT
            else:
                self.reset()

        elif self.state == State.FIGHT:
            print("[FSM] FIGHT → автобой (Z)")
            time.sleep(4)
            send_cmd("Z")
            time.sleep(0.5)
            send_cmd("MOVE 0 -115")
            self.state = State.IDLE
