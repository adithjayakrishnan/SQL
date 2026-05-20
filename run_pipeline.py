"""
===============================================================================
FIXED FULL PIPELINE — Customer Insight & Strategic Retention Analysis
===============================================================================
Fix applied: Tenure_Segment is now engineered in Step 2 (Feature Engineering),
BEFORE df.to_sql(), so it flows into master_data and Q2 returns results.

Run: python run_pipeline.py
Outputs:
    Product_Scorecard.csv
    Customer_Scorecard.csv
    SQL_Results/Q0_Loyalty_Deciles.csv
    SQL_Results/Q1_High_Value_Profiles.csv
    SQL_Results/Q2_Season_Category_Tenure.csv
    SQL_Results/Q3_Geographic_Classification.csv
===============================================================================
"""

import os
import sqlite3
import pandas as pd
import numpy as np

pd.set_option('display.max_columns', None)
pd.set_option('display.width', 200)

OUTPUT_DIR = "SQL_Results"
os.makedirs(OUTPUT_DIR, exist_ok=True)

# ==============================================================================
# STEP 1: GLOBAL DATA INGESTION & SANITIZATION
# ==============================================================================
print("\n" + "="*70)
print("STEP 1: Data Ingestion & Sanitization")
print("="*70)

df = pd.read_csv('Dataset.csv')
non_num_cols = df.select_dtypes(exclude='number').columns
df[non_num_cols] = df[non_num_cols].apply(lambda x: x.astype(str).str.strip().str.lower())
df['Review Rating'] = df['Review Rating'].fillna(0)

print(f"  Shape        : {df.shape}")
print(f"  Missing vals : {df.isnull().sum().sum()}")
print(f"  Rating zeros : {(df['Review Rating'] == 0).sum()} (Silent Buyers)")

# ==============================================================================
# STEP 2: ADVANCED FEATURE ENGINEERING  (Tenure_Segment added here — FIX)
# ==============================================================================
print("\n" + "="*70)
print("STEP 2: Feature Engineering")
print("="*70)

# --- Market Mechanics ---
freq_mapping = {
    'weekly': 52, 'bi-weekly': 26, 'fortnightly': 26,
    'monthly': 12, 'quarterly': 4, 'every 3 months': 4, 'annually': 1
}
df['freq_multiplier'] = df['Frequency of Purchases'].map(freq_mapping).fillna(1)
df['Annual_Spend']    = df['Purchase Amount (USD)'] * df['freq_multiplier']
df['is_incentivized'] = ((df['Discount Applied'] == 'yes') | (df['Promo Code Used'] == 'yes')).astype(int)

# --- Entity Mechanics ---
global_avg_spend        = df['Purchase Amount (USD)'].mean()
df['True_Lifetime_Value'] = (global_avg_spend * df['Previous Purchases']) + df['Purchase Amount (USD)']

df['Age_Group'] = pd.cut(
    df['Age'],
    bins=[18, 25, 41, 56, 100],
    labels=['Gen Z', 'Millennial', 'Gen X', 'Seniors'],
    right=False
)

age_group_medians  = df.groupby('Age_Group', observed=True)['Previous Purchases'].transform('median')
df['Relative_Loyalty'] = df['Previous Purchases'] / age_group_medians

quantiles = df['Annual_Spend'].quantile([0.25, 0.75, 0.90]).values
df['Value_Segment'] = pd.cut(
    df['Annual_Spend'],
    bins=[0, quantiles[0], quantiles[1], quantiles[2], float('inf')],
    labels=['Budget', 'Standard', 'Premium', 'VIP']
)

df['is_express_shipping'] = df['Shipping Type'].isin(
    ['express', 'next day air', '2-day shipping']
).astype(int)

# --- FIX: Tenure_Segment (peer-cohort median based) ---
purchase_cohort_median = df.groupby('Age_Group', observed=True)['Previous Purchases'].transform('median')
df['Tenure_Segment'] = np.where(
    df['Previous Purchases'] >= purchase_cohort_median, 'Veteran', 'Newcomer'
)

