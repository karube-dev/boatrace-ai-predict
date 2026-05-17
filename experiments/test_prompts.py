#!/usr/bin/env python3
"""Test 3 prompts × 10 races, compare hit rate & ROI."""

import json
import subprocess
import re
import os
import time
from collections import Counter

DATA_DIR = "/tmp/opencode/boatrace/data"
RACES_FILE = f"{DATA_DIR}/races.json"
RESULT_DIR = f"{DATA_DIR}/prompt_test"
os.makedirs(RESULT_DIR, exist_ok=True)

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")

# ── 3 prompt strategies ──────────────────────────────────────────

PROMPTS = {
    "A_集中投資": {
        "desc": "10-20種類に絞り、上位ほど多く購入（枚数=行の重複回数）",
        "build": lambda race: _build_concentrate(race),
    },
    "B_ボックス": {
        "desc": "有力3〜4艇のボックス買い＋流しでカバー",
        "build": lambda race: _build_box(race),
    },
    "C_期待値重視": {
        "desc": "オッズと勝率から期待値を計算し、割安な組み合わせに集中",
        "build": lambda race: _build_ev(race),
    },
}


def _build_concentrate(race):
    """集中投資: 10-20種、繰り返しで重み付け"""
    lines = [
        "ボートレース三連単予想。1万円(100点)。上位10〜20種類に集中投資せよ。",
        "自信が高い組み合わせほど多くの行を出力し、枚数を表現せよ（同じ組み合わせを繰り返す=複数枚購入）。",
        "「-」区切り1行1枚。説明不要。最大100行。",
        "",
        f"レース: {race['venue']} R{race['race_no']} {race['date']}",
    ]
    for e in race["entries"]:
        n = e["national"]
        lines.append(
            f"{e['boat']}号艇: {e['name']}({e['class']}) 勝率{n['win_rate']:.1f}% 3連率{n['3ren_rate']:.1f}%"
        )
    lines.append("")
    lines.append("オッズ上位15組:")
    for o in race.get("odds_3t", [])[:15]:
        lines.append(f"  {o['combo']}: {o['odds']:.0f}倍")
    lines.append("")
    lines.append("出力: 的中しそうな上位10〜20種を、自信が高い順に多く繰り返せ。")
    lines.append("例: 1-2-3 が最も自信あり→5行。2-1-3 が次→3行。計100行以内。")
    return "\n".join(lines)


def _build_box(race):
    """ボックス買い: 3-4艇選んでボックス + 流し"""
    lines = [
        "ボートレース三連単予想。1万円(100点)。",
        "まず有力な3〜4艇を選び、そのボックス買いをせよ。",
        "次に、その有力艇を軸にした流し（1着固定、2-3着に他艇）を買え。",
        "各買い目の枚数は、自信に応じて行の重複回数で表現せよ。",
        "「-」区切り1行1枚。説明不要。最大100行。",
        "",
        f"レース: {race['venue']} R{race['race_no']} {race['date']}",
    ]
    for e in race["entries"]:
        n = e["national"]
        l = e["local"]
        lines.append(
            f"{e['boat']}号艇: {e['name']}({e['class']}) "
            f"全国勝率{n['win_rate']:.1f}% 3連率{n['3ren_rate']:.1f}% "
            f"当地3連率{l['3ren_rate']:.1f}%"
        )
    lines.append("")
    lines.append("オッズ上位16組:")
    for o in race.get("odds_3t", [])[:16]:
        lines.append(f"  {o['combo']}: {o['odds']:.0f}倍")
    lines.append("")
    lines.append("戦略指示:")
    lines.append("1. まず有力3〜4艇のボックス全通りを出力")
    lines.append("2. 次に軸1着固定×流しを出力")
    lines.append("3. 行の重複回数で購入枚数を表現（自信あり=多め）")
    return "\n".join(lines)


def _build_ev(race):
    """期待値重視: オッズから割安な組み合わせを探す"""
    lines = [
        "ボートレース三連単予想。1万円(100点)。",
        "オッズと勝率から期待値を推定し、割安（期待値が高い）な組み合わせに集中投資せよ。",
        "人気上位（低オッズ）に偏らず、中穴(20〜80倍)で割安な組み合わせを狙え。",
        "各組み合わせの購入枚数は行の重複回数で表現せよ。",
        "「-」区切り1行1枚。説明不要。最大100行。",
        "",
        f"レース: {race['venue']} R{race['race_no']} {race['date']}",
    ]
    for e in race["entries"]:
        n = e["national"]
        m = e["motor"]
        lines.append(
            f"{e['boat']}号艇: {e['name']}({e['class']}) 勝率{n['win_rate']:.1f}% "
            f"3連率{n['3ren_rate']:.1f}% モーター{m['no']}番(2連率{m['2ren_rate']:.1f}%)"
        )
    lines.append("")
    lines.append("全オッズ上位40組（人気順）:")
    for o in race.get("odds_3t", [])[:40]:
        lines.append(f"  {o['combo']}: {o['odds']:.0f}倍")
    lines.append("")
    lines.append("指針: 人気1〜3位(5〜20倍)に3割、中穴(20〜80倍)に5割、大穴(80倍〜)に2割を目安に配分。")
    return "\n".join(lines)


# ── opencode call ────────────────────────────────────────────────

