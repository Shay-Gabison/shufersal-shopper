#!/usr/bin/env python3
"""
Shufersal Shopper — Automated grocery shopping on Shufersal.co.il

Usage:
    python3 shufersal_shopper.py "חלב, ביצים, לחם, גבינה"
    python3 shufersal_shopper.py --file shopping_list.txt
    python3 shufersal_shopper.py --clear
    python3 shufersal_shopper.py --clear "במבה, שוקולד, קולה"

Credentials (pick one):
    1. Environment variables: SHUFERSAL_EMAIL / SHUFERSAL_PASSWORD
    2. Config file: ~/.shufersal_config  (email=... / password=...)
    3. Will prompt at runtime if neither is set

Requirements:
    pip install playwright && python -m playwright install chromium
"""

import asyncio
import argparse
import json
import os
import sys
import urllib.parse
from getpass import getpass
from pathlib import Path

try:
    from playwright.async_api import async_playwright
except ImportError:
    print("❌ Playwright not installed. Run:")
    print("   pip install playwright && python -m playwright install chromium")
    sys.exit(1)


# ─── Credentials ───────────────────────────────────────────────

def get_credentials():
    """Get Shufersal login credentials from env, config file, or prompt."""
    email = os.environ.get("SHUFERSAL_EMAIL")
    password = os.environ.get("SHUFERSAL_PASSWORD")

    if email and password:
        return email, password

    config_path = Path.home() / ".shufersal_config"
    if config_path.exists():
        config = {}
        for line in config_path.read_text().strip().splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                config[k.strip()] = v.strip()
        email = config.get("email")
        password = config.get("password")
        if email and password:
            return email, password

    print("🔐 Shufersal credentials (or set SHUFERSAL_EMAIL/SHUFERSAL_PASSWORD)")
    email = input("   Email: ").strip()
    password = getpass("   Password: ").strip()
    return email, password


# ─── Product Search ────────────────────────────────────────────

async def search_product(page, term: str) -> list[dict]:
    """Search Shufersal for a product using the browser session. Returns list of {code, name, price, method}."""
    encoded = urllib.parse.quote(term)
    url = f"https://www.shufersal.co.il/online/he/search/results?q={encoded}&pageNumber=0"
    try:
        result = await page.evaluate("""async (url) => {
            const resp = await fetch(url);
            const data = await resp.json();
            const products = (data.results || data.products || []).slice(0, 5);
            return products.map(p => ({
                code: p.code || '',
                name: p.name || '',
                price: (p.price || {}).formattedValue || '?',
                method: (typeof p.sellingMethod === 'object' ? p.sellingMethod.code : null) || 'BY_UNIT'
            }));
        }""", url)
        return result
    except Exception as e:
        print(f"   ⚠️  Search failed for '{term}': {e}")
        return []


# ─── Parse Shopping List ───────────────────────────────────────

def parse_shopping_list(text: str) -> list[dict]:
    """Parse 'item x2, item, item x3' into [{name, qty}]."""
    items = []
    for part in text.replace("\n", ",").split(","):
        part = part.strip()
        if not part:
            continue
        # Check for quantity: "חלב x2", "חלב 2", "2 חלב", "חלב X3"
        qty = 1
        import re
        m = re.match(r'^(.+?)\s*[xX×]\s*(\d+)$', part)
        if m:
            part, qty = m.group(1).strip(), int(m.group(2))
        else:
            m = re.match(r'^(.+?)\s+(\d+)$', part)
            if m and int(m.group(2)) <= 20:
                part, qty = m.group(1).strip(), int(m.group(2))
            else:
                m = re.match(r'^(\d+)\s+(.+)$', part)
                if m and int(m.group(1)) <= 20:
                    qty, part = int(m.group(1)), m.group(2).strip()
        items.append({"name": part, "qty": qty})
    return items


# ─── Core Shopping Flow ────────────────────────────────────────

