# 🛒 Shufersal Shopper

Automated grocery shopping on [Shufersal.co.il](https://www.shufersal.co.il) — search products, fill your cart, and it's ready for checkout.

## Setup

```bash
pip install playwright
python -m playwright install chromium
```

## Credentials

Pick one method:

```bash
# Option 1: Environment variables
export SHUFERSAL_EMAIL=you@email.com
export SHUFERSAL_PASSWORD=yourpassword

# Option 2: Config file
echo "email=you@email.com" > ~/.shufersal_config
echo "password=yourpassword" >> ~/.shufersal_config

# Option 3: Will prompt at runtime
```

## Usage

```bash
# Simple shopping list
python3 shufersal_shopper.py "חלב, ביצים, לחם, גבינה"

# With quantities
python3 shufersal_shopper.py "חלב, ביצים x2, יוגורט x4, לחם"

# From a file
python3 shufersal_shopper.py --file shopping_list.txt

# Clear cart first, then add items
python3 shufersal_shopper.py --clear "במבה, שוקולד, קולה"

# Just clear the cart
python3 shufersal_shopper.py --clear

# Pipe from stdin
echo "חלב, לחם, ביצים" | python3 shufersal_shopper.py

# Headless mode (no browser window)
python3 shufersal_shopper.py --headless "חלב, ביצים"
```

## Shopping List Format

- Comma-separated: `"חלב, ביצים, לחם"`
- With quantities: `"חלב, ביצים x2, יוגורט x4"` or `"חלב, 2 ביצים, יוגורט 4"`
- File (one per line or comma-separated)

## How It Works

1. **Logs in** to your Shufersal account via Playwright browser automation
2. **Searches** for each item on the Shufersal search API
3. **Picks the best match** (first result) and adds it to your cart via the cart API
4. **Shows your cart** with items, prices, and total
5. **Leaves the browser open** for you to review and checkout

## What's Supported

| Feature | Status |
|---------|--------|
| Packaged products (BY_UNIT) | ✅ Works great |
| Pre-packaged produce (BY_PACKAGE) | ✅ Works (ארוז versions) |
| Loose produce by weight (BY_WEIGHT) | ⚠️ Some items may not add |
| Quantities > 1 | ✅ Works |
| Cart clearing | ✅ Multi-round removal |
| Login | ✅ Auto-login with credentials |

## Notes

- Products sold by weight (loose vegetables, deli items) may require manual selection
- The tool picks the first search result — for specific brands, include the brand name in your search
- Browser stays open after shopping so you can review before checkout
- Cart screenshot saved to `/tmp/shufersal_cart.png`

## License

MIT
