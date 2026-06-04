# Customer Insight & Strategic Retention Analysis

A production-grade, end-to-end analytics pipeline built to transform 3,900 raw customer transaction records (18 columns) into bias-free, executive-ready strategic intelligence. The pipeline covers data sanitization, advanced feature engineering with demographic de-biasing, dual loyalty scoring with statistical validation, rule-based customer segmentation, dynamic scorecard generation, SQLite-based multi-dimensional querying, and a clean deliverable system.

---

## 🚀 Project Status

| Phase | Description | Status |
|---|---|---|
| **Phase 1** | Context & Strategy Definition — Product and demographic analytics plan | ✅ Complete |
| **Phase 2** | Global Data Ingestion & Sanitization — String normalization, silent-buyer imputation | ✅ Complete |
| **Phase 3** | Advanced Feature Engineering — 39 engineered features, demographic bias resolved | ✅ Complete |
| **Phase 4** | Dual Loyalty Scoring — Model A (Value-Based) vs Model B (Behavioral) with statistical comparison | ✅ Complete |
| **Phase 5** | Customer Segmentation — 6 rule-based segments with business rationale | ✅ Complete |
| **Phase 6** | Dynamic Scorecard Generation — `Product_Scorecard.csv` + `Customer_Scorecard.csv` (no hardcoding) | ✅ Complete |
| **Phase 7** | SQL Analytical Layer — `Enhanced_Query_Layer.sql` with 11 strategic queries (Q0–Q10) | ✅ Complete |

---

## 📐 Dataset Overview

| Property | Value |
|---|---|
| Raw Shape | 3,900 rows × 18 columns |
| Missing Ratings Strategy | `NaN → 0` ("Silent Buyer" — purchased but did not review) |
| String Normalization | All categorical columns: `.strip().lower()` to prevent groupby/SQL key mismatches |
| Engineered Features | 39 new columns across 7 feature families |
| Total Output Columns | 57 |

---

## 🔧 Feature Engineering — Complete Inventory (39 Features)

> Every feature was built to answer a specific real-world business question. No vanity metrics.

### 1. Market Mechanics (Original)

| Feature | Formula / Logic | Business Purpose |
|---|---|---|
| `freq_multiplier` | `weekly=52, bi-weekly=26, fortnightly=26, monthly=12, quarterly=4, annually=1` | Converts qualitative purchase frequency into a numeric annualizer |
| `Annual_Spend` | `Purchase Amount (USD) × freq_multiplier` | Annualizes raw transaction value into a cash-flow yield per customer |
| `is_incentivized` | `1 if (Discount Applied == 'yes') OR (Promo Code Used == 'yes') else 0` | Isolates whether a transaction was organically motivated or subsidy-driven |
| `is_express_shipping` | `1 if Shipping Type in ['express', 'next day air', '2-day shipping'] else 0` | Measures urgency signal and premium service elasticity |

### 2. Entity / Customer Mechanics (Original)

| Feature | Formula / Logic | Business Purpose |
|---|---|---|
| `True_Lifetime_Value` | `(global_avg_spend × Previous Purchases) + Purchase Amount` | Statistically sound cumulative LTV estimate |
| `Age_Group` | `pd.cut(Age, bins=[18,25,41,56,100])` → Gen Z, Millennial, Gen X, Seniors | Generational segmentation for cohort analysis |
| `Relative_Loyalty` | `Previous Purchases / Generational Median Purchases` | **Bias-corrected loyalty** benchmarked against peer group |
| `Value_Segment` | Quantile-based on `Annual_Spend`: Budget (Q0–Q25), Standard (Q25–Q75), Premium (Q75–Q90), VIP (Q90+) | Revenue tier segmentation |
| `Tenure_Segment` | `Veteran` if Previous Purchases ≥ cohort median, else `Newcomer` | Peer-cohort maturity classification |

### 3. NEW: Customer Value Features

