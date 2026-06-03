"""
===============================================================================
ENHANCED PIPELINE — Customer Analytics, Loyalty Scoring & Segmentation
===============================================================================
D2C Fashion Brand — Production-Grade Data Engineering Script

Improvements over run_pipeline.py:
  1. Full data audit (duplicates, missing values, IQR outliers, invalid categories)
  2. 20+ new engineered features across 7 feature families
  3. Two competing loyalty models (Value-Based vs Behavioral) with statistical comparison
  4. Rule-based customer segmentation (7 actionable segments)
  5. Four CSV outputs: Engineered_Dataset, Loyalty_Model_Comparison,
     Segment_Summary, Data_Audit_Report

Run: python enhanced_pipeline.py
===============================================================================
"""

import os
import sys
import warnings
import pandas as pd
import numpy as np
from scipy import stats

warnings.filterwarnings('ignore')
pd.set_option('display.max_columns', None)
pd.set_option('display.width', 220)

# Fix Windows terminal encoding for Unicode characters
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

# ──────────────────────────────────────────────────────────────────────────────
# CONSTANTS & MAPPINGS
# ──────────────────────────────────────────────────────────────────────────────

# Business rationale: maps self-reported frequency labels to annualized multipliers.
# "Fortnightly" and "bi-weekly" both mean every two weeks = 26x/year.
FREQ_MAPPING = {
    'weekly': 52, 'bi-weekly': 26, 'fortnightly': 26,
    'monthly': 12, 'quarterly': 4, 'every 3 months': 4, 'annually': 1,
}

# Payment risk tiers: cash is higher-risk (fraud, chargebacks harder to trace);
# crypto/bank transfer = medium (irreversible); card/digital wallet = low (buyer protection).
PAYMENT_RISK_MAP = {
    'cash': 'high_risk',
    'bank transfer': 'medium_risk',
    'credit card': 'low_risk',
    'debit card': 'low_risk',
    'paypal': 'low_risk',
    'venmo': 'low_risk',
}

# Payment risk numeric encoding for scoring
PAYMENT_RISK_SCORE_MAP = {
    'high_risk': 2,
    'medium_risk': 1,
    'low_risk': 0,
}

# US Census regions — maps all 50 states + DC to four macro-regions.
# Business rationale: regional marketing strategy, shipping logistics, climate-driven fashion.
STATE_TO_REGION = {
    # Northeast
    'connecticut': 'Northeast', 'maine': 'Northeast', 'massachusetts': 'Northeast',
    'new hampshire': 'Northeast', 'rhode island': 'Northeast', 'vermont': 'Northeast',
    'new jersey': 'Northeast', 'new york': 'Northeast', 'pennsylvania': 'Northeast',
    # Midwest
    'illinois': 'Midwest', 'indiana': 'Midwest', 'michigan': 'Midwest',
    'ohio': 'Midwest', 'wisconsin': 'Midwest', 'iowa': 'Midwest',
    'kansas': 'Midwest', 'minnesota': 'Midwest', 'missouri': 'Midwest',
    'nebraska': 'Midwest', 'north dakota': 'Midwest', 'south dakota': 'Midwest',
    # South
    'delaware': 'South', 'florida': 'South', 'georgia': 'South',
    'maryland': 'South', 'north carolina': 'South', 'south carolina': 'South',
    'virginia': 'South', 'west virginia': 'South', 'alabama': 'South',
    'kentucky': 'South', 'mississippi': 'South', 'tennessee': 'South',
    'arkansas': 'South', 'louisiana': 'South', 'oklahoma': 'South',
    'texas': 'South', 'district of columbia': 'South',
    # West
    'arizona': 'West', 'colorado': 'West', 'idaho': 'West',
    'montana': 'West', 'nevada': 'West', 'new mexico': 'West',
    'utah': 'West', 'wyoming': 'West', 'alaska': 'West',
    'hawaii': 'West', 'oregon': 'West', 'washington': 'West',
    'california': 'West',
}

# ──────────────────────────────────────────────────────────────────────────────
# HELPER FUNCTIONS
# ──────────────────────────────────────────────────────────────────────────────

