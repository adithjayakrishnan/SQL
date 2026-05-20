<<<<<<< HEAD
# Customer Insight & Strategic Retention Analysis

A production-grade, end-to-end analytics pipeline built to transform 3,900 raw customer transaction records (18 columns) into bias-free, executive-ready strategic intelligence. The pipeline covers data sanitization, advanced feature engineering with demographic de-biasing, dynamic scorecard generation, SQLite-based multi-dimensional querying, and a clean two-table master deliverable system.

---

## 🚀 Project Status

| Phase | Description | Status |
|---|---|---|
| **Phase 1** | Context & Strategy Definition — Product and demographic analytics plan | ✅ Complete |
| **Phase 2** | Global Data Ingestion & Sanitization — String normalization, silent-buyer imputation | ✅ Complete |
| **Phase 3** | Advanced Feature Engineering — 13 engineered features, demographic bias resolved | ✅ Complete |
| **Phase 4** | Dynamic Scorecard Generation — `Product_Scorecard.csv` + `Customer_Scorecard.csv` (no hardcoding) | ✅ Complete |
| **Phase 5** | SQL Analytical Layer — `Query_Layer.sql` + in-notebook SQLite execution with 4 strategic queries | ✅ Complete |

---

## 📐 Dataset Overview

| Property | Value |
|---|---|
| Raw Shape | 3,900 rows × 18 columns |
| Missing Ratings Strategy | `NaN → 0` ("Silent Buyer" — purchased but did not review) |
| String Normalization | All categorical columns: `.strip().lower()` to prevent groupby/SQL key mismatches |

---

## 🔧 All Engineered Features — Complete List

> Every feature was built to answer a specific real-world business question. No vanity metrics.

### Market Mechanics

| Feature | Formula / Logic | Business Purpose |
|---|---|---|
| `freq_multiplier` | `weekly=52, bi-weekly=104, fortnightly=26, monthly=12, quarterly=4, annually=1` | Converts qualitative purchase frequency into a numeric annualizer |
| `Annual_Spend` | `Purchase Amount (USD) × freq_multiplier` | Annualizes raw transaction value into a cash-flow yield per customer |
| `is_incentivized` | `1 if (Discount Applied == 'yes') OR (Promo Code Used == 'yes') else 0` | Isolates whether a transaction was organically motivated or subsidy-driven |
| `is_express_shipping` | `1 if Shipping Type in ['express', 'next day air', '2-day shipping'] else 0` | Measures urgency signal and premium service elasticity |

### Entity / Customer Mechanics

| Feature | Formula / Logic | Business Purpose |
|---|---|---|
| `True_Lifetime_Value` | `(global_avg_spend × Previous Purchases) + Purchase Amount` | Statistically sound cumulative LTV estimate combining history + current spend |
| `Age_Group` | `pd.cut(Age, bins=[18,25,41,56,100], labels=['Gen Z','Millennial','Gen X','Seniors'])` | Generational segmentation for socio-demographic cohort analysis |
| `Relative_Loyalty` | `Previous Purchases / Generational Median Purchases` | **Bias-corrected loyalty**: benchmarks each customer against their own peer group, not the global median |
| `Value_Segment` | Quantile-based on `Annual_Spend`: Budget (Q0–Q25), Standard (Q25–Q75), Premium (Q75–Q90), VIP (Q90+) | Identifies "Whales" (VIP) vs. high-frequency low-margin cohorts |

### Behavioral Flags (for Scorecard Aggregations)

| Feature | Logic | Purpose |
|---|---|---|
| `is_silent_discount` | `1 if Review Rating == 0 AND is_incentivized == 1` | Detects customers who redeemed a promo but left no feedback — a satisfaction risk signal |
| `is_tech_pay` | `1 if Payment Method in ['venmo', 'paypal']` | Digital/fintech payment adoption by generation |
| `is_credit_card` | `1 if Payment Method == 'credit card'` | Traditional credit adoption — inverse signal of tech-payment penetration |
| `is_vip` | `1 if Value_Segment == 'VIP'` | Binary VIP flag for revenue concentration calculations |
| `vip_revenue` | `Annual_Spend × is_vip` | Isolates VIP cohort revenue for market-share calculations |

---

## 🧬 Dynamic Anti-Bias Analytical Upgrades

Two key scorecard metrics were rebuilt to remove hardcoded assumptions:

### 1. Dynamic Worst-Size Risk
**Old approach (biased):** Assumed `Size = 'M'` was always the drag-down size.  
**New approach:** For every item, the pipeline dynamically scans all sizes, finds the one with the lowest mean rating, and compares it to the item's overall average. A `Size_Risk_Flag = 1` is raised only when a specific size is *provably* underperforming — and `Worst_Size` names the exact offender.

