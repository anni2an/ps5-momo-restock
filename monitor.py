
import os
import json
import re
from pathlib import Path
from datetime import datetime

import requests
from playwright.sync_api import sync_playwright

PRODUCTS = [
    {
        "key": "bundle",
        "name": "PS5 Slim 組合包（金鋼狼）",
        "price": "NT$27,540",
        "url": "https://momo.dm/ZaVzmu",
        "identity": ["PS5", "金鋼狼"],
    },
    {
        "key": "disc",
        "name": "PS5 Slim 光碟版 CFI-2118A01",
        "price": "NT$20,180",
        "url": "https://momo.dm/3vEbMv",
        "identity": ["CFI-2118A01"],
    },
    {
        "key": "digital",
        "name": "PS5 Slim 數位版 CFI-2118B01",
        "price": "NT$18,180",
        "url": "https://momo.dm/3zAQVy",
        "identity": ["CFI-2118B01"],
    },
]

WEBHOOK = os.environ.get("DISCORD_WEBHOOK_URL")
STATE_FILE = Path("state.json")

IN_STOCK = ["現貨供應中", "加入購物車", "立即購買"]
OUT_STOCK = ["售完補貨中", "已售完", "暫無庫存", "缺貨"]


def load_state():
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {}


def notify(product, detail):
    if not WEBHOOK:
        raise RuntimeError("Missing Discord Webhook")

    payload = {
        "username": "PS5 補貨雷達",
        "content": "@everyone",
        "embeds": [{
            "title": "🎮 PS5 可能補貨了！",
            "description": (
                f"**{product['name']}**\n"
                f"價格：{product['price']}\n"
                f"判斷依據：{detail}\n\n"
                f"[立即前往 momo]({product['url']})"
            ),
            "color": 5763719,
        }]
    }

    response = requests.post(WEBHOOK, json=payload, timeout=20)
    response.raise_for_status()


def check_product(page, product):
    try:
        page.goto(
            product["url"],
            wait_until="domcontentloaded",
            timeout=35000
        )
        page.wait_for_timeout(5000)

        title = page.title()
        body = page.locator("body").inner_text(timeout=10000)
        text = re.sub(r"\s+", " ", title + " " + body)

        if len(body) < 100:
            return "unknown", "頁面內容不足"

        if any(x in text.lower() for x in [
            "captcha", "access denied", "安全驗證", "驗證碼"
        ]):
            return "unknown", "遇到網站驗證"

        if not all(x.lower() in text.lower()
                   for x in product["identity"]):
            return "unknown", "無法確認商品身分"

        if any(x in text for x in OUT_STOCK):
            return "out", "偵測到缺貨文字"

        if any(x in text for x in IN_STOCK):
            return "in", "偵測到可能有貨文字"

        return "unknown", "沒有明確庫存訊號"

    except Exception as e:
        return "unknown", str(e)


def main():
    state = load_state()
    results = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(locale="zh-TW")

        try:
            for product in PRODUCTS:
                status, detail = check_product(page, product)
                previous = state.get(product["key"], "unknown")

                print(product["name"], status, detail)
                results.append((product["name"], status, detail))

                if status == "in" and previous != "in":
                    notify(product, detail)

                if status in ["in", "out"]:
                    state[product["key"]] = status

        finally:
            browser.close()

    STATE_FILE.write_text(
        json.dumps(state, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    print("檢查完成：", datetime.now())


if __name__ == "__main__":
    main()
