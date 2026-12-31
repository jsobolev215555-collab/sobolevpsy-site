#!/usr/bin/env python3
"""Проверка структуры и метаданных главной страницы sobolevpsy.ru.

Запускается в GitHub Actions на каждый push и раз в сутки.
При любой проблеме завершается с кодом 1 — тогда в репозитории появляется
красный крестик и письмо на почту.
"""
import json
import re
import ssl
import sys
import urllib.error
import urllib.request

URL = "https://sobolevpsy.ru/"
METRIKA_ID = "115059656"
YANDEX_VERIFICATION = "c66c90a2e1099d0c"
PHONE_MARKER = "+7 995"
EXPECTED_FAQ = 12
# Термины, которых на сайте быть не должно (не работаем с этими детьми)
FORBIDDEN_TERMS = ("РАС", "аутистического спектра")

problems = []


def fail(msg):
    problems.append(msg)


def fetch(url, method="GET"):
    req = urllib.request.Request(
        url,
        method=method,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; sobolevpsy-site-check/1.0)",
            "Cache-Control": "no-cache",
        },
    )
    ctx = ssl.create_default_context()
    try:
        with urllib.request.urlopen(req, timeout=25, context=ctx) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception as e:  # noqa: BLE001
        fail(f"страница недоступна: {type(e).__name__}")
        return None, ""


def main():
    status, html = fetch(URL)
    if status != 200:
        fail(f"{URL} вернул код {status}")
        report()
        return

    # Заголовки страницы
    title = re.search(r"<title>(.*?)</title>", html, re.S)
    if not title or len(title.group(1).strip()) < 10:
        fail("пустой или слишком короткий <title>")

    h1 = re.findall(r"<h1[\s>]", html)
    if len(h1) != 1:
        fail(f"на странице {len(h1)} тегов h1, должен быть ровно 1")

    canonical = re.search(r'<link rel="canonical" href="([^"]+)"', html)
    if not canonical:
        fail("нет canonical")
    elif canonical.group(1).rstrip("/") != URL.rstrip("/"):
        fail(f"canonical указывает на {canonical.group(1)}")

    # FAQ
    faq = html.count("<details")
    if faq != EXPECTED_FAQ:
        fail(f"вопросов FAQ: {faq}, ожидалось {EXPECTED_FAQ}")

    # Счётчик и подтверждения
    if METRIKA_ID not in html:
        fail("нет счётчика Метрики")
    if YANDEX_VERIFICATION not in html:
        fail("нет мета-тега подтверждения Яндекса")
    if "google-site-verification" not in html:
        fail("нет мета-тега подтверждения Google")

    # Запрещённые термины
    for term in FORBIDDEN_TERMS:
        if term in html:
            fail(f"на странице есть термин «{term}» — он не должен упоминаться")

    # Телефон не должен светиться в видимом тексте
    if PHONE_MARKER in html:
        fail("номер телефона попал в видимый текст")

    # JSON-LD
    for block in re.findall(
        r'<script type="application/ld\+json">(.*?)</script>', html, re.S
    ):
        try:
            data = json.loads(block)
        except json.JSONDecodeError as e:
            fail(f"невалидный JSON-LD: {e}")
            continue
        types = [x.get("@type") for x in data.get("@graph", [data])]
        for expected in ("MedicalBusiness", "Person", "FAQPage"):
            if expected not in types:
                fail(f"в JSON-LD нет {expected}")

    # Ассеты (комментарии не считаем: в них могут быть шаблоны)
    visible = re.sub(r"<!--.*?-->", "", html, flags=re.S)
    assets = set(re.findall(r'(?:href|src)="((?:\./)?assets/[^"]+)"', visible))
    for asset in sorted(assets):
        code, _ = fetch(URL + asset.lstrip("./"), method="HEAD")
        if code != 200:
            fail(f"ассет {asset} вернул {code}")

    # Файлы сайта
    for path in ("robots.txt", "sitemap.xml", "privacy/"):
        code, _ = fetch(URL + path)
        if code != 200:
            fail(f"/{path} вернул {code}")

    report()


def report():
    if problems:
        print("Найдены проблемы:")
        for p in problems:
            print(f"  - {p}")
        sys.exit(1)
    print("Проверки пройдены: разметка, метаданные, JSON-LD, ассеты и служебные файлы в порядке.")


if __name__ == "__main__":
    main()
