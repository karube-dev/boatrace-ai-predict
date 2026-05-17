#!/usr/bin/env python3
"""Test optimized prompts based on data analysis."""

import json, subprocess, re, os, time

DATA_DIR = "/tmp/opencode/boatrace/data"
RESULT_DIR = f"{DATA_DIR}/test_v2"
os.makedirs(RESULT_DIR, exist_ok=True)
ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")

with open(f"{DATA_DIR}/races.json") as f:
    races = json.load(f)


def build_prompt_X(race):
    """人気圏集中: top12 oddsから5点選抜、上位に厚く"""
    lines = [
        "ボートレース三連単予想。予算1万円。",
        "過去データ分析により、的中の60%はオッズ人気上位12位以内である。",
        "よって、オッズ上位12組の中から最も的中しそうな5点を選び、集中投資せよ。",
        "自信度が高い順に金額を多く配分せよ（合計1万円以内）。",
        "",
        f"レース: {race['venue']} R{race['race_no']} {race['date']}",
    ]
    # Compact entry info
    for e in race["entries"]:
        n = e["national"]
        lines.append(f"{e['boat']}号艇:{e['name']}({e['class']}) 勝率{n['win_rate']:.1f}% 3連率{n['3ren_rate']:.1f}%")
    lines.append("")
    lines.append("オッズ上位12組（この中から選べ）:")
    for o in race.get("odds_3t", [])[:12]:
        lines.append(f"  {o['combo']}: {o['odds']:.0f}倍")
    lines.append("")
    lines.append("【出力形式】「艇番 金額(円)」最大5行。合計1万円以内。説明不要。")
    lines.append("例:")
    lines.append("1-2-3 4000")
    lines.append("1-3-2 3000")
    return "\n".join(lines)


def build_prompt_Y(race):
    """軸1頭流し: 1st固定×残り5艇流し"""
    lines = [
        "ボートレース三連単予想。予算1万円。",
        "まず最も1着になりそうな艇を1つ選び、それを1着固定とした流し買いをせよ。",
        "残り5艇を2・3着に並べた全20通りの中から、的中しそうなものを選び金額配分せよ。",
        "不安な場合は第2の軸艇も検討し、配分に反映せよ。",
        "",
        f"レース: {race['venue']} R{race['race_no']} {race['date']}",
    ]
    for e in race["entries"]:
        n = e["national"]
        l = e["local"]
        m = e["motor"]
        lines.append(
            f"{e['boat']}号艇:{e['name']}({e['class']}) "
            f"勝率{n['win_rate']:.1f}% 3連率{n['3ren_rate']:.1f}% "
            f"当地3連率{l['3ren_rate']:.1f}% モーター{m['no']}番"
        )
    lines.append("")
    lines.append("オッズ上位15組（参考）:")
    for o in race.get("odds_3t", [])[:15]:
        lines.append(f"  {o['combo']}: {o['odds']:.0f}倍")
    lines.append("")
    lines.append("【出力形式】「艇番 金額(円)」最大20行。合計1万円以内。説明不要。")
    lines.append("例:")
    lines.append("1-2-3 1500")
    lines.append("1-3-2 1000")
    return "\n".join(lines)


def call_opencode(prompt, timeout=300):
    return subprocess.run(
        ["opencode", "run", "--dangerously-skip-permissions", "--dir", "/tmp", "--pure"],
        input=prompt, capture_output=True, text=True, timeout=timeout,
    ).stdout


def parse_bets(text):
    text = ANSI_RE.sub("", text)
    bets = []
    for line in text.split("\n"):
        m = re.match(r"^\s*(\d-\d-\d)\s+(\d+)\s*$", line.strip())
        if m:
            bets.append((m.group(1), int(m.group(2))))
    return bets


def run_prompt(name, build_fn, races):
    print(f"\n{'='*70}")
    print(f"  {name}")
    print(f"{'='*70}")
    print(f"  {'R':<4} {'結果':>6} {'配当':>8}  {'買目':>4} {'投資':>8} {'回収':>10} {'収支':>10}")
    print(f"  {'-'*68}")

    total_cost = total_payout = hits = 0
    results = []

    for race in races:
        rno = race["race_no"]
        actual = race["result"]["trifecta"]
        odds = race["result"]["trifecta_odds"]

        print(f"  R{rno:<3} {actual:>6} {odds:>7,}円 ...", end=" ", flush=True)

        try:
            prompt = build_fn(race)
            output = call_opencode(prompt)
            bets = parse_bets(output)

            if not bets:
                print("(no bets)", flush=True)
                continue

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
            top3 = " ".join(f"{c}{a}" for c, a in bets[:3])
            print(f"{status} {len(bets)}点 cost={cost:,} ret={payout:,} {profit:+,}", flush=True)
            results.append({"rno": rno, "bets": bets, "hit": hit, "cost": cost, "payout": payout, "profit": profit})

        except subprocess.TimeoutExpired:
            print("TIMEOUT", flush=True)

    profit = total_payout - total_cost
    roi = (profit / total_cost * 100) if total_cost > 0 else 0

    print(f"  {'-'*68}")
    print(f"  {'':>13}  投資 {total_cost:>8,}円  回収 {total_payout:>10,}円  収支 {profit:>+9,}円 ({roi:+.1f}%)")
    print(f"  {'':>13}  的中 {hits}/{len(races)}")
    return {"name": name, "hits": hits, "cost": total_cost, "payout": total_payout, "profit": profit, "roi": roi}


def main():
    print("=== 改善プロンプト比較 (データ分析に基づく) ===")

    r1 = run_prompt("X_人気圏集中5点", build_prompt_X, races)
    r2 = run_prompt("Y_軸1頭流し", build_prompt_Y, races)

    print(f"\n{'='*70}")
    print(f"  比較")
    print(f"{'='*70}")
    for r in [r1, r2]:
        print(f"  {r['name']:20s}  的中{r['hits']}/{len(races)}  投資{r['cost']:>8,}  回収{r['payout']:>8,}  収支{r['profit']:>+9,} ({r['roi']:+.1f}%)")


if __name__ == "__main__":
    main()