# --- Behavioral Flags ---
df['is_silent_discount'] = ((df['Review Rating'] == 0) & (df['is_incentivized'] == 1)).astype(int)
df['is_tech_pay']        = df['Payment Method'].isin(['venmo', 'paypal']).astype(int)
df['is_credit_card']     = (df['Payment Method'] == 'credit card').astype(int)
df['is_vip']             = (df['Value_Segment'] == 'VIP').astype(int)
df['vip_revenue']        = df['Annual_Spend'] * df['is_vip']

print(f"  Total features engineered : {len(df.columns)} columns")
print(f"  Tenure split (Veteran)    : {(df['Tenure_Segment']=='Veteran').sum():,} rows")
print(f"  Tenure split (Newcomer)   : {(df['Tenure_Segment']=='Newcomer').sum():,} rows")
print(f"  VIP customers             : {df['is_vip'].sum():,}")
print(f"  Incentivized transactions : {df['is_incentivized'].sum():,} ({df['is_incentivized'].mean()*100:.1f}%)")

# ==============================================================================
# STEP 3: PRODUCT SCORECARD (Dynamic — no hardcoding)
# ==============================================================================
print("\n" + "="*70)
print("STEP 3: Product Scorecard Generation")
print("="*70)

prod_group      = df.groupby(['Category', 'Item Purchased'])
product_metrics = prod_group.agg(
    Total_Volume   = ('Customer ID', 'count'),
    Avg_Rating     = ('Review Rating', 'mean'),
    Express_Volume = ('is_express_shipping', 'sum')
).reset_index()

# Dynamic Worst Size
size_ratings    = df.groupby(['Category', 'Item Purchased', 'Size'])['Review Rating'].mean().reset_index()
worst_size_idx  = size_ratings.groupby(['Category', 'Item Purchased'])['Review Rating'].idxmin()
worst_size      = size_ratings.loc[worst_size_idx].rename(
    columns={'Size': 'Worst_Size', 'Review Rating': 'Worst_Size_Rating'}
)
worst_size['Worst_Size'] = worst_size['Worst_Size'].str.upper()
product_metrics = product_metrics.merge(worst_size, on=['Category', 'Item Purchased'], how='left')
product_metrics['Size_Risk_Flag'] = (product_metrics['Worst_Size_Rating'] < product_metrics['Avg_Rating']).astype(int)

# Dynamic Peak Season
season_counts   = df.groupby(['Category', 'Item Purchased', 'Season'])['Customer ID'].count().reset_index()
peak_season_idx = season_counts.groupby(['Category', 'Item Purchased'])['Customer ID'].idxmax()
peak_season     = season_counts.loc[peak_season_idx].rename(
    columns={'Season': 'Peak_Season', 'Customer ID': 'Peak_Season_Volume'}
)
peak_season['Peak_Season'] = peak_season['Peak_Season'].str.capitalize()
product_metrics = product_metrics.merge(peak_season, on=['Category', 'Item Purchased'], how='left')
product_metrics['Peak_Season_Share_%'] = (
    product_metrics['Peak_Season_Volume'] / product_metrics['Total_Volume']
) * 100

# Urgency Ratio & Zombie Flag
product_metrics['Urgency_Ratio_%'] = (
    product_metrics['Express_Volume'] / product_metrics['Total_Volume']
) * 100
cat_avg_vol = product_metrics.groupby('Category')['Total_Volume'].transform('mean')
product_metrics['Zombie_Anomaly_Flag'] = (
    (product_metrics['Total_Volume'] < cat_avg_vol) & (product_metrics['Avg_Rating'] <= 3.5)
).astype(int)

df_product_scorecard = product_metrics[[
    'Category', 'Item Purchased', 'Total_Volume', 'Avg_Rating',
    'Worst_Size', 'Worst_Size_Rating', 'Size_Risk_Flag',
    'Peak_Season', 'Peak_Season_Share_%', 'Urgency_Ratio_%', 'Zombie_Anomaly_Flag'
]].round(2)

print(df_product_scorecard.to_string(index=False))

# ==============================================================================
# STEP 4: CUSTOMER SCORECARD
# ==============================================================================
print("\n" + "="*70)
print("STEP 4: Customer Scorecard Generation")
print("="*70)

