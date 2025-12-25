import time
from fsm import Bot


def main():
    bot=Bot()
    while True:
        bot.update()
        time.sleep(0.2)


if __name__=="__main__":
    main()
