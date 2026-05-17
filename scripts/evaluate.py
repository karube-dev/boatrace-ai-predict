#!/usr/bin/env python3
"""Evaluate predictions against actual results."""

import json
import os
import re

DATA_DIR = "/tmp/opencode/boatrace/data"
RACES_FILE = f"{DATA_DIR}/races.json"
PRED_DIR = f"{DATA_DIR}/predictions"


def main():
    with open(RACES_FILE, encoding="utf-8") as f:
        races = json.load(f)

    results = []
    hits = 0

    print("=" * 60)
    print("  ボートレース AI予想 正答率 評価")
    print("=" * 60)
    print()

    for race in races:
        race_id = race.get("id", f"R{race['race_no']}")
        actual = race["result"]["trifecta"]
        venue = race["venue"]
        rno = race["race_no"]

        # Load prediction
        pred_path = f"{PRED_DIR}/race_{race_id}.json"
        if not os.path.exists(pred_path):
            print(f"  {venue} R{rno}: PREDICTION NOT FOUND")
            results.append({"race_id": race_id, "actual": actual, "hit": False, "error": "no_pred_file"})
            continue

        with open(pred_path, encoding="utf-8") as f:
            pred = json.load(f)

        predictions = pred.get("predictions", [])
        hit = actual in predictions

        if hit:
            hits += 1

        status = "✓ HIT" if hit else "✗ MISS"
        print(f"  [{status}] {venue} R{rno}: actual={actual} "
              f"preds={len(predictions)}")

        results.append({
            "race_id": race_id,
            "venue": venue,
            "race_no": rno,
            "actual": actual,
            "predictions": predictions,
            "hit": hit,
        })

    # Summary
    total = len(races)
    rate = (hits / total * 100) if total > 0 else 0

    print()
    print("=" * 60)
    print(f"  全{total}レース中 的中: {hits}レース")
    print(f"  正答率: {rate:.1f}%")
    print("=" * 60)

    # Per-race detail
    print()
    print("詳細:")
    for r in results:
        actual = r["actual"]
        preds = r.get("predictions", [])
        hit = "HIT" if r["hit"] else "MISS"
        top3 = ", ".join(preds[:3]) if preds else "no prediction"
        print(f"  {hit} | {r['venue']} R{r['race_no']} | 正解={actual} | Top3={top3}")

    # Save evaluation results
    eval_path = f"{DATA_DIR}/evaluation.json"
    with open(eval_path, "w", encoding="utf-8") as f:
        json.dump({
            "total": total,
            "hits": hits,
            "accuracy": rate,
            "details": results,
        }, f, ensure_ascii=False, indent=2)
    print(f"\n→ {eval_path}")


if __name__ == "__main__":
    main()
