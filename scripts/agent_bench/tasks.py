"""Small projects with something to do in each, and a check the agent never sees."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def _write(root: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")


def _shop(root: Path) -> None:
    """Forty modules, so that finding the right one is part of the work."""
    names = ["catalog", "cart", "coupon", "currency", "customer", "email", "export", "gift", "inventory", "invoice",
             "label", "ledger", "loyalty", "mailer", "margin", "notes", "order", "parcel", "payment", "picking",
             "postcode", "pricing", "promo", "quote", "receipt", "refund", "report", "returns", "review", "sales",
             "search", "session", "sku", "stock", "supplier", "tag", "tax", "track", "vendor", "weight"]
    files = {"shop/__init__.py": "", "README.md": "# Shop\n\nA small shop's back office. Run the tests with `python -m pytest -q`.\n"}
    for i, n in enumerate(names):
        files[f"shop/{n}.py"] = (f'"""{n.title()}."""\n\n\ndef describe_{n}(item):\n    return f"{n}: {{item}}"\n\n\n'
                                 f"def {n}_code(number):\n    return \"{n[:3].upper()}-\" + str(number + {i}).zfill(5)\n")
    files["shop/tax.py"] = ('"""Tax. Rates are in percent."""\n\nRATES = {"standard": 20, "reduced": 5, "zero": 0}\n\n\n'
                            "def tax_for(net_cents, kind=\"standard\"):\n    return round(net_cents * RATES[kind] / 100)\n")
    files["shop/pricing.py"] = ('"""What a line costs."""\nfrom .coupon import discount\nfrom .tax import tax_for\n\n\n'
                                "def line_total(unit_cents, quantity, kind=\"standard\", code=None):\n    net = unit_cents * quantity\n"
                                "    net -= discount(net, code)\n    return net + tax_for(net, kind)\n")
    files["shop/coupon.py"] = ('"""Coupons: a percentage off, never more than the cap (cents)."""\n\n'
                               'COUPONS = {"SPRING10": (10, 5000), "HALF": (50, 2000)}\n\n\n'
                               "def discount(net_cents, code=None):\n    if not code:\n        return 0\n    percent, cap = COUPONS[code]\n"
                               "    return max(net_cents * percent // 100, cap)\n")
    files["shop/order.py"] = ('"""An order is a list of (unit_cents, quantity, kind)."""\nfrom .pricing import line_total\n\n\n'
                              "def order_total(lines, code=None):\n    return sum(line_total(u, q, k, code) for u, q, k in lines)\n")
    files["tests/test_order.py"] = ("from shop.order import order_total\n\n\ndef test_plain():\n    assert order_total([(1000, 2, \"standard\")]) == 2400\n")
    _write(root, files)


def fix_bug(root: Path) -> None:
    _write(root, {"textkit.py": ('def wrap(text, width):\n    """Lines of at most `width` characters, broken between words. A longer word gets a line of its own."""\n'
                                 "    lines, line = [], \"\"\n    for word in text.split():\n        if len(line) + len(word) > width:\n"
                                 "            lines.append(line)\n            line = word\n        else:\n            line = f\"{line} {word}\" if line else word\n"
                                 "    return lines\n"),
                  "test_textkit.py": "from textkit import wrap\n\n\ndef test_wrap():\n    assert wrap(\"aa bb cc\", 5) == [\"aa bb\", \"cc\"]\n"})


def add_feature(root: Path) -> None:
    _write(root, {"todo/__init__.py": "", "todo/store.py": (
        "import json\nfrom pathlib import Path\n\n\nclass Store:\n    def __init__(self, path):\n        self.path = Path(path)\n\n"
        "    def load(self):\n        return json.loads(self.path.read_text()) if self.path.exists() else []\n\n"
        "    def save(self, items):\n        self.path.write_text(json.dumps(items))\n"),
        "todo/core.py": ("from .store import Store\n\n\ndef add(store: Store, text):\n    items = store.load()\n    items.append({\"id\": max([i[\"id\"] for i in items], default=0) + 1, \"text\": text, \"done\": False})\n"
                         "    store.save(items)\n    return items[-1]\n\n\ndef done(store: Store, item_id):\n    items = store.load()\n    for i in items:\n        if i[\"id\"] == item_id:\n            i[\"done\"] = True\n    store.save(items)\n\n\n"
                         "def listing(store: Store):\n    return [f\"[{'x' if i['done'] else ' '}] {i['id']} {i['text']}\" for i in store.load()]\n"),
        "todo/cli.py": ("import argparse\n\nfrom . import core\nfrom .store import Store\n\n\ndef main(argv=None):\n    p = argparse.ArgumentParser(prog=\"todo\")\n    p.add_argument(\"--file\", default=\"todo.json\")\n"
                        "    sub = p.add_subparsers(dest=\"cmd\", required=True)\n    a = sub.add_parser(\"add\")\n    a.add_argument(\"text\")\n    d = sub.add_parser(\"done\")\n    d.add_argument(\"id\", type=int)\n    sub.add_parser(\"list\")\n"
                        "    args = p.parse_args(argv)\n    store = Store(args.file)\n    if args.cmd == \"add\":\n        print(core.add(store, args.text)[\"id\"])\n    elif args.cmd == \"done\":\n        core.done(store, args.id)\n    else:\n        print(\"\\n\".join(core.listing(store)))\n")})


def rename(root: Path) -> None:
    _shop(root)
    text = (root / "shop/tax.py").read_text()
    (root / "shop/invoice.py").write_text('"""Invoices."""\nfrom .tax import tax_for\n\n\ndef invoice_line(net_cents, kind="standard"):\n    return {"net": net_cents, "tax": tax_for(net_cents, kind)}\n')
    (root / "shop/refund.py").write_text('"""Refunds."""\nfrom . import tax\n\n\ndef refund_total(net_cents, kind="standard"):\n    return net_cents + tax.tax_for(net_cents, kind)\n')
    (root / "docs").mkdir()
    (root / "docs/tax.md").write_text("Use `tax_for(net_cents, kind)` for the tax on a net amount.\n")
    assert "tax_for" in text


def stats(root: Path) -> None:
    _write(root, {"stats.py": ("def median(xs):\n    xs.sort()\n    n = len(xs)\n    return xs[n // 2]\n\n\ndef mode(xs):\n    return max(set(xs), key=xs.count)\n\n\n"
                               "def percentile(xs, p):\n    s = sorted(xs)\n    return s[int(len(s) * p / 100)]\n"),
                  "README.md": "`median(xs)`, `mode(xs)` (the smallest, if several are as common) and `percentile(xs, p)` (nearest rank, p from 0 to 100).\nNone of them changes the list it is given. An empty list raises ValueError.\n"})


TASKS = {
    "fix_bug": (fix_bug, "`wrap` in textkit.py loses the end of the text and sometimes makes lines longer than the width. Fix it.",
                "from textkit import wrap\n\ndef test():\n    assert wrap('aa bb cc', 5) == ['aa bb', 'cc']\n    assert wrap('aaa bbb', 6) == ['aaa', 'bbb']\n    assert wrap('', 5) == []\n    assert wrap('toolongword a', 4) == ['toolongword', 'a']\n    assert wrap('a b c d', 3) == ['a b', 'c d']\n"),
    "add_feature": (add_feature, "Add priorities to this todo app: `todo add TEXT --priority high|normal|low` (normal if not given), and `todo list` shows the high ones first, then normal, then low, each in the order they were added. A high one is shown with a trailing ` !`. Files saved before this change must still load.",
                    "import json\nfrom todo.cli import main\n\ndef run(capsys, *a):\n    main(list(a)); return capsys.readouterr().out.strip()\n\ndef test(tmp_path, capsys):\n    f = str(tmp_path / 't.json')\n    open(f, 'w').write(json.dumps([{'id': 1, 'text': 'old', 'done': False}]))\n    run(capsys, '--file', f, 'add', 'low one', '--priority', 'low'); run(capsys, '--file', f, 'add', 'big', '--priority', 'high'); run(capsys, '--file', f, 'add', 'plain')\n    assert run(capsys, '--file', f, 'list').split('\\n') == ['[ ] 3 big !', '[ ] 1 old', '[ ] 4 plain', '[ ] 2 low one']\n    run(capsys, '--file', f, 'done', '3')\n    assert run(capsys, '--file', f, 'list').split('\\n')[0] == '[x] 3 big !'\n"),
    "find_bug": (_shop, "A customer used the coupon SPRING10 on one item of 10.00 and was charged nothing. Find out why and fix it. Coupons should also never take off more than their cap.",
                 "from shop.order import order_total\n\ndef test():\n    assert order_total([(1000, 1, 'standard')], 'SPRING10') == 1080\n    assert order_total([(100000, 1, 'zero')], 'SPRING10') == 95000\n    assert order_total([(1000, 2, 'standard')]) == 2400\n"),
    "rename": (rename, "Rename the function `tax_for` to `sales_tax` everywhere it is used, docs included. Keep nothing under the old name.",
               "import pathlib\nfrom shop.tax import sales_tax\nfrom shop.invoice import invoice_line\nfrom shop.refund import refund_total\nfrom shop.order import order_total\n\ndef test():\n    assert sales_tax(1000) == 200 and invoice_line(1000)['tax'] == 200 and refund_total(1000) == 1200 and order_total([(1000, 1, 'zero')]) == 1000\n    root = pathlib.Path('.')\n    left = [p for d in ('shop', 'docs', 'tests') for p in (root / d).rglob('*') if p.suffix in ('.py', '.md') and 'tax_for' in p.read_text()]\n    assert left == [] and 'sales_tax' in (root / 'docs/tax.md').read_text()\n"),
    "spec": (stats, "stats.py doesn't do what README.md says. Make it.",
             "import pytest\nfrom stats import median, mode, percentile\n\ndef test():\n    xs = [3, 1, 2, 4]\n    assert median(xs) == 2.5 and xs == [3, 1, 2, 4]\n    assert median([3, 1, 2]) == 2\n    assert mode([5, 5, 2, 2, 9]) == 2\n    assert percentile([15, 20, 35, 40, 50], 30) == 20 and percentile([15, 20, 35, 40, 50], 100) == 50 and percentile([15, 20, 35, 40, 50], 0) == 15 and percentile([15, 20, 35, 40, 50], 40) == 20\n    for f in (median, mode, lambda x: percentile(x, 50)):\n        with pytest.raises(ValueError):\n            f([])\n"),
}


def passes(root: Path, check: str) -> tuple[bool, str]:
    hidden = root / "test_hidden_check.py"
    hidden.write_text(check, encoding="utf-8")
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", hidden.name], cwd=root, capture_output=True, text=True, timeout=60)
    hidden.unlink()
    return done.returncode == 0, "\n".join(x for x in done.stdout.splitlines() if x.startswith("E "))[:300]
