#!/usr/bin/env python3
"""Parse downloaded HTML files into races.json"""

import re
import json
import os
from bs4 import BeautifulSoup

DATA_DIR = "/tmp/opencode/boatrace/data"


def parse_racer_info(cell_text):
    text = cell_text.replace("\u3000", " ").replace("\n", " ").strip()
    text = re.sub(r"\s+", " ", text)
    m = re.match(r"(\d+)\s*/\s*([AB]\d)\s*(.+?)\s*(\d+)歳\s*/\s*([\d.]+)kg", text)
    if m:
        return {"reg_no": int(m.group(1)), "class": m.group(2),
                "name": m.group(3).strip(), "age": int(m.group(4)),
                "weight": float(m.group(5))}
    m2 = re.match(r"(\d+)\s*/\s*([AB]\d)\s*(.+)", text)
    if m2:
        return {"reg_no": int(m2.group(1)), "class": m2.group(2),
                "name": m2.group(3).strip(), "age": 0, "weight": 0}
    return {"name": text.strip()}


def parse_three_nums(text):
    nums = re.findall(r"[\d.]+", text)
    return tuple(float(n) for n in nums[:3]) if len(nums) >= 3 else (0, 0, 0)


def parse_fls(text):
    m = re.match(r"F(\d+)L(\d+)([\d.]+|-)?", text.strip())
    if m:
        st = m.group(3) or ""
        return int(m.group(1)), int(m.group(2)), float(st) if st and st != "-" else 0.0
    return 0, 0, 0.0


def parse_no_rate(text):
    nums = re.findall(r"[\d.]+", text)
    if len(nums) >= 3:
        return int(float(nums[0])), float(nums[1]), float(nums[2])
    return 0, 0, 0


def parse_entry(html, venue, hd, rno):
    soup = BeautifulSoup(html, "html.parser")
    tables = soup.find_all("table")
    if len(tables) < 2:
        return None
    rows = tables[1].find_all("tr")

    title_el = soup.find("h3", class_="title12")
    title = title_el.get_text(strip=True) if title_el else ""
    grade_el = soup.find("span", class_="rag_grade")
    grade = grade_el.get_text(strip=True) if grade_el else "一般"

    entries = []
    for boat_num in range(1, 7):
        start = 3 + (boat_num - 1) * 4
        if start >= len(rows):
            continue
        cells = rows[start].find_all("td")
        texts = [c.get_text(strip=False) for c in cells]

        racer = parse_racer_info(texts[2]) if len(texts) > 2 else {}
        fls = parse_fls(texts[3]) if len(texts) > 3 else (0, 0, 0)
        nat = parse_three_nums(texts[4]) if len(texts) > 4 else (0, 0, 0)
        loc = parse_three_nums(texts[5]) if len(texts) > 5 else (0, 0, 0)
        mot = parse_no_rate(texts[6]) if len(texts) > 6 else (0, 0, 0)
        bot = parse_no_rate(texts[7]) if len(texts) > 7 else (0, 0, 0)

        entries.append({
            "boat": boat_num,
            "reg_no": racer.get("reg_no", 0),
            "name": racer.get("name", ""),
            "class": racer.get("class", ""),
            "age": racer.get("age", 0),
            "weight": racer.get("weight", 0),
            "F": fls[0], "L": fls[1], "avgST": fls[2],
            "national": {"win_rate": nat[0], "2ren_rate": nat[1], "3ren_rate": nat[2]},
            "local": {"win_rate": loc[0], "2ren_rate": loc[1], "3ren_rate": loc[2]},
            "motor": {"no": mot[0], "2ren_rate": mot[1], "3ren_rate": mot[2]},
            "boat_no": {"no": bot[0], "2ren_rate": bot[1], "3ren_rate": bot[2]},
        })

    return {
        "venue": venue, "date": f"{hd[:4]}-{hd[4:6]}-{hd[6:8]}",
        "race_no": rno, "title": title, "grade": grade, "distance": "1800m",
        "entries": entries,
    }


