
import os
import json
import random
import gspread
from google.oauth2.service_account import Credentials

STATE_FILE = "sim_state.json"
SHEET_NAME = "Global Bond & State Sim"

def get_initial_state():
    return {
        "day": 0,
        "alert_triggered": {c: False for c in ["US", "JP", "CH", "CN", "DE", "RU", "BR", "UK"]},
        "news": ["Day 0: Global Bond Market & State Economies Initialized."],
        "countries": {
            "US": {"yield": 4.25, "debt_gdp": 122.0, "fx": 1.00, "supply": 1000, "us_held": 680},
            "JP": {"yield": 1.10, "debt_gdp": 255.0, "fx": 152.0, "supply": 800,  "us_held": 155},
            "CH": {"yield": 0.65, "debt_gdp": 38.0,  "fx": 0.88, "supply": 300,  "us_held": 45},
            "CN": {"yield": 2.30, "debt_gdp": 84.0,  "fx": 7.25, "supply": 900,  "us_held": 90},
            "DE": {"yield": 2.40, "debt_gdp": 63.0,  "fx": 0.92, "supply": 600,  "us_held": 110},
            "RU": {"yield": 14.50,"debt_gdp": 21.0,  "fx": 92.0, "supply": 250,  "us_held": 10},
            "BR": {"yield": 11.80,"debt_gdp": 88.0,  "fx": 5.65, "supply": 400,  "us_held": 78},
            "UK": {"yield": 4.10, "debt_gdp": 101.0, "fx": 0.79, "supply": 550,  "us_held": 105},
        },
        "states": {
            "Illinois":   {"pop": 12550000, "tax_rate": 0.0495, "debt_b": 64.0,  "pension_funded": 0.44, "deficit_b": 1.8},
            "California": {"pop": 38965000, "tax_rate": 0.0930, "debt_b": 152.0, "pension_funded": 0.72, "deficit_b": 12.0},
            "Texas":      {"pop": 30503000, "tax_rate": 0.0000, "debt_b": 58.0,  "pension_funded": 0.78, "deficit_b": -2.5},
            "New York":   {"pop": 19571000, "tax_rate": 0.0685, "debt_b": 148.0, "pension_funded": 0.89, "deficit_b": 4.2},
            "Florida":    {"pop": 22610000, "tax_rate": 0.0000, "debt_b": 18.0,  "pension_funded": 0.82, "deficit_b": -1.9},
        }
    }

def connect_sheet():
    creds_dict = json.loads(os.environ["GOOGLE_CREDS"])
    scopes = ["https://googleapis.com", "https://googleapis.com"]
    creds = Credentials.from_service_account_info(creds_dict, scopes=scopes)
    return gspread.authorize(creds).open(SHEET_NAME)

