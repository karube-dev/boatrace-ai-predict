#!/usr/bin/env python3
"""Test: max 10 combos + flexible bet amounts."""

import json, subprocess, re, os, time
from collections import Counter

DATA_DIR = "/tmp/opencode/boatrace/data"
RESULT_DIR = f"{DATA_DIR}/test_10points"
os.makedirs(RESULT_DIR, exist_ok=True)

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")

with open(f"{DATA_DIR}/races.json") as f:
    races = json.load(f)


def build_prompt(race):
    lines = [
        "ボートレース三連単予想。予算1万円。最大10点まで選び、各組み合わせに任意の金額を配分せよ。",
        "自信が高い組み合わせほど多く賭け、的中時に利益が最大化するよう配分せよ。",
        "",
        f"レース: {race['venue']} R{race['race_no']} {race['date']}",
        "",
        "【出場選手】",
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
    lines.append("【3連単オッズ 上位20組】")
    for o in race.get("odds_3t", [])[:20]:
        lines.append(f"  {o['combo']}: {o['odds']:.0f}倍")
    lines.append("")
    lines.append("【出力形式】")
    lines.append("「艇番 金額(円)」の形式で1行1点。最大10行。説明不要。")
    lines.append("例:")
    lines.append("1-2-3 3000")
    lines.append("2-1-3 2000")
    lines.append("3-2-1 5000")
    return "\n".join(lines)


def call_opencode(prompt, timeout=300):
    return subprocess.run(
        ["opencode", "run", "--dangerously-skip-permissions", "--dir", "/tmp", "--pure"],
        input=prompt, capture_output=True, text=True, timeout=timeout,
    ).stdout


def parse_bets(text):
    """Parse lines like '1-2-3 3000' → [(combo, amount), ...]"""
    text = ANSI_RE.sub("", text)
    bets = []
    for line in text.split("\n"):
        m = re.match(r"^\s*(\d-\d-\d)\s+(\d+)\s*$", line.strip())
        if m:
            combo = m.group(1)
            amount = int(m.group(2))
            bets.append((combo, amount))
    return bets[:10]


def main():
    print("=" * 75)
    print("  10点制限 × 金額自由配分")
    print("=" * 75)
    print(f"  {'R':<4} {'結果':>6} {'配当':>8}  {'買目':>4} {'投資':>8} {'回収':>10} {'収支':>10}")
    print(f"  {'-'*73}")

    total_cost = 0
    total_payout = 0
    hits = 0

    for i, race in enumerate(races):
        rno = race["race_no"]
        actual = race["result"]["trifecta"]
        odds = race["result"]["trifecta_odds"]
        rid = race["id"]

        print(f"  R{rno:<3} {actual:>6} {odds:>7,}円 ...", end=" ", flush=True)

        try:
            prompt = build_prompt(race)
            output = call_opencode(prompt, timeout=300)
            bets = parse_bets(output)

            if not bets:
                print("(no bets parsed)", flush=True)
                continue

            cost = sum(b[1] for b in bets)
            # Find bet on actual winner
            winner_bet = 0
            for combo, amount in bets:
                if combo == actual:
                    # Payout = (amount / 100) * odds  (odds per 100 yen)
                    winner_bet += amount // 100 * odds
                    break

            payout = winner_bet
            profit = payout - cost
            hit = payout > 0

            total_cost += cost
            total_payout += payout
            if hit:
                hits += 1

            status = "✓" if hit else "✗"
            top3 = ", ".join(f"{c}{a}" for c, a in bets[:3])
            print(f"{status} {len(bets)}点 cost={cost:,} ret={payout:,} {profit:+,}", flush=True)

        except subprocess.TimeoutExpired:
            print("TIMEOUT", flush=True)
        except Exception as e:
            print(f"ERROR: {e}", flush=True)

    profit = total_payout - total_cost
    roi = (profit / total_cost * 100) if total_cost > 0 else 0

    print(f"  {'-'*73}")
    print(f"  {'':>13}  投資 {total_cost:>8,}円  回収 {total_payout:>10,}円  収支 {profit:>+9,}円 ({roi:+.1f}%)")
    print(f"  {'':>13}  的中 {hits}/{len(races)}")
    print("=" * 75)


if __name__ == "__main__":
    main()
