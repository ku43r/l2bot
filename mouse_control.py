import ctypes, time, random
from arduino import send_cmd

class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

def get_cursor_pos():
    pt = POINT()
    ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y

def random_mouse_wiggle():
    dx, dy = random.randint(-150,150), random.randint(-150,150)
    print(f"[WIGGLE] dx={dx}, dy={dy}")
    send_cmd(f"MOVE {dx} {dy}")

def smooth_move_to(x2, y2, step_size=7, delay=0.003, jitter=False):
    """Движение курсора по линии Брезенхэма с пакетами шагов"""
    x1, y1 = get_cursor_pos()
    dx, dy = abs(x2 - x1), abs(y2 - y1)
    sx, sy = (1 if x1 < x2 else -1), (1 if y1 < y2 else -1)
    err = dx - dy
    cx, cy = x1, y1
    acc_x = acc_y = 0

    while cx != x2 or cy != y2:
        e2 = 2 * err
        if e2 > -dy:
            err -= dy; cx += sx; acc_x += sx
        if e2 < dx:
            err += dx; cy += sy; acc_y += sy

        if abs(acc_x) >= step_size or abs(acc_y) >= step_size:
            if jitter:
                acc_x += random.choice([-1, 0, 1])
                acc_y += random.choice([-1, 0, 1])
            send_cmd(f"MOVE {acc_x} {acc_y}")
            acc_x = acc_y = 0
            time.sleep(delay)

    if acc_x or acc_y:
        send_cmd(f"MOVE {acc_x} {acc_y}")
