# Order book design
Owner: Jiya Chaudhary: Nirav Bagada : Vashishtha Kapadia

## Inputs
Each row is one event: L is a limit order, M is a market order, X is a cancel.
Prices are whole rupees and quantities are whole shares.
An ID can be used only once. We assume every row is well formed.

## How the book is stored
One list of waiting orders, in the order they arrived. After event 4:
- Buyers: D:6 at 99
- Sellers: B:3 at 101, C:5 at 101, A:4 at 102

To find the best price or cancel an ID, we go through the list one by one.
A set called `seen` holds every ID used so far.

## Why this structure
It is simple and easy to check. We look at every waiting order for each fill,
so it would be slow with a million orders.
We considered a separate queue for each price, plus a lookup from ID to order.
It is faster but harder to get right, so we left it for later.
To cancel from the middle of a queue, we would use a linked list, so the
others keep their places.

## Matching rules
- The better price goes first. At the same price, the earliest order goes first.
- A trade uses the price of the order that was already waiting.
- Leftover of a limit order waits. Leftover of a market order expires.

## Cancels and bad input
A cancel is rejected if the ID is unknown, already filled or already cancelled.
A reused ID is rejected. A market order on an empty book expires.

## What Week 2 has to add
Messages over TCP, checks for bad rows and zero quantities, and prices in ticks.
Matching code must be kept separate from network code.