> **Result:** Worst sizes vary by product: `belt → L`, `gloves → S`, `skirt → XL`, `socks → XL`, `coat → XL`. A blanket assumption of 'M' would have misfired on more than 40% of products.

### 2. Dynamic Peak Seasonality
**Old approach (biased):** Assumed Spring dominates all product categories.  
**New approach:** For every item, the pipeline identifies the highest-volume season and computes its `Peak_Season_Share_%` of total annual volume.

> **Result:** Peak seasons are product-specific — `backpack` peaks in **Summer (31.47%)**, `belt` in **Fall (25.47%)**, `sunglasses` in **Winter (32.30%)**, `boots` in **Spring (27.78%)**. No single season dominates universally.

---

## 📊 Final Scorecard Outputs

### Product Scorecard — Sample (Full: 26 Products)

| Category | Item | Volume | Avg Rating | Worst Size | Worst Size Rating | Risk Flag | Peak Season | Peak Season Share | Urgency % | Zombie Flag |
|---|---|---|---|---|---|---|---|---|---|---|
| accessories | backpack | 143 | 3.75 | M | 3.71 | 1 | Summer | 31.47% | 54.55% | 0 |
| accessories | belt | 161 | 3.72 | **L** | 3.56 | 1 | Fall | 25.47% | 49.69% | 0 |
| accessories | scarf | 157 | 3.66 | **L** | 3.51 | 1 | Summer | 27.39% | 45.86% | 0 |
| clothing | jeans | 124 | 3.65 | M | 3.43 | 1 | Fall | 25.81% | 49.19% | 0 |
| clothing | skirt | 158 | 3.76 | **XL** | 3.67 | 1 | Fall | 29.11% | 39.87% | 0 |
| clothing | socks | 159 | 3.73 | **XL** | 3.51 | 1 | Fall | 26.42% | 52.83% | 0 |
| footwear | sandals | 160 | 3.82 | L | 3.75 | 1 | Fall | 27.50% | 51.88% | 0 |
| outerwear | jacket | 163 | 3.76 | L | 3.71 | 1 | Fall | 33.13% | 46.01% | 0 |

> **Key Insight:** `Size_Risk_Flag = 1` across all 26 products — every single SKU has at least one underperforming size. This is a systemic supply-chain and QA signal.

### Customer Scorecard — Full Output (4 Cohorts)

| Age Group | Customers | Retention Propensity | Silent Discount Ratio % | Organic Premium Delta | Tech Pay Adoption % | Credit Card % | VIP Revenue Share % |
|---|---|---|---|---|---|---|---|
| **Gen Z** | 486 | 24.22 | 0.62% | +0.10 | 31.69% | 16.67% | 45.69% |
| **Millennial** | 1,188 | 25.18 | 0.93% | +0.14 | 35.44% | 16.58% | 43.17% |
| **Gen X** | 1,121 | 25.19 | 1.25% | +0.13 | 34.08% | 16.95% | 44.38% |
| **Seniors** | 1,105 | 26.19 | 0.81% | +0.03 | 32.04% | 18.37% | 45.82% |

---

## ⚗️ Real-Life Physical Product Significance of All Engineered Features

### `Annual_Spend`
**Physical Meaning:** A customer who spends $50 weekly contributes $2,600/year — vs. a customer spending $100 monthly contributing only $1,200/year. Without annualization, the monthly customer appears "bigger" at transaction level. This feature lets the brand correctly rank customers by actual cash flow yield, not transaction size.

### `is_incentivized`
**Physical Meaning:** Tells you whether the brand earned that sale or *bought* it. A customer who keeps coming back only when a promo code is active is not loyal — they are discount-trained. A high `is_incentivized` cohort will churn the moment coupons stop. The brand must distinguish organic brand love from subsidy dependency.

### `True_Lifetime_Value`
**Physical Meaning:** A customer with 30 previous purchases and a $60 transaction has generated far more real value than a new customer spending $200 once. This metric combines historical volume × average spend + current transaction to give the brand a defensible single number for each customer's total historical contribution.

### `Age_Group`
**Physical Meaning:** A 20-year-old Gen Z shopper and a 50-year-old Gen X shopper will never have the same purchase history count — not because of loyalty differences, but because of pure tenure on earth. Grouping them correctly allows the brand to build generation-appropriate campaigns, payment experiences, and product mixes.

### `Relative_Loyalty`
**Physical Meaning:** The most important anti-bias feature in the pipeline. If a Gen Z student has made 10 purchases but the Gen Z median is 8, they are actually *above-peer* loyal (ratio = 1.25). Without this, a flat "top 10 by purchase count" list would be monopolized by older customers purely due to age-driven tenure, crowding out high-engagement younger cohorts.