def parse_odds(html):
    soup = BeautifulSoup(html, "html.parser")
    tables = soup.find_all("table")
    if len(tables) < 2:
        return []
    rows = tables[1].find_all("tr")
    all_odds = []

    for block_idx in range(5):
        triple_row_idx = 1 + block_idx * 4
        if triple_row_idx >= len(rows):
            break
        triple_cells = [c.get_text(strip=True) for c
                        in rows[triple_row_idx].find_all(["td", "th"])]

        for col in range(6):
            first = col + 1
            valid_2nd = [b for b in range(1, 7) if b != first]
            second = valid_2nd[block_idx]

            off3 = col * 3
            if off3 + 2 < len(triple_cells):
                try:
                    b3 = int(triple_cells[off3 + 1])
                    o = float(triple_cells[off3 + 2].replace(",", ""))
                    all_odds.append({"combo": f"{first}-{second}-{b3}", "odds": o})
                except (ValueError, IndexError):
                    pass

            for sub in range(1, 4):
                pr = triple_row_idx + sub
                if pr >= len(rows):
                    break
                pcells = [c.get_text(strip=True) for c
                          in rows[pr].find_all(["td", "th"])]
                off2 = col * 2
                if off2 + 1 < len(pcells):
                    try:
                        b3 = int(pcells[off2])
                        o = float(pcells[off2 + 1].replace(",", ""))
                        all_odds.append({"combo": f"{first}-{second}-{b3}", "odds": o})
                    except (ValueError, IndexError):
                        pass

    all_odds.sort(key=lambda x: x["odds"])
    return all_odds


def parse_result(html):
    soup = BeautifulSoup(html, "html.parser")
    rows = soup.find_all("tr")

    result = {"finish_order": [], "trifecta": "", "trifecta_odds": 0,
              "trifecta_popularity": 0, "trick": ""}

    # Parse finish order from cells
    for row in rows:
        cells = row.find_all(["td", "th"])
        texts = [c.get_text(strip=True) for c in cells]
        if not texts or not texts[0]:
            continue
        rank_map = {"１": 1, "２": 2, "３": 3, "４": 4, "５": 5, "６": 6}
        rank = rank_map.get(texts[0])
        if rank is None and texts[0] in "123456":
            try:
                rank = int(texts[0])
            except ValueError:
                continue
        if rank and len(texts) >= 3:
            result["finish_order"].append({
                "rank": rank, "frame": texts[1] if len(texts) > 1 else "",
                "name": texts[2], "time": texts[3] if len(texts) > 3 else "",
            })

    # Parse payout table - find cells containing specific payout labels
    for row in rows:
        cells = row.find_all(["td", "th"])
        texts = [c.get_text(strip=True) for c in cells]
        if not texts or not texts[0]:
            continue
        if texts[0] == "3連単" and len(texts) >= 3:
            result["trifecta"] = texts[1]
            result["trifecta_odds"] = int(texts[2].replace("¥", "").replace("￥", "").replace(",", ""))
            if len(texts) >= 4 and texts[3]:
                try:
                    result["trifecta_popularity"] = int(texts[3])
                except ValueError:
                    pass

    # Trick
    text = soup.get_text(" ", strip=True)
    m_t = re.search(r"決まり手\s*(\S+)", text)
    if m_t:
        result["trick"] = m_t.group(1)

    return result


def main():
    venue, jcd, hd = "戸田", "02", "20250512"
    races = []

    for rno in range(1, 11):
        entry_path = f"{DATA_DIR}/r{rno}_entry.html"
        result_path = f"{DATA_DIR}/r{rno}_result.html"
        odds_path = f"{DATA_DIR}/r{rno}_odds.html"

        if not all(os.path.exists(p) for p in [entry_path, result_path, odds_path]):
            print(f"R{rno}: missing files, skipping")
            continue

        try:
            with open(entry_path, encoding="utf-8") as f:
                entry = parse_entry(f.read(), venue, hd, rno)
            with open(result_path, encoding="utf-8") as f:
                entry["result"] = parse_result(f.read())
            with open(odds_path, encoding="utf-8") as f:
                entry["odds_3t"] = parse_odds(f.read())

            tri = entry["result"].get("trifecta", "")
            entry["id"] = f"{jcd}_{hd}_R{rno}"
            races.append(entry)
            print(f"R{rno}: {tri or '?'} ({len(entry['odds_3t'])} odds)", flush=True)
        except Exception as e:
            print(f"R{rno}: ERROR - {e}", flush=True)

    print(f"\nTotal: {len(races)} races")

    with open(f"{DATA_DIR}/races.json", "w", encoding="utf-8") as f:
        json.dump(races, f, ensure_ascii=False, indent=2)

    print("Saved to data/races.json")


if __name__ == "__main__":
    main()
