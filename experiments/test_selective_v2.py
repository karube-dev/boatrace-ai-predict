#!/usr/bin/env python3
"""Selective strategy v2: AI holistic judgment, SKIP encouraged."""

import json, subprocess, re, os

DATA_DIR = "/tmp/opencode/boatrace/data"
RESULT_DIR = f"{DATA_DIR}/test_selective_v2"
os.makedirs(RESULT_DIR, exist_ok=True)
ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")

with open(f"{DATA_DIR}/races.json") as f:
    races = json.load(f)


def build_prompt(race):
    return f"""ボートレース三連単。予算1万円。以下の手順で判断せよ。

【Step1: レースの読みやすさを判定】
出走表・オッズ・選手の実力を総合的に見て、このレースは「固い（有力筋が明確で読みやすい）」「荒れる（混戦で読みづらい）」「自信なし（どちらとも言えない）」のいずれか判定せよ。
- 1着候補が2-3艇に絞れ、上位人気の組み合わせがそのまま決まりそう → 固い
- どの艇も一長一短で、オッズ上位が信頼できない → 荒れる
- 判断に自信が持てない → 自信なし

【Step2: 戦略実行】
- 固い場合: 有力3-4艇のボックスを中心に、最大10点。自信度順に金額を厚く配分せよ。
- 荒れる場合: オッズ20-80倍の範囲から割安な中穴を最大8点選び、均等配分せよ。
- 自信なしの場合: 「SKIP」とのみ出力し、そのレースは見送れ。無理に買うな。

【レース情報】
レース場: {race['venue']}  R{race['race_no']}  {race['date']}  {race['grade']}

【出場選手】
{chr(10).join(f"{e['boat']}号艇: {e['name']}({e['class']}, {e['age']}歳) 全国勝率{e['national']['win_rate']:.1f}% 3連率{e['national']['3ren_rate']:.1f}% 当地3連率{e['local']['3ren_rate']:.1f}% モーター{e['motor']['no']}番" for e in race['entries'])}

【3連単オッズ 上位20組】
{chr(10).join(f"  {o['combo']}: {o['odds']:.0f}倍" for o in race.get('odds_3t', [])[:20])}

【出力形式】
1行目: 「固い」「荒れる」「SKIP」のいずれか
2行目以降: 「艇番 金額(円)」形式（SKIP時は不要）
合計金額は1万円以内。
説明不要。

例:
固い
1-2-3 4000
1-3-2 3000
2-1-3 3000"""


def call_opencode(prompt, timeout=300):
    return subprocess.run(
        ["opencode", "run", "--dangerously-skip-permissions", "--dir", "/tmp", "--pure"],
        input=prompt, capture_output=True, text=True, timeout=timeout,
    ).stdout


def parse_output(text):
    text = ANSI_RE.sub("", text)
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    decision = None
    bets = []
    for line in lines:
        if line in ("固い", "荒れる", "SKIP"):
            if decision is None:
                decision = line
            continue
        m = re.match(r"(\d-\d-\d)\s+(\d+)", line)
        if m:
            bets.append((m.group(1), int(m.group(2))))
    return decision, bets


def main():
    print("=" * 85)
    print("  選択型 v2 (AI総合判断 / SKIP積極活用)")
    print("=" * 85)
    print(f"  {'R':<4} {'結果':>6} {'配当':>8}  {'判定':>6} {'買目':>5} {'投資':>8} {'回収':>10} {'収支':>10}")
    print(f"  {'-'*81}")

    total_cost = total_payout = skip_count = bet_count = hits = 0

    for race in races:
        rno = race["race_no"]
        actual = race["result"]["trifecta"]
        odds = race["result"]["trifecta_odds"]

        print(f"  R{rno:<3} {actual:>6} {odds:>7,}円 ...", end=" ", flush=True)

        try:
            prompt = build_prompt(race)
            output = call_opencode(prompt)
            decision, bets = parse_output(output)

            if not decision:
                print("parse err", flush=True)
                continue

            if decision == "SKIP" or not bets:
                skip_count += 1
                print(f"SKIP", flush=True)
                continue

            bet_count += 1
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
            if hit:
                hits += 1

            status = "✓" if hit else "✗"
            print(f"{decision:<5} {len(bets)}点 cost={cost:,} ret={payout:,} {profit:+,}", flush=True)

        except subprocess.TimeoutExpired:
            print("TIMEOUT", flush=True)

    profit = total_payout - total_cost
    roi = (profit / total_cost * 100) if total_cost > 0 else 0
    saved = skip_count * 10000

    print(f"  {'-'*81}")
    print(f"  参加 {bet_count}レース / SKIP {skip_count}レース / TIMEOUT {10-bet_count-skip_count}")
    print(f"  投資 {total_cost:>8,}円  回収 {total_payout:>10,}円  収支 {profit:>+9,}円 ({roi:+.1f}%)")
    print(f"  SKIPにより {saved:,}円 の損失回避")
    print(f"  的中 {hits}/{bet_count} (参加レース中)")
    print("=" * 85)


if __name__ == "__main__":
    main()
