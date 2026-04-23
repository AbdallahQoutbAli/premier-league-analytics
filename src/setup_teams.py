"""
verify_teams.py - 2025/2026 Premier League
==========================================
شغّله لوكالي - بيفتح كل URL في المتصفح العادي
اضغط Enter لو صح، اكتب الـ ID الصح لو غلط

Usage:  python verify_teams.py
"""

import webbrowser
import time

# ✅ = confirmed | ⚠️ = needs verify
TEAMS_TO_VERIFY = {
    "Arsenal":          {"id": 13,  "slug": "England-Arsenal"},           # ✅
    "Aston Villa":      {"id": 24,  "slug": "England-Aston-Villa"},       # ✅ corrected
    "Bournemouth":      {"id": 183, "slug": "England-Bournemouth"},       # ✅ corrected
    "Brentford":        {"id": 189, "slug": "England-Brentford"},         # ✅
    "Brighton":         {"id": 211, "slug": "England-Brighton"},          # ✅
    "Burnley":          {"id": 0,   "slug": "England-Burnley"},           # ⚠️ NEW
    "Chelsea":          {"id": 15,  "slug": "England-Chelsea"},           # ✅ corrected
    "Crystal Palace":   {"id": 162, "slug": "England-Crystal-Palace"},    # ✅
    "Everton":          {"id": 31,  "slug": "England-Everton"},           # ✅ corrected
    "Fulham":           {"id": 170, "slug": "England-Fulham"},            # ✅ corrected
    "Leeds":            {"id": 0,   "slug": "England-Leeds-United"},      # ⚠️ NEW
    "Liverpool":        {"id": 26,  "slug": "England-Liverpool"},         # ⚠️ verify
    "Man City":         {"id": 167, "slug": "England-Manchester-City"},   # ⚠️ verify
    "Man United":       {"id": 32,  "slug": "England-Manchester-United"}, # ⚠️ verify
    "Newcastle":        {"id": 23,  "slug": "England-Newcastle-United"},  # ⚠️ verify
    "Nottm Forest":     {"id": 174, "slug": "England-Nottingham-Forest"}, # ⚠️ verify
    "Sunderland":       {"id": 0,   "slug": "England-Sunderland"},        # ⚠️ NEW
    "Spurs":            {"id": 30,  "slug": "England-Tottenham-Hotspur"}, # ⚠️ verify
    "West Ham":         {"id": 37,  "slug": "England-West-Ham"},          # ⚠️ verify
    "Wolves":           {"id": 38,  "slug": "England-Wolverhampton"},     # ⚠️ verify
}

verified = {}

print("=" * 60)
print("WhoScored Team ID Verifier — 2025/2026 Premier League")
print("Enter = صح | اكتب الـ ID لو غلط | s = skip")
print("=" * 60)

for team_name, info in TEAMS_TO_VERIFY.items():
    if info["id"] == 0:
        # New team — open search page to find ID
        url = f"https://www.whoscored.com/Search/?t={team_name.replace(' ', '+')}"
    else:
        url = f"https://www.whoscored.com/Teams/{info['id']}/Fixtures/{info['slug']}"

    print(f"\n{'─'*50}")
    print(f"Team : {team_name}")
    print(f"ID   : {info['id'] if info['id'] != 0 else '❓ unknown'}")
    print(f"URL  : {url}")

    webbrowser.open(url)
    time.sleep(1)

    answer = input("ID صح؟ → ").strip()

    if answer == "s":
        print(f"  ⏭  Skipped")
        continue
    elif answer == "" and info["id"] != 0:
        verified[team_name] = info
        print(f"  ✅ {team_name} → id={info['id']}")
    else:
        # Extract just the number if user pasted full URL
        import re
        nums = re.findall(r"/teams/(\d+)/", answer.lower())
        if nums:
            new_id = int(nums[0])
        else:
            try:
                new_id = int(answer)
            except ValueError:
                print(f"  ❌ Invalid — skipping")
                continue
        verified[team_name] = {"id": new_id, "slug": info["slug"]}
        print(f"  ✅ {team_name} → id={new_id}")

# ── Write teams.py ────────────────────────────────────────────────────────────

if verified:
    lines = [
        "# Premier League 2025/2026 - WhoScored IDs",
        "# Auto-verified by verify_teams.py",
        "",
        "PREMIER_LEAGUE_TEAMS: dict[str, dict] = {",
    ]
    for name, info in sorted(verified.items()):
        lines.append(f'    {name!r:<20}: {{"id": {info["id"]:<6}, "slug": {info["slug"]!r}}},')
    lines += [
        "}",
        "",
        "SEASONS: dict[str, int] = {",
        '    "2025/2026": 2026,',
        '    "2024/2025": 2025,',
        '    "2023/2024": 2024,',
        '    "2022/2023": 2023,',
        "}",
        "",
    ]
    with open("teams.py", "w") as f:
        f.write("\n".join(lines))

    print(f"\n{'='*50}")
    print(f"✅ teams.py saved — {len(verified)} teams")
    print("Copy to src/ folder then: docker compose restart api dashboard")