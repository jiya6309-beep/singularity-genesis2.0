"""Starts our exchange, connects two people, and prints what they receive."""
import json
import socket
import subprocess
import sys
import time

server = subprocess.Popen([sys.executable, "main.py", "--port", "9000"])
time.sleep(1)


class Person:
    def __init__(self, name):
        self.name = name
        self.line = socket.create_connection(("127.0.0.1", 9000))
        self.inbox = self.line.makefile("r")

    def send(self, **message):
        print("\n" + self.name, "sends", message)
        self.line.sendall(json.dumps(message).encode() + b"\n")

    def read(self):
        while True:
            message = json.loads(self.inbox.readline())
            print("  ", self.name, "gets", message)
            if message["type"] == "book_update":
                return


try:
    alice = Person("Alice")
    alice.send(type="reset")
    alice.read()
    bob = Person("Bob")
    bob.send(type="reset")
    bob.read()
    alice.read()

    alice.send(type="new_order", client_id="a1", side="sell", price=10000, qty=10)
    alice.read()
    bob.read()
    bob.send(type="new_order", client_id="b1", side="buy", price=10000, qty=10)
    bob.read()
    alice.read()

    alice.send(type="new_order", client_id="a2", side="sell", price=10100, qty=5)
    alice.read()
    bob.read()
    bob.send(type="cancel", order_id=3)
    bob.read()
    alice.read()
    alice.send(type="cancel", order_id=3)
    alice.read()
    bob.read()
    alice.send(type="cancel", order_id=3)
    alice.read()
    bob.read()
    
finally:
    server.terminate()