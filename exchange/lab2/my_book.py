book = []          # the notebook, empty at the start
seen = set()       # every ID used so far

def best(side):    # who is first in line?
    pick = None
    for order in book:
        if order["side"] != side:
            continue                 # wrong list, skip
        if pick is None:
            pick = order             # first person we see
        elif side == "S" and order["price"] < pick["price"]:
            pick = order             # found a cheaper seller
        elif side == "B" and order["price"] > pick["price"]:
            pick = order             # found a higher buyer
    return pick

def new_order(kind, order_id, side, price, qty):
    if order_id in seen:
        print("REJECT", order_id)
        return
    seen.add(order_id)
    other = "S" if side == "B" else "B"      # a buyer looks at sellers


    while qty > 0:
        top = best(other)                    # who is first in line?
        if top is None:
            break                            # nobody there
        if kind == "L" and side == "B" and top["price"] > price:
            break                            # too expensive for this buyer
        if kind == "L" and side == "S" and top["price"] < price:
            break                            # too low for this seller

        size = min(qty, top["qty"])          # trade the smaller amount
        print("FILL", order_id, top["id"], top["price"], size)
        qty -= size
        top["qty"] -= size
        if top["qty"] == 0:
            book.remove(top)                 # finished, goes home

    if qty > 0 and kind == "L":
        book.append({"id": order_id, "side": side, "price": price, "qty": qty})
        print("REST", order_id, price, qty)  # waits
    elif qty > 0:
        print("EXPIRE", order_id, qty)       # market order leftover is gone

def cancel(order_id):
    for order in book:
        if order["id"] == order_id:
            book.remove(order)
            print("CANCEL", order_id, order["qty"])
            return
    print("REJECT", order_id)

with open("orders.txt") as file:
    for line in file:                        # all 10 lines now
        parts = line.split()
        if parts[0] == "X":
            cancel(parts[1])
        else:
            kind, order_id, side, price, qty = parts
            new_order(kind, order_id, side, int(price), int(qty))

for order in book:                           # who is still waiting?
    print("OPEN", order["id"], order["side"], order["price"], order["qty"])