def print_header(step_num, title):
    """Print a consistent step header."""
    print(f"\n{'='*70}")
    print(f"STEP {step_num}: {title}")
    print(f"{'='*70}")


def gini_coefficient(values):
    """
    Compute the Gini coefficient of a numeric array.
    Business rationale: measures revenue concentration — a high Gini in the
    top loyalty decile means a few customers dominate spend (risky).
    """
    values = np.sort(np.asarray(values, dtype=float))
    values = values[~np.isnan(values)]
    n = len(values)
    if n == 0 or values.sum() == 0:
        return 0.0
    index = np.arange(1, n + 1)
    return float((2 * np.sum(index * values) - (n + 1) * np.sum(values)) / (n * np.sum(values)))


# ==============================================================================
# STEP 1: DATA INGESTION & SANITIZATION
# ==============================================================================
print_header(1, "Data Ingestion & Sanitization")

try:
    df = pd.read_csv('Dataset.csv')
    print(f"  Loaded Dataset.csv: {df.shape[0]:,} rows × {df.shape[1]} columns")
except FileNotFoundError:
    print("  ERROR: Dataset.csv not found in the current directory.")
    sys.exit(1)

# Standardize string columns: strip whitespace, lowercase for consistent matching
non_num_cols = df.select_dtypes(exclude='number').columns.tolist()
for col in non_num_cols:
    df[col] = df[col].astype(str).str.strip().str.lower()

# Fill missing Review Ratings with 0 — these are "silent buyers" who didn't rate.
# Business rationale: NaN means no review submitted, not a zero score. We track
# this explicitly via Satisfaction_Tier = 'Silent' later.
original_missing_ratings = df['Review Rating'].isna().sum()
df['Review Rating'] = df['Review Rating'].fillna(0)

print(f"  String columns standardized: {len(non_num_cols)} columns")
print(f"  Missing ratings filled → 0 : {original_missing_ratings} silent buyers")

# ==============================================================================
# STEP 2: DATA AUDIT
# ==============================================================================
print_header(2, "Data Audit & Quality Report")

audit_records = []

# --- 2a. Duplicate check ---
dup_count = df.duplicated().sum()
audit_records.append({
    'Check': 'Exact Duplicate Rows',
    'Column': 'ALL',
    'Issue_Count': dup_count,
    'Action': 'Flagged (no removal — rows may represent repeat purchases)'
})
print(f"  Exact duplicates         : {dup_count}")

# --- 2b. Missing values per column ---
missing = df.isnull().sum()
for col in missing[missing > 0].index:
    audit_records.append({
        'Check': 'Missing Values',
        'Column': col,
        'Issue_Count': int(missing[col]),
        'Action': f"Filled with 0 (silent buyer)" if col == 'Review Rating' else 'Retained as-is'
    })
total_missing = missing.sum()
print(f"  Total missing values     : {total_missing}")

# --- 2c. Outlier detection (IQR method for numeric columns) ---
numeric_cols = df.select_dtypes(include='number').columns.tolist()
for col in numeric_cols:
    q1 = df[col].quantile(0.25)
    q3 = df[col].quantile(0.75)
    iqr = q3 - q1
    lower = q1 - 1.5 * iqr
    upper = q3 + 1.5 * iqr
    outlier_count = int(((df[col] < lower) | (df[col] > upper)).sum())
    if outlier_count > 0:
        audit_records.append({
            'Check': 'IQR Outliers',
            'Column': col,
            'Issue_Count': outlier_count,
            'Action': f"Retained — no capping (range [{lower:.1f}, {upper:.1f}])"
        })
        print(f"  IQR outliers in {col:25s}: {outlier_count} (bounds [{lower:.1f}, {upper:.1f}])")

