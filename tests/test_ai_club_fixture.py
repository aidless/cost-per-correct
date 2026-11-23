"""ai-club 真实数据 fixture 的可复算断言。

examples.ai-club-2026-11-23.json 的 100 方案必须能从随仓 CSV + 显式口径
重新导出并逐字段一致；注入违规（改价格）必须判红。
CSV 来源：ai-club.cn /model-prices，快照 2026-11-23，300 行。
"""
from __future__ import annotations

import csv
import json
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSV = os.path.join(ROOT, "fixtures.ai-club-model-prices-2026-11-23.csv")
EXAMPLES = os.path.join(ROOT, "examples.ai-club-2026-11-23.json")


def num(s):
    s = (s or "").strip().replace("$", "").replace(",", "")
    if s in ("", "—", "-", None):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def rebuild(rows):
    """显式口径：3:1 token、acc=Elo/1600 截断到 [0.01,1]。"""
    out = []
    for r in rows:
        pin, pout = num(r.get("输入价 $/1M")), num(r.get("输出价 $/1M"))
        elo = num(r.get("Elo"))
        if pin is None or pout is None or elo is None:
            continue
        out.append({
            "name": (r.get("模型") or "").strip(),
            "price_in_per_1m": pin,
            "price_out_per_1m": pout,
            "tokens_in": 750.0,
            "tokens_out": 250.0,
            "accuracy": min(max(elo / 1600.0, 0.01), 1.0),
        })
    return out


class AiClubFixtureTests(unittest.TestCase):
    def load(self):
        return list(csv.DictReader(open(CSV, encoding="utf-8"))), json.load(open(EXAMPLES, encoding="utf-8"))

    def test_examples_match_csv_field_by_field(self):
        rows, examples = self.load()
        idx = {o["name"]: o for o in rebuild(rows)}
        self.assertEqual(len(examples), 100)
        for e in examples:
            with self.subTest(name=e["name"]):
                r = idx.get(e["name"])
                self.assertIsNotNone(r, f"{e['name']} 不在 CSV 重建结果")
                for k in ("price_in_per_1m", "price_out_per_1m", "tokens_in", "tokens_out"):
                    self.assertEqual(r[k], e[k], f"{e['name']}.{k}")
                self.assertAlmostEqual(r["accuracy"], e["accuracy"], places=9)

    def test_glm_winner_price_matches_csv(self):
        rows, _ = self.load()
        glm = [r for r in rows if r["模型"].strip() == "GLM 5.3 Flash (batch)"]
        self.assertEqual(len(glm), 1)
        self.assertEqual(num(glm[0]["输入价 $/1M"]), 0.02)
        self.assertEqual(num(glm[0]["输出价 $/1M"]), 0.07)
        self.assertEqual(num(glm[0]["Elo"]), 1471.0)

    def test_mutation_corrupted_price_is_red(self):
        # 注入反证：把 GLM 输入价改成 0.99，examples 与重建必不一致
        rows, examples = self.load()
        for r in rows:
            if r["模型"].strip() == "GLM 5.3 Flash (batch)":
                r["输入价 $/1M"] = "$0.99"
        rebuilt = {o["name"]: o for o in rebuild(rows)}
        e = next(x for x in examples if x["name"] == "GLM 5.3 Flash (batch)")
        self.assertNotAlmostEqual(rebuilt[e["name"]]["price_in_per_1m"], e["price_in_per_1m"])

    def test_csv_row_count(self):
        rows, _ = self.load()
        self.assertEqual(len(rows), 300)


if __name__ == "__main__":
    unittest.main()
