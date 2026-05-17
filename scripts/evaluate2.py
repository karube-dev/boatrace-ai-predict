#!/usr/bin/env python3
"""Evaluate predictions with correct ticket counting."""

import json
import os
from collections import Counter

DATA_DIR = "/tmp/opencode/boatrace/data"
RACES_FILE = f"{DATA_DIR}/races.json"
PRED_DIR = f"{DATA_DIR}/predictions"


def main():
    with open(RACES_FILE, encoding="utf-8") as f:
        races = json.load(f)

    print("=" * 70)
    print("  ボートレース AI予想 収支計算 (正: 重複=購入枚数)")
    print("=" * 70)
    print(f"  {'R':<5} {'種類':>4} {'枚数':>5} {'購入額':>8} {'結果':>8} {'枚':>3} {'配当@100':>8} {'回収':>10} {'収支':>10}")
    print("  " + "-" * 68)

    total_cost = 0
    total_return = 0
    hits = 0

    for race in races:
        rid = race["id"]
        rno = race["race_no"]
        actual = race["result"]["trifecta"]
        odds = race["result"]["trifecta_odds"]
        venue = race["venue"]

        pred_path = f"{PRED_DIR}/race_{rid}.json"
        if not os.path.exists(pred_path):
            print(f"  R{rno:<3} NO DATA")
            continue

        with open(pred_path, encoding="utf-8") as f:
            pred = json.load(f)

        preds = pred.get("predictions", [])
        if not preds:
            print(f"  R{rno:<3} 0 predictions")
            continue

        count = Counter(preds)
        total_tickets = len(preds)
        unique_combos = len(count)
        cost = total_tickets * 100

        tickets_on_winner = count.get(actual, 0)
        hit = tickets_on_winner > 0
        payout = tickets_on_winner * odds if hit else 0
        profit = payout - cost

        total_cost += cost
        total_return += payout
        if hit:
            hits += 1

        mark = "✓" if hit else "✗"
        print(f"  {mark} R{rno:<3} {unique_combos:>4}種 {total_tickets:>4}枚 {cost:>7,}円 "
              f"{actual:>8} {tickets_on_winner:>3}枚 {odds:>7,}円 {payout:>9,}円 {profit:>+9,}円")

    total_profit = total_return - total_cost
    roi = (total_profit / total_cost * 100) if total_cost > 0 else 0

    print("  " + "-" * 68)
    print(f"  合計                               {total_cost:>7,}円 "
          f"{total_return:>10,}円 {total_profit:>+9,}円")
    print()
    print(f"  的中数: {hits}/{len(races)}")
    print(f"  総投資: {total_cost:,}円")
    print(f"  総回収: {total_return:,}円")
    print(f"  収支: {total_profit:+,}円")
    print(f"  回収率: {roi:.1f}%")
    print("=" * 70)


if __name__ == "__main__":
    main()