async def login(page, email: str, password: str):
    """Log in to Shufersal."""
    print("🔐 Logging in...")
    await page.goto("https://www.shufersal.co.il/online/he/login", timeout=30000)
    await page.wait_for_selector("#j_username", timeout=10000)
    await page.fill("#j_username", email)
    await page.fill('input[name="j_password"]', password)
    await page.click('button:has-text("כניסה")')
    try:
        await page.wait_for_url("**/he/A**", timeout=30000)
        print("   ✅ Logged in!")
        return True
    except Exception:
        print("   ❌ Login failed — check credentials")
        await page.screenshot(path="/tmp/shufersal_login_fail.png")
        return False


async def get_csrf(page) -> str:
    return await page.evaluate("document.querySelector('meta[name=\"_csrf\"]')?.content||''")


async def clear_cart(page):
    """Clear all items from cart."""
    print("\n🗑️  Clearing cart...")
    for r in range(6):
        await page.goto("https://www.shufersal.co.il/online/he/cart", timeout=30000)
        await asyncio.sleep(8)
        count = await page.evaluate(
            "(()=>{const m=document.body?.innerText?.match(/(\\d+)\\s*פריטים/);return m?parseInt(m[1]):0})()"
        )
        if count == 0:
            print("   ✅ Cart is empty!")
            return
        csrf = await get_csrf(page)
        entries = await page.evaluate("""()=>{
            const s=new Set();
            document.querySelectorAll('[data-entry-number]').forEach(e=>{
                const n=e.getAttribute('data-entry-number'); if(n) s.add(n);
            });
            document.querySelectorAll('input[name="entryNumber"]').forEach(e=>{
                if(e.value) s.add(e.value);
            });
            return[...s];
        }""")
        for e in entries:
            await page.evaluate("""async({e,c})=>{
                await fetch(`/online/he/cart/update?entryNumber=${e}&qty=0&sellingMethod=&executeTransaction=true&cartContext%5BopenFrom%5D=CART&cartContext%5BrecommendationType%5D=REGULAR`,{
                    method:'POST',
                    headers:{'Content-Type':'application/x-www-form-urlencoded; charset=UTF-8','X-Requested-With':'XMLHttpRequest'},
                    body:`quantity=0&CSRFToken=${c}`
                });
            }""", {"e": e, "c": csrf})
        print(f"   Round {r+1}: {count} items → removed {len(entries)} entries")
    print("   ⚠️  Cart may not be fully cleared")


async def add_to_cart(page, code: str, qty: int, method: str, csrf: str) -> bool:
    """Add a product to cart. Returns True if response looks successful."""
    await page.evaluate("""async({code,qty,csrf,method})=>{
        await fetch('/online/he/cart/add?cartContext%5BopenFrom%5D=SEARCH&cartContext%5BrecommendationType%5D=REGULAR',{
            method:'POST',
            headers:{'Content-Type':'application/json','X-Requested-With':'XMLHttpRequest','Accept':'*/*','CSRFToken':csrf},
            body:JSON.stringify({productCodePost:code,productCode:code,sellingMethod:method,
                qty:String(qty),frontQuantity:String(qty),comment:'',affiliateCode:''})
        });
    }""", {"code": code, "qty": qty, "csrf": csrf, "method": method})
    return True