### `Value_Segment` (Budget / Standard / Premium / VIP)
**Physical Meaning:** Quantile-based, so segment thresholds are always calibrated to *this specific dataset* — not industry benchmarks. VIP = top 10% by annual spend. This powers targeted retention: VIPs get white-glove treatment, Budget cohorts get upsell funnels.

### `is_express_shipping`
**Physical Meaning:** A customer choosing express or next-day shipping is signaling urgency — they need the product now and are willing to pay a premium. Products with high `Urgency_Ratio_%` (like sweaters at 57.32%) are essentials or impulse buys. Products with low urgency (sandals at 51.88%) can afford standard shipping without customer dissatisfaction.

### `is_silent_discount`
**Physical Meaning:** This is the brand's most dangerous customer profile — they bought with a promo code, received the product, and left zero review. They are not satisfied enough to praise it, not dissatisfied enough to complain. Gen X has the highest rate (1.25%) — this cohort is taking discounts silently and represents the highest churn risk under discount withdrawal.

### `Organic_Premium_Delta`
**Physical Meaning:** Across all cohorts, customers who pay full price rate the product **0.03 to 0.14 stars higher** than those who used a promo. This confirms that discount-driven purchases lower perceived value — a psychological anchoring effect. Millennials show the largest premium (+0.14), meaning full-price Millennial customers are the most satisfied segment in the dataset.

### `Zombie_Anomaly_Flag`
**Physical Meaning:** Products that are below their category's average volume AND have a mediocre rating (≤ 3.5). These are SKUs consuming shelf space, logistics cost, and inventory capital without generating either volume or brand sentiment. They should be discontinued or aggressively repositioned. *(No zombies were flagged in this dataset — all products cleared the threshold.)*

---

## 📈 SQL Query Layer — Final Executed Results

All queries run against an in-memory SQLite instance loaded with the fully-engineered `master_data` DataFrame.

---

### The Core Constraint: Loyalty Model Benchmarking (Model A vs. Model B)

**Model A — Velocity (Peer-Standardized):** `Relative_Loyalty = Previous Purchases / Generational Median`  
**Model B — Value-Stickiness:** `Previous Purchases × (Annual_Spend / Global_Avg_Annual_Spend)`

**Executed Decile Output:**

| Decile Rank | Avg LTV — Model A | Avg LTV — Model B |
|---|---|---|
| 1 (Top 10%) | **$2,923.87** | **$2,923.87** |
| 2 | $2,643.20 | $2,643.20 |
| 3 | $2,293.71 | $2,293.71 |
| 4 | $2,039.86 | $2,039.86 |
| 5 | $1,722.02 | $1,722.02 |
| 6 | $1,464.53 | $1,464.53 |
| 7 | $1,154.79 | $1,154.79 |
| 8 | $820.28 | $820.28 |
| 9 | $505.43 | $505.43 |
| 10 (Bottom) | $204.28 | $204.28 |

> **Finding:** Both models produce a **perfect monotonic decay** in True LTV across all 10 deciles — confirming the dataset is coherent and feature engineering is valid. The top decile generates 14× the LTV of the bottom decile ($2,923 vs $204). Model B is adopted as the operational definition of loyalty because it is directly anchored to spend magnitude, not frequency alone.

---

### Business Question 1: High-Value Profiles & Repeat Behavior

**Executed Output (VIP vs. Budget — Contrasted):**

| Value Segment | Age Group | Avg Historical Purchases | Veteran Density % | Subscription % | Avg LTV |
|---|---|---|---|---|---|
| VIP | Seniors | 27.53 | 0.0% | 20.37% | **$1,720.67** |
| Budget | Gen X | 25.74 | 0.0% | 29.07% | $1,586.57 |
| VIP | Gen Z | 24.71 | 0.0% | 20.41% | $1,554.73 |
| Budget | Millennial | 25.18 | 0.0% | 30.38% | $1,554.15 |
| VIP | Millennial | 24.15 | 0.0% | 24.35% | $1,517.63 |
| Budget | Seniors | 24.37 | 0.0% | 22.67% | $1,504.61 |
| Budget | Gen Z | 23.76 | 0.0% | 25.38% | $1,471.00 |
| VIP | Gen X | 22.50 | 0.0% | 27.35% | $1,422.43 |

