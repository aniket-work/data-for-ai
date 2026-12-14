---
name: wholesale-quote
description: How to price a wholesale order (cafes, hotels, grocers). Use when asked what a wholesale customer would pay or what discount applies.
---
# Wholesale quote
1. Start from the retail price_per_kg of each tea (products table).
2. Apply the volume tier on the kilograms of that tea in the order:
   - 5 to 19 kg: 10 percent off
   - 20 to 49 kg: 15 percent off
   - 50 kg or more: 20 percent off
3. Quote = kg x price_per_kg x (1 - tier). Prices are before tax, in Canadian dollars.
4. Orders under 5 kg are not wholesale: quote the retail price.