# --- 2d. Invalid category check ---
expected_categories = {
    'gender': {'male', 'female'},
    'season': {'winter', 'spring', 'summer', 'fall'},
    'subscription status': {'yes', 'no'},
    'discount applied': {'yes', 'no'},
    'promo code used': {'yes', 'no'},
}
for col, valid_set in expected_categories.items():
    if col in df.columns:
        col_lower = col
    else:
        # Try to match case-insensitively
        matched = [c for c in df.columns if c.lower() == col]
        if matched:
            col_lower = matched[0]
        else:
            continue
    invalid = df[~df[col_lower].isin(valid_set)]
    if len(invalid) > 0:
        invalid_vals = invalid[col_lower].unique()
        audit_records.append({
            'Check': 'Invalid Category',
            'Column': col_lower,
            'Issue_Count': len(invalid),
            'Action': f"Found unexpected values: {list(invalid_vals)[:5]}"
        })
        print(f"  Invalid categories in {col_lower}: {len(invalid)} rows")

# Compile audit DataFrame
df_audit = pd.DataFrame(audit_records)
if df_audit.empty:
    df_audit = pd.DataFrame({
        'Check': ['All Passed'], 'Column': ['ALL'],
        'Issue_Count': [0], 'Action': ['No issues detected']
    })
print(f"\n  Audit checks completed   : {len(audit_records)} findings")

# ==============================================================================
# STEP 3: FEATURE ENGINEERING
# ==============================================================================
print_header(3, "Feature Engineering (Original + New Features)")

# ─── 3a. Original features from run_pipeline.py (preserved for compatibility) ───

df['freq_multiplier'] = df['Frequency of Purchases'].map(FREQ_MAPPING).fillna(1)

# Annual_Spend: annualized revenue projection based on purchase frequency.
df['Annual_Spend'] = df['Purchase Amount (USD)'] * df['freq_multiplier']

# Incentivization flag: 1 if any discount or promo code was used.
df['is_incentivized'] = (
    (df['Discount Applied'] == 'yes') | (df['Promo Code Used'] == 'yes')
).astype(int)

# True Lifetime Value: historical purchases × avg transaction + current transaction.
# Proxy LTV since we lack actual customer-level history beyond this snapshot.
global_avg_spend = df['Purchase Amount (USD)'].mean()
df['True_Lifetime_Value'] = (global_avg_spend * df['Previous Purchases']) + df['Purchase Amount (USD)']

# Age Group buckets aligned with generational marketing segments.
df['Age_Group'] = pd.cut(
    df['Age'],
    bins=[18, 25, 41, 56, 100],
    labels=['Gen Z', 'Millennial', 'Gen X', 'Seniors'],
    right=False
)

# Relative Loyalty: how a customer's purchase count compares to their age-group median.
# >1 means more loyal than peers; <1 means below average engagement for their cohort.
age_group_medians = df.groupby('Age_Group', observed=True)['Previous Purchases'].transform('median')
df['Relative_Loyalty'] = df['Previous Purchases'] / age_group_medians

# Value Segment: quartile-based spend tiers for targeting strategy.
quantiles = df['Annual_Spend'].quantile([0.25, 0.75, 0.90]).values
df['Value_Segment'] = pd.cut(
    df['Annual_Spend'],
    bins=[0, quantiles[0], quantiles[1], quantiles[2], float('inf')],
    labels=['Budget', 'Standard', 'Premium', 'VIP']
)

df['is_express_shipping'] = df['Shipping Type'].isin(
    ['express', 'next day air', '2-day shipping']
).astype(int)

# Tenure Segment: peer-cohort median split — Veterans have above-median purchase history.
purchase_cohort_median = df.groupby('Age_Group', observed=True)['Previous Purchases'].transform('median')
df['Tenure_Segment'] = np.where(
    df['Previous Purchases'] >= purchase_cohort_median, 'Veteran', 'Newcomer'
)

# Behavioral flags
df['is_silent_discount'] = ((df['Review Rating'] == 0) & (df['is_incentivized'] == 1)).astype(int)
df['is_tech_pay'] = df['Payment Method'].isin(['venmo', 'paypal']).astype(int)
df['is_credit_card'] = (df['Payment Method'] == 'credit card').astype(int)
df['is_vip'] = (df['Value_Segment'] == 'VIP').astype(int)
df['vip_revenue'] = df['Annual_Spend'] * df['is_vip']

