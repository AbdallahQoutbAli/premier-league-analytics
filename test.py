import requests
import pandas as pd

r = requests.get("http://localhost:8000/events/1903372", timeout=15)
r.raise_for_status()

data = r.json()
df = pd.DataFrame(data)

print(df[df["is_goal"] == True][["minute", "team_id", "player_id", "type_display_name"]])
print("Liverpool goals:", len(df[(df["is_goal"] == True) & (df["team_id"] == 26)]))