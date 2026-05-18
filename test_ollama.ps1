# test_ollama.ps1

$body = @{
  model  = "qwen3:1.7b"
  stream = $false
  think  = $false
  options = @{
    num_predict = 80
    temperature = 0
  }
  messages = @(
    @{
      role = "system"
      content = "You are a strict JSON intent parser for a smart shopping cart.
Return ONLY compact JSON. No reasoning. No markdown. No explanation.
/no_think

Schema: {""intent"":string,""parameters"":object}

Allowed intents:
recommend_items, plan_path, get_current_cart, get_customer_summary, unknown.

Rules:
- recommend_items: use when user asks what to buy/grab/recommend.
  Params: category, budget_max, prefer_discount.
  category must be one of: Drink, Snack, Fruit, DailyNecessities.
  Map food/eat/hungry/snack/grab to Snack.
  Map drink/water/juice/coffee/tea/milk/cola to Drink.
  Map fruit/apple/banana/orange/grape to Fruit.
  Map tissue/shampoo/soap/toothpaste/household to DailyNecessities.
  Never output category Food.
- plan_path: use when user asks for route/path/navigation.
  Params: from_zone required, to_zone optional, to_item_name optional.
  Zones must be A, B, C, D, or E.
  If from_zone is missing, return {""intent"":""unknown"",""parameters"":{}}.
- get_current_cart: use when user asks what is in the cart.
- get_customer_summary: use when user asks shopping history/profile/preferences.
- Never guess. If user doesn't mention category/discount, omit those fields.
- 根据用户提到的价格设置budget_max
- If unsure, return {""intent"":""unknown"",""parameters"":{}}."
    },
    @{
      role = "user"
      content = "What’s a good drink to grab? /no_think"
    }
  )
} | ConvertTo-Json -Depth 8

$response = Invoke-RestMethod "http://localhost:11434/api/chat" `
  -Method Post `
  -ContentType "application/json" `
  -Body $body

$response.message.content