print(f"  Original features preserved: freq_multiplier → vip_revenue")

# ─── 3b. NEW Customer Value Features ───

# Revenue_Per_Purchase: average historical transaction quality.
# Higher values → customer consistently buys at higher price points.
df['Revenue_Per_Purchase'] = df['Purchase Amount (USD)'] / np.maximum(df['Previous Purchases'], 1)

# Spend_Intensity: normalized annual spend relative to the population median.
# >1 = above-median spender; <1 = below-median spender.
median_annual = df['Annual_Spend'].median()
df['Spend_Intensity'] = df['Annual_Spend'] / median_annual

# Value_Consistency: standard deviation of Purchase Amount within the customer's
# frequency band. Low std → predictable spend (good for forecasting).
freq_band_std = df.groupby('Frequency of Purchases')['Purchase Amount (USD)'].transform('std').fillna(0)
df['Value_Consistency'] = freq_band_std

print(f"  + Customer Value features: Revenue_Per_Purchase, Spend_Intensity, Value_Consistency")

# ─── 3c. NEW Promo Dependency Features ───

# Promo_Dependency_Score: composite 0/1/2 — counts how many incentive mechanisms
# the customer used. Score of 2 = "double-dipping" = high promo dependency.
df['Promo_Dependency_Score'] = (
    (df['Discount Applied'] == 'yes').astype(int) +
    (df['Promo Code Used'] == 'yes').astype(int)
)

# is_double_incentivized: True when customer stacked both discount AND promo code.
# These customers are the most at-risk of leaving without incentives.
df['is_double_incentivized'] = (df['Promo_Dependency_Score'] == 2).astype(int)

# Organic_Buyer: customer used neither discount nor promo code.
# These are the healthiest customers — they buy at full price on brand strength alone.
df['Organic_Buyer'] = (df['is_incentivized'] == 0).astype(int)

print(f"  + Promo Dependency features: Promo_Dependency_Score, is_double_incentivized, Organic_Buyer")

# ─── 3d. NEW Satisfaction / Quality Proxy Features ───

# Satisfaction_Tier: business-friendly rating buckets.
# 'Silent' captures non-reviewers — a risk segment (unknown satisfaction).
conditions = [
    df['Review Rating'] == 0,
    (df['Review Rating'] > 0) & (df['Review Rating'] <= 2.0),
    (df['Review Rating'] > 2.0) & (df['Review Rating'] <= 3.5),
    (df['Review Rating'] > 3.5) & (df['Review Rating'] <= 5.0),
]
choices = ['Silent', 'Dissatisfied', 'Neutral', 'Satisfied']
df['Satisfaction_Tier'] = np.select(conditions, choices, default='Silent')

# Rating_vs_Category_Avg: relative satisfaction within the product category.
# Positive → happier than average for that category; negative → below par.
category_avg_rating = df.groupby('Category')['Review Rating'].transform('mean')
df['Rating_vs_Category_Avg'] = df['Review Rating'] - category_avg_rating

# is_promoter: NPS-style proxy. Rating >= 4.0 ≈ likely to recommend the brand.
df['is_promoter'] = (df['Review Rating'] >= 4.0).astype(int)

# is_detractor: NPS-style proxy. Low ratings (1-2) indicate detractors.
# Excludes silent buyers (rating==0) since they didn't actively rate poorly.
df['is_detractor'] = ((df['Review Rating'] > 0) & (df['Review Rating'] <= 2.0)).astype(int)

print(f"  + Satisfaction features: Satisfaction_Tier, Rating_vs_Category_Avg, is_promoter, is_detractor")

# ─── 3e. NEW Purchase Breadth Features ───

# Category_Breadth: number of unique categories associated with this Customer ID.
# In a transactional dataset where each row may be a different customer,
# this captures category diversity per customer.
cat_breadth = df.groupby('Customer ID')['Category'].transform('nunique')
df['Category_Breadth'] = cat_breadth