def call_opencode(prompt, timeout=300):
    result = subprocess.run(
        ["opencode", "run", "--dangerously-skip-permissions",
         "--dir", "/tmp", "--pure"],
        input=prompt, capture_output=True, text=True, timeout=timeout,
    )
    return result.stdout


def parse_predictions(text):
    text = ANSI_RE.sub("", text)
    preds = []
    for line in text.split("\n"):
        line = line.strip()
        if re.match(r"^\d-\d-\d$", line):
            preds.append(line)
    return preds[:100]


def calc_roi(preds, actual, odds):
    """Return (hit, cost, payout, profit). preds may have duplicates."""
    count = Counter(preds)
    total_tickets = len(preds)
    cost = total_tickets * 100
    tickets_on_winner = count.get(actual, 0)
    hit = tickets_on_winner > 0
    payout = tickets_on_winner * odds if hit else 0
    profit = payout - cost
    return hit, cost, payout, profit


# ── main ─────────────────────────────────────────────────────────

def run_test(prompt_name, prompt_info, races):
    """Run all races with one prompt."""
    out_dir = f"{RESULT_DIR}/{prompt_name}"
    os.makedirs(out_dir, exist_ok=True)

    print(f"\n{'='*65}")
    print(f"  Prompt: {prompt_name}")
    print(f"  戦略: {prompt_info['desc']}")
    print(f"{'='*65}")

    results = []
    total_cost = 0
    total_payout = 0
    hits = 0

    for i, race in enumerate(races):
        rno = race["race_no"]
        actual = race["result"]["trifecta"]
        odds = race["result"]["trifecta_odds"]
        rid = race["id"]

        print(f"  [{i+1}/10] R{rno} (actual={actual}) ...", end=" ", flush=True)

        try:
            prompt = prompt_info["build"](race)
            output = call_opencode(prompt, timeout=300)
            preds = parse_predictions(output)
            hit, cost, payout, profit = calc_roi(preds, actual, odds)

            unique = len(set(preds))
            status = "HIT" if hit else "MISS"
            print(f"{status} {unique}種{len(preds)}枚 cost={cost:,} ret={payout:,} {profit:+,}",
                  flush=True)

            total_cost += cost
            total_payout += payout
            if hit:
                hits += 1

            results.append({
                "race_id": rid, "actual": actual, "odds": odds,
                "predictions": preds, "unique": unique,
                "hit": hit, "cost": cost, "payout": payout, "profit": profit,
            })

        except subprocess.TimeoutExpired:
            print("TIMEOUT", flush=True)
            results.append({"race_id": rid, "actual": actual, "error": "timeout"})
        except Exception as e:
            print(f"ERROR: {e}", flush=True)
            results.append({"race_id": rid, "actual": actual, "error": str(e)})

    total_profit = total_payout - total_cost
    roi = (total_profit / total_cost * 100) if total_cost > 0 else 0

    summary = {
        "prompt": prompt_name,
        "strategy": prompt_info["desc"],
        "hits": hits,
        "total": len(races),
        "total_cost": total_cost,
        "total_payout": total_payout,
        "total_profit": total_profit,
        "roi": roi,
        "details": results,
    }

    # Save results for this prompt
    with open(f"{out_dir}/results.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    return summary


def main():
    with open(RACES_FILE, encoding="utf-8") as f:
        races = json.load(f)

    print(f"Loaded {len(races)} races")
    print(f"Testing 3 prompts × 10 races = 30 opencode calls")
    print(f"Estimated time: ~15-30 min\n")

    all_summaries = []

    for name, info in PROMPTS.items():
        start = time.time()
        summary = run_test(name, info, races)
        elapsed = time.time() - start

        print(f"\n  --- {name} SUMMARY ---")
        print(f"  的中: {summary['hits']}/{summary['total']}")
        print(f"  総投資: {summary['total_cost']:,}円")
        print(f"  総回収: {summary['total_payout']:,}円")
        print(f"  収支: {summary['total_profit']:+,}円 ({summary['roi']:.1f}%)")
        print(f"  所要時間: {elapsed:.0f}s")

        all_summaries.append(summary)

    # ── Comparison ────────────────────────────────────────────────
    print(f"\n\n{'='*70}")
    print(f"  3プロンプト比較")
    print(f"{'='*70}")
    print(f"  {'戦略':<20} {'的中':>5} {'総投資':>10} {'総回収':>10} {'収支':>12} {'回収率':>8}")
    print(f"  {'-'*67}")

    best = None
    best_profit = float("-inf")
    for s in all_summaries:
        print(f"  {s['prompt']:<20} {s['hits']:>3}/{s['total']:<2} "
              f"{s['total_cost']:>9,}円 {s['total_payout']:>9,}円 "
              f"{s['total_profit']:>+11,}円 {s['roi']:>7.1f}%")
        if s["total_profit"] > best_profit:
            best_profit = s["total_profit"]
            best = s

    print(f"  {'-'*67}")
    if best:
        print(f"  ★ 最適プロンプト: {best['prompt']} (収支 {best['total_profit']:+,}円)")

    # Save comparison
    with open(f"{RESULT_DIR}/comparison.json", "w", encoding="utf-8") as f:
        json.dump(all_summaries, f, ensure_ascii=False, indent=2)

    print(f"\n  Full results → {RESULT_DIR}/")


if __name__ == "__main__":
    main()