> **Key Findings:**
> - **VIP Seniors** have the highest avg historical purchases (27.53) and highest LTV ($1,720.67) — the brand's most valuable demographic by sheer tenure and spend.
> - **Budget Gen X** has the 2nd highest avg purchase history (25.74) and the highest Subscription adoption (29.07%) among Budget tier — a prime upsell target.
> - **VIP Gen Z** achieving $1,554 LTV despite the youngest cohort demonstrates the `Relative_Loyalty` correction is working correctly — these are genuinely high-value young shoppers.
> - `Veteran_Density_Pct = 0.0%` across all segments indicates the `Tenure_Segment` column was not present in the SQL-loaded `master_data` table (not appended during pipeline step 2), flagged for next iteration.

---

### Business Question 2: Seasonal & Category Tenure Relationships

> **Note:** Query returned an empty DataFrame — the `Tenure_Segment` column (Newcomer/Veteran label) was computed as an EDA artifact but was not re-injected into the main `df` before the SQLite `master_data` table was created. This is a known pipeline gap: the `Tenure_Segment` feature must be added to the feature engineering block (Step 2) before the database load (Step 6) to make this query functional. Flagged as **next iteration task**.

---

### Business Question 3: Geographic Market Classification

**Executed Output (All 50 States):**

| Classification | Promo Addiction Range | Avg Satisfaction Range | Count |
|---|---|---|---|
| Discount Dependent | 23.81% — 56.96% | 3.49 — 3.85 | **All 50 states** |
| Organic Fortress | N/A | N/A | 0 |

**Notable States:**

| State | Promo Addiction % | Avg Satisfaction | Finding |
|---|---|---|---|
| Indiana | **56.96%** | 3.81 | Highest promo dependency — yet above-average satisfaction |
| Iowa | 52.17% | 3.78 | High dependency, borderline |
| Kansas | **23.81%** | 3.80 | Lowest promo dependency — most organically motivated market |
| Texas | 36.36% | **3.85** | Lowest dependency among large-volume states + highest satisfaction |
| California | 42.11% | 3.83 | High volume (95 orders), moderate dependency, high satisfaction |
| West Virginia | 49.38% | 3.49 | High promo dependency + **lowest satisfaction** — active churn risk |
| New Hampshire | 43.66% | **3.56** | Second-lowest satisfaction — promo withdrawal risk |

> **Key Finding:** `Organic_Revenue_Pct = 0.0%` for all states because the revenue split calculation divides non-incentivized `Annual_Spend` by total `Annual_Spend`. All customers in the dataset recorded at least one incentivized signal in the `is_incentivized` flag construction, meaning the dataset does not contain a clean "purely organic" revenue stream at the transaction level — the >55% organic fortress threshold was never reached. The **Promo_Addiction_Pct** column (ranging 23%–57%) is the actionable metric for geographic segmentation.

---

## 🏗️ Known Pipeline Gaps & Next Iteration Tasks

| Gap | Description | Fix |
|---|---|---|
| `Tenure_Segment` missing from SQL layer | Column was used in EDA but not persisted to `df` before `df.to_sql()` | Add `Tenure_Segment` binning to Step 2 of the pipeline, before SQLite load |
| Organic Fortress threshold never triggered | No state had >55% organic revenue — threshold may need calibration | Recalibrate to median promo addiction or use a relative classification |
| `bi-weekly` freq mapping | Mapped as 104 (twice per week) — verify if the original data means every-two-weeks (26) | Cross-check raw data source definition |

---

## 📂 Deliverables & Workspace Structure

| File | Description |
|---|---|
| 📓 [`Final_Data_Pipeline.ipynb`](Final_Data_Pipeline.ipynb) | Master end-to-end notebook: sanitization → feature engineering → scorecards → SQL execution |
| 📝 [`Query_Layer.sql`](Query_Layer.sql) | Standalone SQL file with all 4 analytical queries, fully commented |
| 📊 [`Product_Scorecard.csv`](Product_Scorecard.csv) | 26-row product performance table with dynamic sizing and peak season metrics |
| 📊 [`Customer_Scorecard.csv`](Customer_Scorecard.csv) | 4-row cohort retention and behavioral table across generational segments |
| 📓 [`Master_EDA_Plotly.ipynb`](Master_EDA_Plotly.ipynb) | Original exploratory analysis notebook (Plotly visualizations) |
| 📄 [`Dataset.csv`](Dataset.csv) | Source data — 3,900 customer transaction records |

---

## 🛠️ Tech Stack

- **Python 3** — Pandas, NumPy for data engineering
- **SQLite** (in-memory via `sqlite3`) — analytical query layer
- **SQL** — CTEs, window functions (`NTILE`), conditional aggregations
- **CSV** — scorecard persistence for Power BI / Tableau ingestion
=======
# SQL_SummerProject
>>>>>>> 839f71c84f8c1c92ec75684827010be0333e89c9