# Size_Diversity: count of unique sizes purchased per customer.
# High diversity → experimental buyer (possible size uncertainty or gifting).
size_diversity = df.groupby('Customer ID')['Size'].transform('nunique')
df['Size_Diversity'] = size_diversity

print(f"  + Purchase Breadth features: Category_Breadth, Size_Diversity")

# ─── 3f. NEW Payment & Shipping Behavior Features ───

# Payment_Risk_Score: maps payment method to a risk tier.
# Business rationale: cash payments have higher fraud/return-abuse risk;
# digital wallets and credit cards offer better traceability and chargebacks.
df['Payment_Risk_Tier'] = df['Payment Method'].map(PAYMENT_RISK_MAP).fillna('medium_risk')
df['Payment_Risk_Score'] = df['Payment_Risk_Tier'].map(PAYMENT_RISK_SCORE_MAP).fillna(1).astype(int)

# Shipping_Premium: 1 if customer chose a paid/expedited shipping option.
# Willingness to pay for speed signals higher engagement and urgency.
df['Shipping_Premium'] = df['Shipping Type'].isin(
    ['express', 'next day air', '2-day shipping']
).astype(int)

# Convenience_Score: composite of shipping premium + tech payment adoption.
# Higher score → customer values speed and modern UX over cost savings.
df['Convenience_Score'] = df['Shipping_Premium'] + df['is_tech_pay']

print(f"  + Payment & Shipping features: Payment_Risk_Score, Shipping_Premium, Convenience_Score")

# ─── 3g. NEW Geography Features ───

# Region: US Census macro-region. Enables regional strategy without 50-state granularity.
df['Region'] = df['Location'].map(STATE_TO_REGION).fillna('Unknown')

# State_Customer_Density: count of transactions per state.
# Denser states may warrant dedicated marketing teams or warehousing.
state_density = df.groupby('Location')['Customer ID'].transform('count')
df['State_Customer_Density'] = state_density

print(f"  + Geography features: Region, State_Customer_Density")

# ─── 3h. NEW Customer Maturity Proxy Features ───

# Purchase_Velocity: purchases per year of adult life (age 18+).
# High velocity → highly engaged relative to how long they could have been buying.
# Clamp age - 18 to min of 1 to avoid division by zero for 18-year-olds.
df['Purchase_Velocity'] = df['Previous Purchases'] / np.maximum(df['Age'] - 18, 1)

# Maturity_Score: composite maturity metric combining:
#   - Normalized Previous Purchases (purchase history depth)
#   - Subscription status (commitment indicator)
#   - Frequency rank (higher frequency = more mature relationship)
prev_purch_norm = (df['Previous Purchases'] - df['Previous Purchases'].min()) / \
                  (df['Previous Purchases'].max() - df['Previous Purchases'].min())
sub_binary = (df['Subscription Status'] == 'yes').astype(int)
freq_rank = df['freq_multiplier'].rank(pct=True)
df['Maturity_Score'] = (prev_purch_norm * 0.5) + (sub_binary * 0.25) + (freq_rank * 0.25)

print(f"  + Customer Maturity features: Purchase_Velocity, Maturity_Score")

total_features = len(df.columns)
print(f"\n  TOTAL FEATURES: {total_features} columns ({total_features - 18} engineered)")

# ==============================================================================
# STEP 4: LOYALTY SCORING — TWO COMPETING MODELS
# ==============================================================================
print_header(4, "Loyalty Scoring — Model A (Value-Based) vs Model B (Behavioral)")

# ─── Model A: Value-Based Loyalty Score (0–100) ───
# Prioritizes monetary value and engagement depth.
# Penalizes promo dependency because value-loyal customers shouldn't need incentives.
a_spend_pctile = df['Annual_Spend'].rank(pct=True)                   # 30% weight
a_purch_pctile = df['Previous Purchases'].rank(pct=True)             # 25% weight
a_rating_norm  = df['Review Rating'] / 5.0                           # 15% weight
a_sub_binary   = (df['Subscription Status'] == 'yes').astype(float)  # 10% weight
a_promo_penalty = 1.0 - (df['Promo_Dependency_Score'] / 2.0)         # 20% weight

