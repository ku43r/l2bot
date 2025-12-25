import os
import time

import cv2, numpy as np
from PIL import ImageGrab

from arduino import send_cmd
from mouse_control import smooth_move_to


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