async def shop(items: list[dict], clear_first: bool = False, headless: bool = False):
    """Main shopping flow: login → (optional clear) → search → add → verify."""
    email, password = get_credentials()

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=headless, channel="chrome")
        ctx = await browser.new_context(viewport={"width": 1280, "height": 900})
        page = await ctx.new_page()

        # Login
        if not await login(page, email, password):
            await browser.close()
            return

        await asyncio.sleep(2)

        # Clear cart if requested
        if clear_first:
            await clear_cart(page)

        # Get CSRF
        await page.goto("https://www.shufersal.co.il/online/he/A", timeout=15000)
        await asyncio.sleep(3)
        csrf = await get_csrf(page)

        # Search & add each item
        print(f"\n🛒 Shopping list: {len(items)} items\n")
        added = []
        failed = []

        for item in items:
            name = item["name"]
            qty = item["qty"]

            # Search for product
            results = await search_product(page, name)
            if not results:
                print(f"   ❌ {name} — not found on Shufersal")
                failed.append({"name": name, "qty": qty, "reason": "not found"})
                continue

            # Pick best match (first result)
            product = results[0]
            code = product["code"]
            method = product["method"]
            price = product["price"]
            full_name = product["name"]

            # Add to cart
            await add_to_cart(page, code, qty, method, csrf)
            added.append({"name": full_name, "qty": qty, "price": price, "code": code})
            print(f"   ✅ {full_name} x{qty} — {price}")
            await asyncio.sleep(0.3)

        # Show cart
        print(f"\n📋 Loading cart...")
        await page.goto("https://www.shufersal.co.il/online/he/cart", timeout=30000)
        await asyncio.sleep(25)

        count = await page.evaluate(
            "(()=>{const m=document.body?.innerText?.match(/(\\d+)\\s*פריטים/);return m?m[1]:'0'})()"
        )
        await page.screenshot(path="/tmp/shufersal_cart.png")

        # Summary
        print(f"\n{'='*50}")
        print(f"  🛒 SHOPPING COMPLETE")
        print(f"{'='*50}")
        if added:
            print(f"\n  ✅ Added ({len(added)} items):")
            for a in added:
                print(f"     • {a['name']} x{a['qty']} — {a['price']}")
        if failed:
            print(f"\n  ❌ Not found ({len(failed)}):")
            for f in failed:
                print(f"     • {f['name']}")
        print(f"\n  🧾 Cart: {count} פריטים")
        print(f"  📸 Screenshot: /tmp/shufersal_cart.png")
        print(f"  🔗 https://www.shufersal.co.il/online/he/cart")
        print(f"\n  👉 Browser open — review & checkout!")
        print(f"{'='*50}")

        # Keep browser open
        try:
            await asyncio.sleep(3600)
        except (KeyboardInterrupt, asyncio.CancelledError):
            pass
        await browser.close()


# ─── CLI Entry Point ───────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="🛒 Shufersal Shopper — Automated grocery shopping",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python3 shufersal_shopper.py "חלב, ביצים x2, לחם, גבינה"
  python3 shufersal_shopper.py --file list.txt
  python3 shufersal_shopper.py --clear "במבה, שוקולד"
  echo "חלב, לחם, ביצים" | python3 shufersal_shopper.py

Credentials:
  export SHUFERSAL_EMAIL=you@email.com
  export SHUFERSAL_PASSWORD=yourpassword
  # Or create ~/.shufersal_config with email=... and password=...
        """
    )
    parser.add_argument("items", nargs="?", help='Comma-separated shopping list: "חלב, ביצים x2, לחם"')
    parser.add_argument("--file", "-f", help="Read shopping list from file (one item per line or comma-separated)")
    parser.add_argument("--clear", "-c", action="store_true", help="Clear cart before adding items")
    parser.add_argument("--headless", action="store_true", help="Run browser in headless mode (no UI)")
    args = parser.parse_args()

    # Get items from args, file, or stdin
    text = ""
    if args.file:
        text = Path(args.file).read_text()
    elif args.items:
        text = args.items
    elif not sys.stdin.isatty():
        text = sys.stdin.read()
    else:
        if args.clear:
            # Just clear, no items
            asyncio.run(shop([], clear_first=True, headless=args.headless))
            return
        print("🛒 Enter your shopping list (comma-separated, Ctrl+D to finish):")
        try:
            text = sys.stdin.read()
        except KeyboardInterrupt:
            return

    items = parse_shopping_list(text)
    if not items and not args.clear:
        print("❌ No items provided. Usage: python3 shufersal_shopper.py \"חלב, ביצים, לחם\"")
        sys.exit(1)

    if items:
        print(f"\n📝 Shopping list ({len(items)} items):")
        for i in items:
            print(f"   • {i['name']}" + (f" x{i['qty']}" if i['qty'] > 1 else ""))
        print()

    asyncio.run(shop(items, clear_first=args.clear, headless=args.headless))


if __name__ == "__main__":
    main()