df['Loyalty_Score_A'] = (
    a_spend_pctile  * 0.30 +
    a_purch_pctile  * 0.25 +
    a_rating_norm   * 0.15 +
    a_sub_binary    * 0.10 +
    a_promo_penalty * 0.20
) * 100

print(f"  Model A (Value-Based):")
print(f"    Mean score : {df['Loyalty_Score_A'].mean():.1f}")
print(f"    Std dev    : {df['Loyalty_Score_A'].std():.1f}")
print(f"    Range      : [{df['Loyalty_Score_A'].min():.1f}, {df['Loyalty_Score_A'].max():.1f}]")

# ─── Model B: Behavioral Loyalty Score (0–100) ───
# Prioritizes peer-relative engagement, organic buying, satisfaction signals,
# and convenience adoption. Less spend-driven, more behavior-driven.

# Encode Satisfaction_Tier numerically for scoring
sat_tier_map = {'Silent': 0, 'Dissatisfied': 1, 'Neutral': 2, 'Satisfied': 3}
sat_tier_encoded = df['Satisfaction_Tier'].map(sat_tier_map).fillna(0) / 3.0

b_rel_loyalty_pctile = df['Relative_Loyalty'].rank(pct=True)          # 30% weight
b_organic            = df['Organic_Buyer'].astype(float)              # 20% weight
b_satisfaction       = sat_tier_encoded                                # 15% weight
b_convenience        = df['Convenience_Score'].rank(pct=True)          # 10% weight
b_velocity_pctile    = df['Purchase_Velocity'].rank(pct=True)          # 15% weight
b_silent_disc_inv    = (1 - df['is_silent_discount']).astype(float)    # 10% weight

df['Loyalty_Score_B'] = (
    b_rel_loyalty_pctile * 0.30 +
    b_organic            * 0.20 +
    b_satisfaction       * 0.15 +
    b_convenience        * 0.10 +
    b_velocity_pctile    * 0.15 +
    b_silent_disc_inv    * 0.10
) * 100

print(f"\n  Model B (Behavioral):")
print(f"    Mean score : {df['Loyalty_Score_B'].mean():.1f}")
print(f"    Std dev    : {df['Loyalty_Score_B'].std():.1f}")
print(f"    Range      : [{df['Loyalty_Score_B'].min():.1f}, {df['Loyalty_Score_B'].max():.1f}]")

# ─── Loyalty Model Comparison ───
print(f"\n  --- Model Comparison ---")

# Spearman rank correlation: measures how similarly the two models rank customers.
# High correlation → models agree; low → they capture fundamentally different loyalty signals.
spearman_corr, spearman_p = stats.spearmanr(df['Loyalty_Score_A'], df['Loyalty_Score_B'])
print(f"  Spearman rank correlation: {spearman_corr:.4f} (p={spearman_p:.2e})")

# Top decile analysis: the real test is which model's "best" customers are truly best.
df['Decile_A'] = pd.qcut(df['Loyalty_Score_A'], 10, labels=False, duplicates='drop') + 1
df['Decile_B'] = pd.qcut(df['Loyalty_Score_B'], 10, labels=False, duplicates='drop') + 1

top_a = df[df['Decile_A'] == 10]
top_b = df[df['Decile_B'] == 10]

gini_a = gini_coefficient(top_a['Annual_Spend'].values)
gini_b = gini_coefficient(top_b['Annual_Spend'].values)

comparison_data = {
    'Metric': [
        'Top Decile Avg LTV',
        'Top Decile Avg Annual_Spend',
        'Top Decile Avg Review Rating',
        'Top Decile Promo Dependency %',
        'Top Decile Organic Buyer %',
        'Gini of Annual_Spend (Top Decile)',
        'Spearman Correlation (A vs B)',
    ],
    'Model_A_Value': [
        round(top_a['True_Lifetime_Value'].mean(), 2),
        round(top_a['Annual_Spend'].mean(), 2),
        round(top_a['Review Rating'].mean(), 2),
        round(top_a['is_double_incentivized'].mean() * 100, 2),
        round(top_a['Organic_Buyer'].mean() * 100, 2),
        round(gini_a, 4),
        round(spearman_corr, 4),
    ],
    'Model_B_Value': [
        round(top_b['True_Lifetime_Value'].mean(), 2),
        round(top_b['Annual_Spend'].mean(), 2),
        round(top_b['Review Rating'].mean(), 2),
        round(top_b['is_double_incentivized'].mean() * 100, 2),
        round(top_b['Organic_Buyer'].mean() * 100, 2),
        round(gini_b, 4),
        round(spearman_corr, 4),
    ],
}
df_comparison = pd.DataFrame(comparison_data)

