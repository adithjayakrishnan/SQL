"""
patch_notebook.py  --  ASCII-safe version for Windows cp1252
Applies all 5 fixes to Final_Data_Pipeline.ipynb
"""
import json

NOTEBOOK = "Final_Data_Pipeline.ipynb"

with open(NOTEBOOK, "r", encoding="utf-8") as f:
    nb = json.load(f)

cells = nb["cells"]

def source_str(c):
    return "".join(c.get("source", []))

def find_cell(id_=None, frag=None):
    for c in cells:
        if id_ and c.get("id") == id_:
            return c
        if frag and frag in source_str(c):
            return c
    return None

def clear_outputs(cell):
    cell["outputs"] = []
    cell["execution_count"] = None

# -----------------------------------------------------------------------
# FIX 1 + FIX 2 : Feature Engineering cell
# -----------------------------------------------------------------------
fe = find_cell(id_="baa14b8d") or find_cell(frag="freq_mapping")
assert fe, "Could not find Feature Engineering cell"

new_src = []
for line in fe["source"]:
    # FIX 1: bi-weekly 104 -> 26
    line = line.replace("'bi-weekly': 104", "'bi-weekly': 26")
    new_src.append(line)

# FIX 2: inject Tenure_Segment before the final print
tenure_lines = [
    "\n",
    "# Tenure Segmentation (FIX: must live here so column enters master_data)\n",
    "purchase_cohort_median = df.groupby('Age_Group', observed=True)['Previous Purchases'].transform('median')\n",
    "df['Tenure_Segment'] = np.where(df['Previous Purchases'] >= purchase_cohort_median, 'Veteran', 'Newcomer')\n",
]

patched = []
for line in new_src:
    if 'Feature Engineering Complete' in line:
        patched.extend(tenure_lines)
        patched.append(
            "print(f\"Feature Engineering Complete. "
            "Veteran: {(df['Tenure_Segment']=='Veteran').sum()}, "
            "Newcomer: {(df['Tenure_Segment']=='Newcomer').sum()}\")\n"
        )
    else:
        patched.append(line)

fe["source"] = patched
clear_outputs(fe)
print("[OK] FIX 1 - bi-weekly corrected to 26x/year")
print("[OK] FIX 2 - Tenure_Segment injected into Feature Engineering cell")

# -----------------------------------------------------------------------
# FIX 3 : Q2 markdown -- mark as fixed
# -----------------------------------------------------------------------
q2_md = find_cell(frag="Seasonal") or find_cell(frag="Seasons, Categories")
if q2_md and q2_md["cell_type"] == "markdown":
    q2_md["source"] = [
        "### Business Question 2: Seasons, Categories & Tenure\n",
        "**Multi-Layered Logic:** We map `Season` and `Category` against `Tenure_Segment` "
        "(now correctly engineered in Step 2, so this query returns full results). "
        "We also layer in `is_incentivized` to test whether Newcomers only buy during promotions "
        "and Veterans pay full price year-round. "
        "Metrics: Transaction_Volume, Sentiment (Avg Rating), Promo_Reliance_Pct, Revenue_Yield."
    ]
    print("[OK] FIX 3 - Q2 markdown updated to reflect fix")

# -----------------------------------------------------------------------
# FIX 4 : Q3 -- recalibrate to relative promo-addiction tiers
# -----------------------------------------------------------------------
q3 = find_cell(frag="GeoStats") or find_cell(frag="Organic Fortress")
if q3 and q3["cell_type"] == "code":
    q3["source"] = [
        "query_q3 = \"\"\"\n",
        "WITH GeoStats AS (\n",
        "    SELECT\n",
        "        \"Location\",\n",
        "        COUNT(*)                                                             AS Total_Orders,\n",
        "        SUM(CASE WHEN is_incentivized = 0 THEN \"Annual_Spend\" ELSE 0 END)  AS Organic_Revenue,\n",
        "        SUM(\"Annual_Spend\")                                                  AS Total_Revenue,\n",
        "        AVG(\"Review Rating\")                                                 AS Avg_Satisfaction,\n",
        "        AVG(is_incentivized) * 100                                           AS Promo_Addiction_Rate\n",
        "    FROM master_data\n",
        "    GROUP BY \"Location\"\n",
        ")\n",
        "SELECT\n",
        "    \"Location\",\n",
        "    Total_Orders,\n",
        "    ROUND(Promo_Addiction_Rate, 2)               AS Promo_Addiction_Pct,\n",
        "    ROUND(Avg_Satisfaction, 2)                   AS Avg_Satisfaction,\n",
        "    CASE\n",
        "        WHEN Promo_Addiction_Rate <= 35 THEN 'Organic Leaning'\n",
        "        WHEN Promo_Addiction_Rate <= 45 THEN 'Balanced'\n",
        "        ELSE 'Discount Dependent'\n",
        "    END                                          AS Market_Classification\n",
        "FROM GeoStats\n",
        "ORDER BY Promo_Addiction_Rate ASC;\n",
        "\"\"\"\n",
        "display(run_sql(query_q3))\n"
    ]
    clear_outputs(q3)
    print("[OK] FIX 4 - Q3 recalibrated to relative promo-addiction tiers")

# -----------------------------------------------------------------------
# FIX 5 : clear stale outputs on Q0 / Q1 / Q2 code cells
# -----------------------------------------------------------------------
for frag in ["query_loyalty_test", "query_q1", "query_q2"]:
    c = find_cell(frag=frag)
    if c and c["cell_type"] == "code":
        clear_outputs(c)
print("[OK] FIX 5 - stale outputs cleared from Q0/Q1/Q2 cells")

# -----------------------------------------------------------------------
# SAVE
# -----------------------------------------------------------------------
with open(NOTEBOOK, "w", encoding="utf-8") as f:
    json.dump(nb, f, indent=1, ensure_ascii=False)

print("")
print("All fixes applied and saved to", NOTEBOOK)
print("Open the notebook and run all cells top-to-bottom for fresh results.")
