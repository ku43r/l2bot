import tkinter as tk
from PIL import ImageGrab, ImageTk
import json

coords = {}

def on_mouse_down(event):
    coords['x1'], coords['y1'] = event.x, event.y
    coords['rect'] = canvas.create_rectangle(event.x, event.y, event.x, event.y, outline="red")

def on_mouse_drag(event):
    canvas.coords(coords['rect'], coords['x1'], coords['y1'], event.x, event.y)

def on_mouse_up(event):
    coords['x2'], coords['y2'] = event.x, event.y
    x1, y1 = min(coords['x1'], coords['x2']), min(coords['y1'], coords['y2'])
    x2, y2 = max(coords['x1'], coords['x2']), max(coords['y1'], coords['y2'])
    roi = {"left": x1, "top": y1, "right": x2, "bottom": y2}
    print("ROI:", roi)
    with open("roi.json", "w") as f:
        json.dump(roi, f)
    root.destroy()

# --- делаем скриншот ---
img = ImageGrab.grab()
root = tk.Tk()
root.title("Выдели область окна игры")
tk_img = ImageTk.PhotoImage(img)
canvas = tk.Canvas(root, width=img.width, height=img.height)
canvas.pack()
canvas.create_image(0, 0, anchor="nw", image=tk_img)

canvas.bind("<ButtonPress-1>", on_mouse_down)
canvas.bind("<B1-Motion>", on_mouse_drag)
canvas.bind("<ButtonRelease-1>", on_mouse_up)

root.mainloop()
