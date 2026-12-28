"""The Lab 2 order book, kept separate from the network code."""


class Book:
    def __init__(self):
        self.waiting = []        # waiting orders, in the order they came
        self.last_trade = None   # price of the latest trade
        self.next_trade = 1      # number for the next trade

    def best(self, side):
        pick = None
        for order in self.waiting:
            if order["side"] != side:
                continue
            if pick is None:
                pick = order
            elif side == "sell" and order["price"] < pick["price"]:
                pick = order
            elif side == "buy" and order["price"] > pick["price"]:
                pick = order
        return pick

    def match(self, new, out):
        other = "sell" if new["side"] == "buy" else "buy"
        while new["left"] > 0:
            top = self.best(other)
            if top is None:
                break
            if new["kind"] == "limit":
                if new["side"] == "buy" and top["price"] > new["price"]:
                    break
                if new["side"] == "sell" and top["price"] < new["price"]:
                    break
            size = min(new["left"], top["left"])
            new["left"] -= size
            top["left"] -= size
            self.last_trade = top["price"]
            for order in (new, top):
                out.append((order["owner"], {
                    "type": "fill", "order_id": order["id"], "trade_id": self.next_trade,
                    "side": order["side"], "price": top["price"], "qty": size,
                    "remaining": order["left"]}))
            self.next_trade += 1
            if top["left"] == 0:
                top["state"] = "filled"
                self.waiting.remove(top)
        if new["left"] == 0:
            new["state"] = "filled"
        elif new["kind"] == "limit":
            self.waiting.append(new)
        else:
            new["state"] = "cancelled"
            out.append((new["owner"], {
                "type": "cancelled", "order_id": new["id"],
                "remaining": new["left"], "reason": "market_unfilled"}))

    def levels(self, side):
        total = {}
        for order in self.waiting:
            if order["side"] == side:
                total[order["price"]] = total.get(order["price"], 0) + order["left"]
        prices = sorted(total, reverse=(side == "buy"))
        return [[price, total[price]] for price in prices[:5]]