#!/usr/bin/env python3
"""Hybrid: Python classifies → AI bets only on 固い races."""

import json, subprocess, re, os

DATA_DIR = "/tmp/opencode/boatrace/data"
RESULT_DIR = f"{DATA_DIR}/test_hybrid"
os.makedirs(RESULT_DIR, exist_ok=True)
ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")

with open(f"{DATA_DIR}/races.json") as f:
    races = json.load(f)


def classify(race):
    """Mechanical classification: True = 固い, False = skip.
    
    Criteria:
    1. 1位オッズ < 10 (clear favorite exists)
    2. 1号艇 全国勝率 >= 4.5%
    3. 上位3艇の勝率格差 <= 5% (competitive at top)
    """
    odds_list = race.get("odds_3t", [])
    if not odds_list:
        return False
    
    top1_odds = odds_list[0]["odds"]
    boat1 = race["entries"][0]
    boat1_wr = boat1["national"]["win_rate"]
    
    all_wr = sorted([e["national"]["win_rate"] for e in race["entries"]], reverse=True)
    top3_spread = all_wr[0] - all_wr[2] if len(all_wr) >= 3 else 99
    
    c1 = top1_odds < 10
    c2 = boat1_wr >= 4.5
    c3 = top3_spread <= 5.0
    
    return c1 and c2 and c3, {
        "top1_odds": top1_odds, "boat1_wr": boat1_wr, "top3_spread": top3_spread,
        "c1": c1, "c2": c2, "c3": c3
    }


def build_bet_prompt(race):
    return f"""ボートレース三連単。予算1万円。このレースは「固い」と判定された。
有力3-4艇のボックスを中心に最大10点。自信度順に金額を厚く配分せよ。

レース: {race['venue']} R{race['race_no']}
{chr(10).join(f"{e['boat']}号艇:{e['name']}({e['class']}) 勝率{e['national']['win_rate']:.1f}% 3連率{e['national']['3ren_rate']:.1f}%" for e in race['entries'])}

上位オッズ:
{chr(10).join(f"  {o['combo']}: {o['odds']:.0f}倍" for o in race.get('odds_3t', [])[:12])}

出力: 「艇番 金額(円)」1行1点。最大10行。合計1万円以内。説明不要。"""


def call_opencode(prompt, timeout=300):
    return subprocess.run(
        ["opencode", "run", "--dangerously-skip-permissions", "--dir", "/tmp", "--pure"],
        input=prompt, capture_output=True, text=True, timeout=timeout,
    ).stdout


def parse_bets(text):
    text = ANSI_RE.sub("", text)
    bets = []
    for line in text.split("\n"):
        m = re.match(r"(\d-\d-\d)\s+(\d+)", line.strip())
        if m:
            bets.append((m.group(1), int(m.group(2))))
    return bets[:10]


def main():
    print("=" * 85)
    print("  ハイブリッド方式 (Python判定 × AI買い目)")
    print("=" * 85)
    print(f"  判定基準: 1位odds<10 AND 1号艇勝率>=4.5% AND 上位3艇格差<=5%")
    print(f"  {'R':<4} {'結果':>6} {'配当':>8} | {'1位odds':>7} {'1号勝率':>7} {'格差':>5} | {'判定':>6} → {'買目':>5} {'投資':>8} {'回収':>10} {'収支':>10}")
    print(f"  {'-'*81}")

    total_cost = total_payout = bet_count = skip_count = hits = 0

    for race in races:
        rno = race["race_no"]
        actual = race["result"]["trifecta"]
        odds = race["result"]["trifecta_odds"]
        is_katai, details = classify(race)
        
        info = f"  R{rno:<3} {actual:>6} {odds:>7,}円 | {details['top1_odds']:>6.0f}倍 {details['boat1_wr']:>6.1f}% {details['top3_spread']:>4.1f}% |"
        
        if not is_katai:
            skip_count += 1
            print(f"{info} SKIP", flush=True)
            continue

        bet_count += 1
        print(f"{info} 参加 ...", end=" ", flush=True)

        try:
            prompt = build_bet_prompt(race)
            output = call_opencode(prompt)
            bets = parse_bets(output)

            cost = sum(b[1] for b in bets)
            payout = 0
            for combo, amount in bets:
                if combo == actual:
                    payout = (amount // 100) * odds
                    break

            hit = payout > 0
            profit = payout - cost
            total_cost += cost
            total_payout += payout
            if hit: hits += 1

            status = "✓" if hit else "✗"
            print(f"{status} {len(bets)}点 cost={cost:,} ret={payout:,} {profit:+,}", flush=True)

        except subprocess.TimeoutExpired:
            print("TIMEOUT", flush=True)

    profit = total_payout - total_cost
    roi = (profit / total_cost * 100) if total_cost > 0 else 0
    saved = skip_count * 10000

    print(f"  {'-'*81}")
    print(f"  参加 {bet_count}レース / SKIP {skip_count}レース")
    print(f"  投資 {total_cost:>8,}円  回収 {total_payout:>10,}円  収支 {profit:>+9,}円 ({roi:+.1f}%)")
    print(f"  SKIP損失回避 {saved:,}円")
    print(f"  的中 {hits}/{bet_count} (参加レース中)")
    print("=" * 85)


if __name__ == "__main__":
    main()
