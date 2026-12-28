from book import Book


def order(number, owner, side, price, qty):
    return {"id": number, "owner": owner, "side": side, "kind": "limit",
            "price": price, "left": qty, "state": "open"}


book = Book()
messages = []
book.match(order(1, "Alice", "sell", 10000, 10), messages)
book.match(order(2, "Bob", "buy", 10000, 4), messages)

for owner, message in messages:
    print(owner, message["side"], message["qty"], "at", message["price"], "left", message["remaining"])
print("Sellers:", book.levels("sell"))
print("Buyers:", book.levels("buy"))