| Feature | Formula / Logic | Business Purpose |
|---|---|---|
| `Revenue_Per_Purchase` | `Purchase Amount / max(Previous Purchases, 1)` | Average transaction quality — higher = consistently buys at higher price points |
| `Spend_Intensity` | `Annual_Spend / median(Annual_Spend)` | Normalized spend ratio: >1 = above-median spender |
| `Value_Consistency` | Std dev of Purchase Amount within frequency band | Spending predictability — low std = reliable forecasting |

### 4. NEW: Promo Dependency Features

| Feature | Formula / Logic | Business Purpose |
|---|---|---|
| `Promo_Dependency_Score` | `(Discount Applied == 'yes') + (Promo Code Used == 'yes')` → 0/1/2 | Intensity of promotional reliance |
| `is_double_incentivized` | `1 if Promo_Dependency_Score == 2` | Detects "promo-stackers" — maximum dependency signal |
| `Organic_Buyer` | `1 if is_incentivized == 0` | True full-price buyers — brand's most sustainable revenue source |

### 5. NEW: Satisfaction / Quality Proxy

| Feature | Formula / Logic | Business Purpose |
|---|---|---|
| `Satisfaction_Tier` | Rating 0=Silent, 1-2=Dissatisfied, 2.1-3.5=Neutral, 3.6-5=Satisfied | Business-friendly sentiment buckets |
| `Rating_vs_Category_Avg` | `Review Rating - category_avg_rating` | Relative satisfaction within product category |
| `is_promoter` | `1 if Review Rating >= 4.0` | NPS proxy — likely to recommend |
| `is_detractor` | `1 if 0 < Review Rating <= 2.0` | NPS proxy — actively dissatisfied |
| `is_silent_discount` | `1 if Rating == 0 AND is_incentivized == 1` | Took promo, left no review — churn risk signal |

### 6. NEW: Purchase Breadth

| Feature | Formula / Logic | Business Purpose |
|---|---|---|
| `Category_Breadth` | Unique categories per Customer ID | Cross-category engagement |
| `Size_Diversity` | Unique sizes per Customer ID | Purchase experimentation signal |

### 7. NEW: Payment & Shipping Behavior

| Feature | Formula / Logic | Business Purpose |
|---|---|---|
| `Payment_Risk_Score` | Cash=2, Bank Transfer=1, Card/Digital=0 | Transaction risk scoring |
| `Shipping_Premium` | `1 if express/next day/2-day` | Willingness to pay for speed |
| `Convenience_Score` | `Shipping_Premium + is_tech_pay` (0-2) | Composite convenience orientation |
| `is_tech_pay` | `1 if PayPal or Venmo` | Digital payment adoption |
| `is_credit_card` | `1 if credit card` | Traditional payment adoption |

### 8. NEW: Geography

| Feature | Formula / Logic | Business Purpose |
|---|---|---|
| `Region` | US Census regions: Northeast, Midwest, South, West | Macro-geographic segmentation |
| `State_Customer_Density` | Customer count per state | Market concentration |

### 9. NEW: Customer Maturity Proxy

| Feature | Formula / Logic | Business Purpose |
|---|---|---|
| `Purchase_Velocity` | `Previous Purchases / max(Age - 18, 1)` | Engagement rate per year of adult life |
| `Maturity_Score` | `0.5 × norm(Prev Purch) + 0.25 × Subscription + 0.25 × freq_rank` | Composite relationship maturity |

---

## 🎯 Dual Loyalty Scoring — Model A vs Model B

### Model A: Value-Based Loyalty (0-100)
Weights: Annual_Spend percentile (30%) + Previous Purchases percentile (25%) + Review Rating (15%) + Subscription (10%) + Promo penalty (20%)

### Model B: Behavioral Loyalty (0-100)
Weights: Relative_Loyalty percentile (30%) + Organic_Buyer (20%) + Satisfaction_Tier (15%) + Convenience_Score (10%) + Purchase_Velocity (15%) + Silent discount inverse (10%)

### Head-to-Head Comparison

| Metric | Model A | Model B |
|---|---|---|
| Top Decile Avg LTV | $2,443 | **$2,655** |
| Top Decile Promo Dependency % | 8.72% | **0.0%** |
| Top Decile Organic Buyer % | 91.28% | **100.0%** |
| Top Decile Avg Review Rating | 4.03 | **4.04** |
| Spearman Correlation (A vs B) | 0.6907 | 0.6907 |