def run_one_day():
    state = json.load(open(STATE_FILE)) if os.path.exists(STATE_FILE) else get_initial_state()
    state["day"] += 1
    day = state["day"]
    sheet = connect_sheet()

    # 1. Pull Admin/BOA Events from Event_Queue tab
    events_tab = sheet.worksheet("Event_Queue")
    records = events_tab.get_all_records()
    for idx, row in enumerate(records, start=2):
        if str(row.get("Status", "")).strip().upper() == "PENDING":
            etype = str(row.get("Type", "")).strip().upper()
            target = str(row.get("Target", "")).strip()
            val = float(row.get("Value", 0) or 0)
            desc = str(row.get("Description", f"{etype} on {target}"))

            if etype == "US_CORP_BUY" and target in state["countries"]:
                state["countries"][target]["us_held"] += val
                state["countries"][target]["fx"] = round(state["countries"][target]["fx"] * 0.992, 3)
            elif etype == "DEFICIT_SHOCK" and target in state["countries"]:
                state["countries"][target]["debt_gdp"] += val
                state["countries"][target]["yield"] += round(val * 0.10, 2)
                state["countries"][target]["fx"] = round(state["countries"][target]["fx"] * 1.015, 3)
            elif etype == "SANCTION_SHOCK" and target in state["countries"]:
                state["countries"][target]["yield"] += val
                state["countries"][target]["fx"] = round(state["countries"][target]["fx"] * 1.05, 3)
            elif etype == "STATE_TAX_HIKE" and target in state["states"]:
                state["states"][target]["tax_rate"] += val
                state["states"][target]["deficit_b"] -= round(val * 80, 2)
            elif etype == "STATE_SPENDING" and target in state["states"]:
                state["states"][target]["deficit_b"] += val

            state["news"].insert(0, f"[Day {day}] EVENT: {desc}")
            events_tab.update_cell(idx, 5, "PROCESSED")

    # 2. Weekly Bond Auctions, Mega-Bank Pricing & >20% Ownership Check
    if day % 7 == 0:
        for code, c in state["countries"].items():
            risk_prem = max(0, (c["debt_gdp"] - 90.0) * 0.015)
            c["yield"] = round(max(0.10, c["yield"] + risk_prem * 0.05 + random.uniform(-0.04, 0.05)), 2)
            c["supply"] += 2
            if code != "US":
                c["fx"] = round(c["fx"] * (1 + random.uniform(-0.004, 0.004)), 3)
            us_pct = (c["us_held"] / c["supply"]) * 100
            if code != "US" and us_pct >= 20.0 and not state["alert_triggered"][code]:
                state["alert_triggered"][code] = True
                state["news"].insert(0, f"[Day {day}] 🚨 ALERT: US investors own {us_pct:.1f}% of {code} bonds! Diplomatic leverage unlocked.")

    # 3. Quarterly State Economy, Migration & Pension Update
    if day % 91 == 0:
        avg_tax = sum(s["tax_rate"] for s in state["states"].values()) / len(state["states"])
        for st_name, s in state["states"].items():
            mig = ((avg_tax - s["tax_rate"]) * 0.12) - ((0.75 - s["pension_funded"]) * 0.002)
            s["pop"] = int(s["pop"] * (1 + mig / 4))
            ret = random.uniform(-0.01, 0.025)
            s["pension_funded"] = round(min(1.05, max(0.20, s["pension_funded"] + ret - (s["deficit_b"] * 0.001))), 3)
            s["debt_b"] = round(s["debt_b"] + (s["deficit_b"] / 4), 2)
        state["news"].insert(0, f"[Day {day}] 📊 Quarterly State Migration & Pension Report Updated.")

    # 4. Push Live Tables to Google Sheets
    yield_rows = [[f"Sim Year {(day // 365) + 1} - Day {day}"], [],
                  ["Country", "10Y Yield (%)", "Debt/GDP (%)", "FX Rate", "US Ownership (%)", "20% Leverage Status"]]
    for code, c in state["countries"].items():
        us_pct = round((c["us_held"] / c["supply"]) * 100, 1)
        status = "DOMESTIC" if code == "US" else ("🚨 >= 20% LEVERAGE" if us_pct >= 20.0 else "Normal")
        yield_rows.append([code, c["yield"], round(c["debt_gdp"], 1), c["fx"], us_pct, status])
    sheet.worksheet("Yields_Overview").clear()
    sheet.worksheet("Yields_Overview").update(range_name="A1", values=yield_rows)

    state_rows = [[f"Sim Year {(day // 365) + 1} - Day {day}"], [],
                  ["State", "Population", "Income Tax (%)", "Public Debt ($B)", "Pension Funded (%)", "Annual Deficit ($B)"]]
    for st_name, s in state["states"].items():
        state_rows.append([st_name, s["pop"], round(s["tax_rate"] * 100, 2), s["debt_b"], round(s["pension_funded"] * 100, 1), s["deficit_b"]])
    sheet.worksheet("States_Overview").clear()
    sheet.worksheet("States_Overview").update(range_name="A1", values=state_rows)

    sheet.worksheet("News_Feed").clear()
    sheet.worksheet("News_Feed").update(range_name="A1", values=[[n] for n in state["news"][:50]])

    json.dump(state, open(STATE_FILE, "w"), indent=2)

if __name__ == "__main__":
    run_one_day()
