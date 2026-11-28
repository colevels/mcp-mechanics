---
name: menu-planner
description: Plan a meal from today's food menu. Use when the user asks what to eat today, wants a meal or set suggestion, has a budget in baht, or wants to avoid spicy food.
---

# Menu planner

Build a meal from today's menu on the mcp-mechanics server. Never suggest a dish that is not on today's menu.

## Steps

1. Call `list_todays_menu` with no category to get every dish for today.
2. Read the user's constraints: budget in baht, how many people, spicy or not, and any category they want (main, soup, salad, dessert, drink).
3. Build the meal:
   - One main per person.
   - Add a soup or salad when the budget allows.
   - Add one drink per person when the budget allows.
   - Add a dessert last, only if money is left.
   - When the user wants no spicy food, skip every dish with `spicy: true`.
4. Check that the total price stays within the budget. If the cheapest meal is over budget, say so and give the cheapest option.

## Answer format

Reply in the user's language. Give a short table of the chosen dishes with price in baht, then the total, then one line on why you picked them. Mark spicy dishes with "(spicy)".