> **WINNER: Model B (Behavioral)** — Its top decile has higher LTV ($2,655 vs $2,443) AND 100% organic buyers (zero promo dependency). Model B identifies genuinely engaged customers who buy on brand strength alone.

---

## 👥 Customer Segmentation (6 Segments)

| Segment | Count | % of Total | Avg LTV | Avg Loyalty | Organic % | Action |
|---|---|---|---|---|---|---|
| **VIP Loyalist** | 299 | 7.7% | $2,220 | 80.5 | 100% | White-glove retention — no discounts needed |
| **Rising Star** | 547 | 14.0% | $1,706 | 71.1 | 64% | Invest in growth — subscription incentives, referrals |
| **Stable Core** | 1,794 | 46.0% | $1,651 | 64.8 | 75% | Maintain — optimize experience, test upgrades |
| **High-Value At-Risk** | 415 | 10.6% | $1,648 | 50.5 | 0% | Urgent: transition from discounts to loyalty perks |
| **Underserved Potential** | 227 | 5.8% | $1,510 | 70.4 | 100% | Upsell — these customers love the brand but spend little |
| **Promo-Dependent** | 618 | 15.8% | $899 | 38.8 | 0% | Gradual promo sunset — test value-add replacements |

---

## 📈 SQL Query Layer — 11 Strategic Queries (Enhanced)

| Query | Business Question | Key SQL Technique |
|---|---|---|
| **Q0** | Which loyalty model better separates customers by LTV? | `NTILE(10)` deciling |
| **Q1** | What differentiates high-value from low-value customers? | CTE + CASE profile interpretation |
| **Q2** | How does behavior change as customers mature? | Purchase band segmentation |
| **Q3** | Which categories peak in which seasons? | `RANK() OVER (PARTITION BY)` |
| **Q4** | Where does the brand have organic vs discount-driven demand? | Regional + state drill-down |
| **Q5** | How much LTV is lost to over-discounting (promo tax)? | Organic vs incentivized comparison |
| **Q6** | Executive summary: where does revenue sit across segments? | Revenue share calculations |
| **Q7** | Which segments can safely lose discounts? | Multi-criteria sunset phasing |
| **Q8** | What does the ideal customer look like? | Intersection filtering + profiling |
| **Q9** | Revenue concentration pyramid | Cumulative window sums |
| **Q10** | Which categories acquire vs retain? | Newcomer/Veteran conditional splits |

---

## 📊 Product & Customer Scorecards

### Product Scorecard (26 Products)
Dynamic detection of worst-performing sizes and peak seasons per product — no hardcoded assumptions.

### Customer Scorecard (4 Cohorts)
Generational cohort metrics: retention propensity, silent discount ratio, organic premium delta, tech payment adoption, VIP revenue share.

---

## 📂 Deliverables & Workspace Structure

| File | Description |
|---|---|
| 📓 `enhanced_pipeline.py` | **Enhanced** end-to-end pipeline: audit → features → loyalty scoring → segmentation |
| 📓 `run_pipeline.py` | Original pipeline: sanitization → feature engineering → scorecards → SQL execution |
| 📝 `Enhanced_Query_Layer.sql` | 11 analytical queries with CTEs, window functions, classifications |
| 📝 `Query_Layer.sql` | Original 8-query SQL file |
| 📊 `Engineered_Dataset.csv` | Full 57-column engineered dataset |
| 📊 `Loyalty_Model_Comparison.csv` | Model A vs B head-to-head metrics |
| 📊 `Segment_Summary.csv` | 6-segment scorecard |
| 📊 `Data_Audit_Report.csv` | Quality audit findings |
| 📊 `Product_Scorecard.csv` | 26-row product performance table |
| 📊 `Customer_Scorecard.csv` | 4-row cohort behavioral table |
| 📊 `Dataset.csv` | Source data — 3,900 customer transaction records |

---

## 🛠️ Tech Stack

