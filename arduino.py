import serial, serial.tools.list_ports, time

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
