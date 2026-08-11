import sys
from multiprocessing.managers import BaseManager


def enqueue_message(message: str) -> None:
    BaseManager.register("get_queue")
    manager = BaseManager(address=("127.0.0.1", 50017), authkey=b"queue")
    manager.connect()
    manager.get_queue().put(message)


if __name__ == "__main__":
    enqueue_message(" ".join(sys.argv[1:]))