- **Python 3** — Pandas, NumPy, SciPy for data engineering and statistical testing
- **SQLite** (in-memory via `sqlite3`) — analytical query layer
- **SQL** — CTEs, window functions (`NTILE`, `RANK`, `SUM OVER`), conditional aggregations, cross-joins
- **CSV** — scorecard persistence for Power BI / Tableau ingestion

---

## ⚙️ Quick Start & Execution Guide

### 1. Prerequisites & Environment Setup
The pipeline is built on Python 3 and requires standard data analysis libraries. Ensure you have the following packages installed:
```bash
pip install pandas numpy scipy
```

### 2. Execution Flow
Below is the structural flow of the analytics pipeline:
```text
[Raw Dataset.csv] ──> [Data Audit & Quality Checks]
                             │
                             ▼
                 [Advanced Feature Engineering] ──> (Produces 39 Features / 57 Total Columns)
                             │
                             ▼
                 [Dual Loyalty Model Scoring] ──> (Spearman Rank Correlation Lift Test)
                             │
                             ▼
                 [Rule-based Segmentation] ──> (VIP, Rising Star, Stable Core, etc.)
                             │
                             ├─> Save CSV Deliverables:
                             │   ├── Engineered_Dataset.csv
                             │   ├── Loyalty_Model_Comparison.csv
                             │   ├── Segment_Summary.csv
                             │   └── Data_Audit_Report.csv
                             │
                             ▼
                 [SQLite In-Memory Database] ──> [Strategic SQL Query Layer (Q0–Q10)]
```

### 3. Running the Pipeline
Run the enhanced production pipeline script to execute the data audit, advanced feature engineering, loyalty model selection, and save the segment & comparative deliverables:
```bash
python enhanced_pipeline.py
```

To run the original pipeline and output the specific SQL query results (Q0–Q3) to the `SQL_Results/` directory:
```bash
python run_pipeline.py
```

### 4. Running the Jupyter Notebook
For interactive analysis, visualisations, and inline execution of the SQL analytics layer, you can run the Jupyter Notebook:
1. (Optional) Patch the notebook for CP1252-safe configurations on Windows systems:
   ```bash
   python patch_notebook.py
   ```
2. Open and run all cells in [Final_Data_Pipeline.ipynb](file:///Users/aniketmandal06/Desktop/SQL/Final_Data_Pipeline.ipynb).

### 5. Querying the SQL Analytical Layer
The [Enhanced_Query_Layer.sql](file:///Users/aniketmandal06/Desktop/SQL/Enhanced_Query_Layer.sql) file contains 11 comprehensive SQL queries (Q0 to Q10) designed for SQLite. You can execute these against the generated `Engineered_Dataset.csv` using any database viewer (e.g., DBeaver, SQLite Studio) or programmatically via Python:

```python
import sqlite3
import pandas as pd

# Load engineered data
df = pd.read_csv("Engineered_Dataset.csv")

# Create SQLite database
conn = sqlite3.connect(":memory:")
df.to_sql("master_data", conn, index=False, if_exists="replace")

# Example: Run Query 1 (High-Value vs Low-Value Profile)
query_q1 = """
SELECT Value_Segment, COUNT(*) as Count, ROUND(AVG(True_Lifetime_Value), 2) as Avg_LTV
FROM master_data
GROUP BY Value_Segment;
"""
print(pd.read_sql_query(query_q1, conn))
conn.close()
```

---


## 🔑 Key Findings

1. **No Organic Fortress**: Every US state shows >23% promotional dependency — the brand is systematically training customers to expect discounts
2. **Age Bias Resolved**: Relative_Loyalty correction reveals Gen Z customers are the most engaged per year of adult life despite appearing low in raw purchase counts
3. **Behavioral Loyalty Wins**: Model B's top decile has 100% organic buyers and $2,655 avg LTV — vs Model A's 91% organic and $2,443 LTV
4. **VIP Loyalists (7.7%)** are the brand's crown jewels — high spend, high loyalty, zero promo dependency
5. **High-Value At-Risk (10.6%)** spend as much as VIPs but are 100% promo-dependent — urgent sunset candidates
6. **Promo-Dependent (15.8%)** have the lowest LTV ($899) and zero organic buying — margin destroyers
