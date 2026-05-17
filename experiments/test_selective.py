#!/usr/bin/env python3
"""Test: AI decides per race whether to bet or skip, and which strategy."""

import json, subprocess, re, os

DATA_DIR = "/tmp/opencode/boatrace/data"
RESULT_DIR = f"{DATA_DIR}/test_selective"
os.makedirs(RESULT_DIR, exist_ok=True)
ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")

with open(f"{DATA_DIR}/races.json") as f:
    races = json.load(f)


def build_prompt(race):
    lines = [
        "ボートレース三連単。予算1万円。以下の判断をせよ。",
        "",
        "【Step1: レース判定】",
        "出走表とオッズを見て、このレースが「固い（有力艇が明確）」か「荒れる（混戦）」か判定せよ。",
        "判定基準: 1号艇の勝率>5%かつオッズ1位が10倍未満なら「固い」。それ以外は「荒れる」。",
        "",
        "【Step2: 戦略選択】",
        "・固いレース→ 有力3-4艇のボックス買い。5-15点に集中。1万円配分。",
        "・荒れるレース→ オッズ30-80倍の中穴から5-10点を選び1万円配分。",
        "・どうしても自信がない→「SKIP」とだけ出力し、そのレースは見送れ。",
        "",
        f"【レース情報】{race['venue']} R{race['race_no']} {race['date']}",
    ]
    for e in race["entries"]:
        n = e["national"]
        m = e["motor"]
        lines.append(
            f"{e['boat']}号艇:{e['name']}({e['class']}) "
            f"勝率{n['win_rate']:.1f}% 3連率{n['3ren_rate']:.1f}% "
            f"モーター{m['no']}番"
        )
    lines.append("")
    lines.append("オッズ上位20組:")
    for o in race.get("odds_3t", [])[:20]:
        lines.append(f"  {o['combo']}: {o['odds']:.0f}倍")
    lines.append("")
    lines.append("【出力】まず1行目に「固い」「荒れる」「SKIP」のいずれかを書け。")
    lines.append("2行目以降に「艇番 金額(円)」形式で買い目を書け。SKIPの場合は2行目以降不要。")
    lines.append("例1: 固い")
    lines.append("1-2-3 4000")
    lines.append("例2: SKIP")
    return "\n".join(lines)


def call_opencode(prompt, timeout=300):
    return subprocess.run(
        ["opencode", "run", "--dangerously-skip-permissions", "--dir", "/tmp", "--pure"],
        input=prompt, capture_output=True, text=True, timeout=timeout,
    ).stdout


def parse_output(text):
    text = ANSI_RE.sub("", text)
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    
    # First non-empty line is the decision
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
    print("=" * 80)
    print("  選択型戦略 (固い→ボックス / 荒れる→中穴 / 自信なし→SKIP)")
    print("=" * 80)
    print(f"  {'R':<4} {'結果':>6} {'配当':>8}  {'判定':>6} {'買目':>5} {'投資':>8} {'回収':>10} {'収支':>10}")
    print(f"  {'-'*76}")

    total_cost = total_payout = hits = bet_races = 0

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
                print("(parse err)", flush=True)
                continue

            if decision == "SKIP" or not bets:
                print(f"SKIP", flush=True)
                continue

            bet_races += 1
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
            buys = " ".join(f"{c}{a}" for c, a in bets[:4])
            print(f"{decision:<5} {len(bets):>3}点 cost={cost:,} ret={payout:,} {profit:+,}  [{buys}]", flush=True)

        except subprocess.TimeoutExpired:
            print("TIMEOUT", flush=True)

    profit = total_payout - total_cost
    roi = (profit / total_cost * 100) if total_cost > 0 else 0

    print(f"  {'-'*76}")
    print(f"  参加 {bet_races}/{len(races)}レース  投資 {total_cost:>8,}円  回収 {total_payout:>10,}円  収支 {profit:>+9,}円 ({roi:+.1f}%)")
    print(f"  的中 {hits}/{bet_races} (参加レース中)")

    if bet_races < len(races):
        saved = (len(races) - bet_races) * 10000
        print(f"  SKIPにより {saved:,}円 の損失回避")

    print("=" * 80)


if __name__ == "__main__":
    main()