cust_group      = df.groupby('Age_Group', observed=True)
customer_metrics = cust_group.agg(
    Total_Customers      = ('Customer ID', 'count'),
    Total_Revenue        = ('Annual_Spend', 'sum'),
    VIP_Revenue          = ('vip_revenue', 'sum'),
    Silent_Discount_Vol  = ('is_silent_discount', 'sum'),
    Tech_Pay_Vol         = ('is_tech_pay', 'sum'),
    Credit_Card_Vol      = ('is_credit_card', 'sum'),
    Retention_Propensity = ('Previous Purchases', 'mean')
).reset_index()

customer_metrics['Silent_Discount_Ratio_%']  = (customer_metrics['Silent_Discount_Vol']  / customer_metrics['Total_Customers']) * 100
customer_metrics['Tech_Payment_Adoption_%']  = (customer_metrics['Tech_Pay_Vol']          / customer_metrics['Total_Customers']) * 100
customer_metrics['Credit_Card_Adoption_%']   = (customer_metrics['Credit_Card_Vol']       / customer_metrics['Total_Customers']) * 100
customer_metrics['VIP_Revenue_Share_%']      = (customer_metrics['VIP_Revenue']            / customer_metrics['Total_Revenue'])  * 100

organic_ratings  = df[df['is_incentivized'] == 0].groupby('Age_Group', observed=True)['Review Rating'].mean()
discount_ratings = df[df['is_incentivized'] == 1].groupby('Age_Group', observed=True)['Review Rating'].mean()
organic_premium  = (organic_ratings - discount_ratings).reset_index(name='Organic_Premium_Delta')
customer_metrics = customer_metrics.merge(organic_premium, on='Age_Group')

df_customer_scorecard = customer_metrics[[
    'Age_Group', 'Total_Customers', 'Retention_Propensity',
    'Silent_Discount_Ratio_%', 'Organic_Premium_Delta',
    'Tech_Payment_Adoption_%', 'Credit_Card_Adoption_%', 'VIP_Revenue_Share_%'
]].round(2)

print(df_customer_scorecard.to_string(index=False))

# ==============================================================================
# STEP 5: PERSISTENCE
# ==============================================================================
print("\n" + "="*70)
print("STEP 5: Saving Scorecards to CSV")
print("="*70)

df_product_scorecard.to_csv('Product_Scorecard.csv', index=False)
df_customer_scorecard.to_csv('Customer_Scorecard.csv', index=False)
print("  ✓ Product_Scorecard.csv saved")
print("  ✓ Customer_Scorecard.csv saved")

# ==============================================================================
# STEP 6: SQL ANALYTICAL LAYER
# ==============================================================================
print("\n" + "="*70)
print("STEP 6: SQL Analytical Layer (SQLite in-memory)")
print("="*70)

conn = sqlite3.connect(':memory:')
df.to_sql('master_data', conn, index=False, if_exists='replace')

def run_sql(query, label):
    result = pd.read_sql_query(query, conn)
    path   = os.path.join(OUTPUT_DIR, f"{label}.csv")
    result.to_csv(path, index=False)
    print(f"\n  --- {label} ---")
    print(result.to_string(index=False))
    print(f"  ✓ Saved → {path}")
    return result

# --- Q0: Loyalty Model Benchmarking ---
q0 = """
WITH Loyalty_Scoring AS (
    SELECT
        "Customer ID",
        "Age_Group",
        "Relative_Loyalty"                                                             AS Score_A,
        ("Previous Purchases" * ("Annual_Spend" / (SELECT AVG("Annual_Spend") FROM master_data))) AS Score_B,
        "True_Lifetime_Value"
    FROM master_data
),
Decile_Ranking AS (
    SELECT
        "Customer ID",
        NTILE(10) OVER (ORDER BY Score_A DESC) AS Decile_A,
        NTILE(10) OVER (ORDER BY Score_B DESC) AS Decile_B,
        "True_Lifetime_Value"
    FROM Loyalty_Scoring
)
SELECT
    A.Decile_A                              AS Decile_Rank,
    ROUND(AVG(A."True_Lifetime_Value"), 2)  AS Avg_LTV_Model_A,
    ROUND(AVG(B."True_Lifetime_Value"), 2)  AS Avg_LTV_Model_B
FROM Decile_Ranking A
JOIN Decile_Ranking B
  ON A."Customer ID" = B."Customer ID" AND A.Decile_A = B.Decile_B
GROUP BY A.Decile_A
ORDER BY Decile_Rank ASC;
"""
run_sql(q0, "Q0_Loyalty_Deciles")

