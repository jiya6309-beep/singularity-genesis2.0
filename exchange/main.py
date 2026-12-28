
"""
Our exchange: the Lab 2 order book, talking over a network connection.

    python exchange/main.py --port 9000

The network part (main and send) is based on the organisers' Starter Pack.
"""

import argparse
import json
import selectors
import socket

from book import Book

MAX_LINE_BYTES = 4096


def is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


class Engine:
    def __init__(self):
        self.tick = 1
        self.next_id = 1
        self.clear()

    def clear(self):
        self.seq = 0
        self.book = Book()      # empty notebook
        self.orders = {}        # every accepted order, by order_id
        self.seen = set()       # every (connection, client_id) used so far

    def book_update(self):
        return {
            "type": "book_update",
            "seq": self.seq,
            "bids": self.book.levels("buy"),
            "asks": self.book.levels("sell"),
            "last_trade": self.book.last_trade
        }

    # ---------- the messages ----------

    def new_order(self, sender, message, out):
        client_id = message["client_id"]
        kind = message.get("order_type", "limit")
        side, qty, price = message.get("side"), message.get("qty"), message.get("price")

        reason = None
        if side not in ("buy", "sell"):
            reason = "bad_side"
        elif not is_int(qty) or qty < 1:
            reason = "bad_qty"
        elif kind == "limit" and (not is_int(price) or price <= 0):
            reason = "bad_price"
        elif kind == "limit" and price % self.tick != 0:
            reason = "off_tick"
        elif (sender, client_id) in self.seen:
            reason = "duplicate_client_id"
        self.seen.add((sender, client_id))

        if reason:
            out.append((sender, {"type": "ack", "for": "new_order", "client_id": client_id,
                                 "status": "rejected", "reason": reason}))
            return

        order = {
            "id": self.next_id,
            "owner": sender,
            "side": side,
            "kind": kind,
            "price": price,
            "left": qty,
            "state": "open"
        }
        self.next_id += 1
        self.orders[order["id"]] = order

        out.append((sender, {
            "type": "ack",
            "for": "new_order",
            "client_id": client_id,
            "order_id": order["id"],
            "status": "accepted"
        }))

        self.book.match(order, out)

    def cancel(self, sender, order_id, out):
        order = self.orders.get(order_id)
        reason = None

        if order is None:
            reason = "unknown_order"
        elif order["state"] == "filled":
            reason = "already_filled"
        elif order["state"] == "cancelled":
            reason = "already_cancelled"
        elif order["owner"] != sender:
            reason = "not_owner"

        answer = {
            "type": "ack",
            "for": "cancel",
            "order_id": order_id
        }

        if reason:
            answer.update(status="rejected", reason=reason)
        else:
            order["state"] = "cancelled"
            self.book.waiting.remove(order)
            answer.update(status="cancelled", remaining=order["left"])

        out.append((sender, answer))

    def handle(self, sender, line):
        """Returns the answers as (connection, message) pairs, in order."""
        out = []

        try:
            message = json.loads(line.decode("utf-8")) if len(line) < MAX_LINE_BYTES else None
        except (ValueError, RecursionError):
            message = None

        if not isinstance(message, dict):
            message = {}

        kind = message.get("type")
        client_id = message.get("client_id")

        if (kind == "reset"
                and is_int(message.get("tick", 1))
                and message.get("tick", 1) in (1, 5, 10)):
            self.tick = message.get("tick", self.tick)
            self.clear()
            return out

        self.seq += 1

        if (kind == "new_order"
                and isinstance(client_id, str)
                and 1 <= len(client_id) <= 32
                and message.get("order_type", "limit") in ("limit", "market")):
            self.new_order(sender, message, out)

        elif kind == "cancel" and is_int(message.get("order_id")):
            self.cancel(sender, message["order_id"], out)

        else:
            out.append((sender, {"type": "error", "reason": "malformed"}))

        return out


def send(connection, message):
    try:
        connection.sendall(
            json.dumps(message, separators=(",", ":")).encode() + b"\n"
        )
    except OSError:
        pass  # the client has gone


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    port = parser.parse_args().port

    engine = Engine()
    buffers = {}

    listener = socket.create_server(("127.0.0.1", port))
    selector = selectors.DefaultSelector()
    selector.register(listener, selectors.EVENT_READ)

    while True:
        for key, _ in selector.select(timeout=1):
            if key.fileobj is listener:
                connection, _ = listener.accept()
                connection.setsockopt(
                    socket.IPPROTO_TCP,
                    socket.TCP_NODELAY,
                    1
                )
                buffers[connection] = b""
                selector.register(connection, selectors.EVENT_READ)
                continue

            connection = key.fileobj

            try:
                data = connection.recv(65536)
            except OSError:
                data = b""

            if not data:
                selector.unregister(connection)
                del buffers[connection]
                connection.close()
                continue

            *lines, buffers[connection] = (
                buffers[connection] + data
            ).split(b"\n")

            for line in lines:
                for receiver, message in engine.handle(connection, line):
                    send(receiver, message)

                update = engine.book_update()

                for client in buffers:
                    send(client, update)


if __name__ == "__main__":
    main()