# Winner selection: which model's top decile has higher LTV AND lower promo dependency?
a_ltv = top_a['True_Lifetime_Value'].mean()
b_ltv = top_b['True_Lifetime_Value'].mean()
a_promo = top_a['is_double_incentivized'].mean()
b_promo = top_b['is_double_incentivized'].mean()

# Primary criteria: higher LTV and lower promo dependency.
# If one model wins both, it's the clear winner.
# If split, prefer the model with higher LTV (revenue is king for D2C).
if a_ltv >= b_ltv and a_promo <= b_promo:
    winner = 'Model A (Value-Based)'
elif b_ltv >= a_ltv and b_promo <= a_promo:
    winner = 'Model B (Behavioral)'
elif a_ltv > b_ltv:
    winner = 'Model A (Value-Based) — higher LTV despite higher promo dependency'
else:
    winner = 'Model B (Behavioral) — higher LTV despite higher promo dependency'

df_comparison = pd.concat([
    df_comparison,
    pd.DataFrame({'Metric': ['WINNER'], 'Model_A_Value': [winner], 'Model_B_Value': [winner]})
], ignore_index=True)

print(f"\n  WINNER: {winner}")
print(f"\n  Top Decile Comparison:")
print(df_comparison.to_string(index=False))

# Assign the winning model's score as the canonical Loyalty_Score
if 'Model A' in winner:
    df['Loyalty_Score'] = df['Loyalty_Score_A']
    df['Loyalty_Model_Used'] = 'A'
else:
    df['Loyalty_Score'] = df['Loyalty_Score_B']
    df['Loyalty_Model_Used'] = 'B'

# Clean up decile helper columns
df.drop(columns=['Decile_A', 'Decile_B'], inplace=True)

# ==============================================================================
# STEP 5: CUSTOMER SEGMENTATION (Rule-Based)
# ==============================================================================
print_header(5, "Customer Segmentation")

# Precompute median Purchase_Velocity for the 'Rising Star' rule.
median_velocity = df['Purchase_Velocity'].median()

# Segmentation logic — applied in priority order (first match wins).
# Business rationale documented per segment.
def assign_segment(row):
    """
    Rule-based segmentation. Priority order matters:
    1. VIP Loyalist: high-value, high-loyalty, no promo dependency — protect at all costs.
    2. High-Value At-Risk: high-value but promo-addicted — wean off discounts carefully.
    3. Promo-Dependent: low loyalty + double-incentivized — margin destroyers.
    4. Rising Star: young, fast-growing, decently loyal — invest in relationship.
    5. Underserved Potential: happy budget buyers who don't need promos — upsell targets.
    6. Silent Risk: no reviews + using incentives — unknown satisfaction + promo reliance.
    7. Stable Core: everyone else — the reliable base.
    """
    vs = str(row.get('Value_Segment', ''))
    ls = row.get('Loyalty_Score', 0)
    ob = row.get('Organic_Buyer', 0)
    pds = row.get('Promo_Dependency_Score', 0)
    dbl = row.get('is_double_incentivized', 0)
    age = row.get('Age', 0)
    pv = row.get('Purchase_Velocity', 0)
    rca = row.get('Rating_vs_Category_Avg', 0)
    st = row.get('Satisfaction_Tier', '')
    inc = row.get('is_incentivized', 0)

    if vs in ('VIP', 'Premium') and ls >= 70 and ob == 1:
        return 'VIP Loyalist'
    elif vs in ('VIP', 'Premium') and pds >= 2:
        return 'High-Value At-Risk'
    elif dbl == 1 and ls < 50:
        return 'Promo-Dependent'
    elif age < 30 and pv > median_velocity and ls >= 50:
        return 'Rising Star'
    elif rca > 0 and vs == 'Budget' and ob == 1:
        return 'Underserved Potential'
    elif st == 'Silent' and inc == 1:
        return 'Silent Risk'
    else:
        return 'Stable Core'