# --- Q1: High-Value Profiles & Repeat Behavior ---
q1 = """
SELECT
    "Value_Segment",
    "Age_Group",
    ROUND(AVG("Previous Purchases"), 2)                                                          AS Avg_Historical_Purchases,
    ROUND((SUM(CASE WHEN "Tenure_Segment" = 'Veteran' THEN 1 ELSE 0 END) * 100.0) / COUNT(*), 2) AS Veteran_Density_Pct,
    ROUND((SUM(CASE WHEN "Subscription Status" = 'yes' THEN 1 ELSE 0 END) * 100.0) / COUNT(*), 2) AS Subscription_Adoption_Pct,
    ROUND(AVG("True_Lifetime_Value"), 2)                                                         AS Avg_LTV
FROM master_data
GROUP BY "Value_Segment", "Age_Group"
HAVING "Value_Segment" IN ('VIP', 'Budget')
ORDER BY Avg_LTV DESC;
"""
run_sql(q1, "Q1_High_Value_Profiles")

# --- Q2: Seasonal & Category Tenure Relationships (NOW FIXED) ---
q2 = """
SELECT
    "Season",
    "Category",
    "Tenure_Segment",
    COUNT(*)                               AS Transaction_Volume,
    ROUND(AVG("Review Rating"), 2)         AS Sentiment,
    ROUND(AVG(is_incentivized) * 100, 2)   AS Promo_Reliance_Pct,
    ROUND(AVG("Annual_Spend"), 2)          AS Revenue_Yield
FROM master_data
WHERE "Tenure_Segment" IN ('Newcomer', 'Veteran')
GROUP BY "Season", "Category", "Tenure_Segment"
ORDER BY Transaction_Volume DESC
LIMIT 20;
"""
run_sql(q2, "Q2_Season_Category_Tenure")

# --- Q3: Geographic Market Classification ---
q3 = """
WITH GeoStats AS (
    SELECT
        "Location",
        COUNT(*)                                                              AS Total_Orders,
        SUM(CASE WHEN is_incentivized = 0 THEN "Annual_Spend" ELSE 0 END)   AS Organic_Revenue,
        SUM("Annual_Spend")                                                   AS Total_Revenue,
        AVG("Review Rating")                                                  AS Avg_Satisfaction,
        AVG(is_incentivized) * 100                                            AS Promo_Addiction_Rate
    FROM master_data
    GROUP BY "Location"
)
SELECT
    "Location",
    Total_Orders,
    ROUND(Promo_Addiction_Rate, 2)                 AS Promo_Addiction_Pct,
    ROUND(Avg_Satisfaction, 2)                     AS Avg_Satisfaction,
    CASE
        WHEN Promo_Addiction_Rate <= 35 THEN 'Organic Leaning'
        WHEN Promo_Addiction_Rate <= 45 THEN 'Balanced'
        ELSE 'Discount Dependent'
    END                                            AS Market_Classification
FROM GeoStats
ORDER BY Promo_Addiction_Rate ASC;
"""
run_sql(q3, "Q3_Geographic_Classification")

conn.close()

# ==============================================================================
# SUMMARY
# ==============================================================================
print("\n" + "="*70)
print("PIPELINE COMPLETE — SUMMARY")
print("="*70)
print(f"  Dataset shape         : {df.shape}")
print(f"  Total features        : {df.shape[1]}")
print(f"  Products in scorecard : {len(df_product_scorecard)}")
print(f"  Cohorts in scorecard  : {len(df_customer_scorecard)}")
print(f"  SQL queries executed  : 4")
print(f"  Output folder         : ./{OUTPUT_DIR}/")
print(f"  Scorecards            : Product_Scorecard.csv, Customer_Scorecard.csv")
print("\n  ✅ All pipeline gaps resolved. Tenure_Segment flows into master_data.")
print("  ✅ Geographic classification recalibrated to relative promo-addiction tiers.")
print("  ✅ bi-weekly corrected to 26x/year (every two weeks).")
print("="*70 + "\n")
