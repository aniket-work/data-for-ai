# Labeling guidelines v2 (Juniper Ridge Pet Supply support tickets)

Pick exactly one label per ticket. **Label the root problem, not the remedy the customer asks for.**

| Label | Use it when | Not when |
|---|---|---|
| refund_request | the customer wants money back and nothing is wrong with the delivery: changed mind, wrong size ordered, double charge, promo not applied, refund not received | the item arrived damaged or wrong (damaged_item), the order is late (shipping_delay), or it is about autoship (subscription_change) |
| shipping_delay | an order has not arrived: late, stuck tracking, lost, marked delivered but missing | the parcel arrived and something is wrong with it (damaged_item) |
| damaged_item | the item arrived broken, torn, leaking, spoiled, dented, opened, or a different item was sent | even if they ask for a refund or a replacement: still damaged_item |
| subscription_change | anything about autoship or repeat delivery: pause, skip, cancel, change frequency, change date, swap or add items | a one-off order refund (refund_request) |
| product_question | a question about a product before or after buying: ingredients, size, safety, calories, origin, care | they report a problem with an order |

## Edge cases
1. "The bag arrived ripped, I want a refund" -> damaged_item (root problem is the damage).
2. "Cancel my autoship and refund the last box" -> subscription_change.
3. "Where is my order? If it doesn't come Friday I want a refund" -> shipping_delay.
4. "Is this safe for kittens? If not I'll return it" -> product_question.
5. If two problems are truly separate, label the first one the customer raises.
