#include <Keyboard.h>
#include <Mouse.h>

void setup() {
  Serial.begin(9600);
  Keyboard.begin();
  Mouse.begin();
}

void loop() {
  if (Serial.available()) {
    String cmd = Serial.readStringUntil('\n');
    cmd.trim();

    if (cmd == "ENTER") {
      Keyboard.press(KEY_RETURN);
      delay(80);
      Keyboard.releaseAll();
    }
    else if (cmd == "F2") {
      Keyboard.press(KEY_F2);
      delay(80);
      Keyboard.releaseAll();
    }
    else if (cmd == "Z") {
      Keyboard.press('z');
      delay(80);
      Keyboard.releaseAll();
    }
    else if (cmd == "CLICK") {
      Mouse.click(MOUSE_LEFT);
    }
    else if (cmd.startsWith("MOVE")) {
      int space = cmd.indexOf(' ');
      int space2 = cmd.indexOf(' ', space + 1);
      if (space > 0 && space2 > space) {
        int dx = cmd.substring(space + 1, space2).toInt();
        int dy = cmd.substring(space2 + 1).toInt();
        Mouse.move(dx, dy);
      }
    }
  }
}