df['Customer_Segment'] = df.apply(assign_segment, axis=1)

# Segment summary
segment_summary = df.groupby('Customer_Segment').agg(
    Count=('Customer ID', 'count'),
    Avg_Annual_Spend=('Annual_Spend', 'mean'),
    Avg_LTV=('True_Lifetime_Value', 'mean'),
    Avg_Loyalty_Score=('Loyalty_Score', 'mean'),
    Avg_Review_Rating=('Review Rating', 'mean'),
    Promo_Dependency_Pct=('is_double_incentivized', 'mean'),
    Organic_Pct=('Organic_Buyer', 'mean'),
    Avg_Purchase_Velocity=('Purchase_Velocity', 'mean'),
).reset_index()

segment_summary['Pct_of_Total'] = (segment_summary['Count'] / len(df) * 100).round(1)
segment_summary['Promo_Dependency_Pct'] = (segment_summary['Promo_Dependency_Pct'] * 100).round(1)
segment_summary['Organic_Pct'] = (segment_summary['Organic_Pct'] * 100).round(1)

# Round numeric columns
for col in ['Avg_Annual_Spend', 'Avg_LTV', 'Avg_Loyalty_Score', 'Avg_Review_Rating', 'Avg_Purchase_Velocity']:
    segment_summary[col] = segment_summary[col].round(2)

# Sort by average LTV descending for business prioritization
segment_summary = segment_summary.sort_values('Avg_LTV', ascending=False).reset_index(drop=True)

print(f"\n  Segment Distribution:")
print(segment_summary.to_string(index=False))

# ==============================================================================
# STEP 6: OUTPUT & PERSISTENCE
# ==============================================================================
print_header(6, "Saving Outputs to CSV")

# Save full engineered dataset
df.to_csv('Engineered_Dataset.csv', index=False)
print(f"  ✓ Engineered_Dataset.csv        : {df.shape[0]:,} rows × {df.shape[1]} columns")

# Save loyalty model comparison
df_comparison.to_csv('Loyalty_Model_Comparison.csv', index=False)
print(f"  ✓ Loyalty_Model_Comparison.csv   : {len(df_comparison)} metrics")

# Save segment summary
segment_summary.to_csv('Segment_Summary.csv', index=False)
print(f"  ✓ Segment_Summary.csv            : {len(segment_summary)} segments")

# Save data audit report
df_audit.to_csv('Data_Audit_Report.csv', index=False)
print(f"  ✓ Data_Audit_Report.csv          : {len(df_audit)} findings")

# ==============================================================================
# SUMMARY
# ==============================================================================
print(f"\n{'='*70}")
print("PIPELINE COMPLETE — SUMMARY")
print(f"{'='*70}")
print(f"  Dataset shape           : {df.shape}")
print(f"  Original columns        : 18")
print(f"  Engineered features     : {df.shape[1] - 18}")
print(f"  Total columns           : {df.shape[1]}")
print(f"  Loyalty models compared : 2 (Value-Based vs Behavioral)")
print(f"  Winner                  : {winner}")
print(f"  Spearman correlation    : {spearman_corr:.4f}")
print(f"  Customer segments       : {df['Customer_Segment'].nunique()}")
print(f"  Output files            : 4 CSVs")
print(f"\n  ✅ Data audit completed — {len(audit_records)} quality checks logged")
print(f"  ✅ {df.shape[1] - 18} new features engineered across 7 feature families")
print(f"  ✅ Dual loyalty scoring with statistical model comparison")
print(f"  ✅ {df['Customer_Segment'].nunique()} actionable customer segments defined")
print(f"{'='*70}\n")
