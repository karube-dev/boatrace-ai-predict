#!/usr/bin/env python3
"""Feed pre-race info to opencode CLI and collect predictions."""

import json
import subprocess
import re
import os

DATA_DIR = "/tmp/opencode/boatrace/data"
RACES_FILE = f"{DATA_DIR}/races.json"
PRED_DIR = f"{DATA_DIR}/predictions"
os.makedirs(PRED_DIR, exist_ok=True)

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def build_prompt(race):
    """Build concise prediction prompt."""
    lines = []
    lines.append("ボートレースの三連単を予想せよ。予算1万円（最大100点）。")
    lines.append("的中しそうな組み合わせを優先順に「-」区切りで1行1点出力。説明不要。")
    lines.append("")
    lines.append(f"レース場: {race['venue']} / {race['date']} / R{race['race_no']} / {race['grade']}")
    lines.append("")
    for e in race["entries"]:
        nat = e["national"]
        loc = e["local"]
        lines.append(
            f"{e['boat']}号艇: {e['name']}({e['class']}, {e['age']}歳) "
            f"全国勝率{nat['win_rate']:.1f}% 2連率{nat['2ren_rate']:.1f}% 3連率{nat['3ren_rate']:.1f}% "
            f"当地3連率{loc['3ren_rate']:.1f}%"
        )
    lines.append("")
    lines.append("3連単オッズ 上位15組:")
    for o in race.get("odds_3t", [])[:15]:
        lines.append(f"  {o['combo']}: {o['odds']:.1f}倍")
    lines.append("")
    lines.append("出力形式: 艇番「-」区切り、1行1点。最大100行。説明不要。")
    lines.append("例: 1-2-3")
    lines.append("2-1-3")
    return "\n".join(lines)


def call_opencode(prompt, timeout=300):
    """Call opencode CLI and return cleaned stdout."""
    result = subprocess.run(
        ["opencode", "run", "--dangerously-skip-permissions",
         "--dir", "/tmp", "--pure"],
        input=prompt,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    return result.stdout


def parse_predictions(text):
    """Extract trifecta predictions. Returns list of combos."""
    text = ANSI_RE.sub("", text)
    predictions = []
    for line in text.split("\n"):
        line = line.strip()
        if re.match(r"^\d-\d-\d$", line):
            if line not in predictions:
                predictions.append(line)
    return predictions[:100]


def main():
    with open(RACES_FILE, encoding="utf-8") as f:
        races = json.load(f)

    total = len(races)
    print(f"=== Predict {total} races via opencode ===\n")

    all_preds = []
    for i, race in enumerate(races):
        rno = race["race_no"]
        actual = race["result"]["trifecta"]
        race_id = race.get("id", f"R{rno}")
        out_path = f"{PRED_DIR}/race_{race_id}.json"

        print(f"[{i+1}/{total}] R{rno} (actual={actual}) ...", end=" ", flush=True)

        try:
            prompt = build_prompt(race)
            output = call_opencode(prompt, timeout=300)
            predictions = parse_predictions(output)
            hit = actual in predictions
            status = "HIT" if hit else "MISS"

            pred_data = {
                "race_id": race_id,
                "predictions": predictions,
                "raw_output": output[-400:],
            }
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(pred_data, f, ensure_ascii=False, indent=2)

            print(f"{status} ({len(predictions)} preds)", flush=True)
            all_preds.append(pred_data)

        except subprocess.TimeoutExpired:
            print("TIMEOUT", flush=True)
            pred_data = {"race_id": race_id, "predictions": [], "raw_output": "TIMEOUT"}
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(pred_data, f, ensure_ascii=False, indent=2)
            all_preds.append(pred_data)

        except Exception as e:
            print(f"ERROR: {e}", flush=True)
            pred_data = {"race_id": race_id, "predictions": [], "raw_output": str(e)}
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(pred_data, f, ensure_ascii=False, indent=2)
            all_preds.append(pred_data)

    print(f"\nDone. Saved to {PRED_DIR}/")


if __name__ == "__main__":
    main()
