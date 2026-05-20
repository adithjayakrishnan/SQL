-- =============================================================================
-- CUSTOMER INTELLIGENCE SQL LAYER
-- =============================================================================
-- Run against the engineered SQLite table: master_data.
--
-- Required fields:
--   Annual_Spend, True_Lifetime_Value, Age_Group, Relative_Loyalty,
--   Value_Stickiness, Tenure_Segment, Value_Segment, is_incentivized,
--   is_silent_discount
--
-- Analytical rule:
--   No label is assumed. Every label maps to observable variables.
-- =============================================================================


-- Q0. Loyalty definition benchmark: peer velocity vs value-stickiness.
WITH loyalty_scores AS (
    SELECT
        "Customer ID",
        "Age_Group",
        "Relative_Loyalty" AS model_a_peer_velocity,
        "Value_Stickiness" AS model_b_value_stickiness,
        "True_Lifetime_Value"
    FROM master_data
),
model_a_deciles AS (
    SELECT
        NTILE(10) OVER (ORDER BY model_a_peer_velocity DESC) AS decile_rank,
        "True_Lifetime_Value"
    FROM loyalty_scores
),
model_b_deciles AS (
    SELECT
        NTILE(10) OVER (ORDER BY model_b_value_stickiness DESC) AS decile_rank,
        "True_Lifetime_Value"
    FROM loyalty_scores
),
model_a_summary AS (
    SELECT decile_rank, ROUND(AVG("True_Lifetime_Value"), 2) AS avg_ltv_model_a
    FROM model_a_deciles
    GROUP BY decile_rank
),
model_b_summary AS (
    SELECT decile_rank, ROUND(AVG("True_Lifetime_Value"), 2) AS avg_ltv_model_b
    FROM model_b_deciles
    GROUP BY decile_rank
)
SELECT
    a.decile_rank,
    a.avg_ltv_model_a,
    b.avg_ltv_model_b,
    ROUND(b.avg_ltv_model_b - a.avg_ltv_model_a, 2) AS model_b_ltv_lift
FROM model_a_summary a
JOIN model_b_summary b
  ON a.decile_rank = b.decile_rank
ORDER BY a.decile_rank;


-- Q1. High-value vs low-value customer profiles.
WITH segment_profile AS (
    SELECT
        "Value_Segment",
        "Age_Group",
        COUNT(*) AS customers,
        ROUND(AVG("Annual_Spend"), 2) AS avg_annual_spend,
        ROUND(AVG("True_Lifetime_Value"), 2) AS avg_ltv,
        ROUND(AVG("Previous Purchases"), 2) AS avg_previous_purchases,
        ROUND(AVG("Relative_Loyalty"), 2) AS avg_peer_loyalty,
        ROUND(100.0 * AVG(CASE WHEN "Tenure_Segment" = 'Veteran' THEN 1 ELSE 0 END), 2) AS veteran_density_pct,
        ROUND(100.0 * AVG(CASE WHEN "Subscription Status" = 'yes' THEN 1 ELSE 0 END), 2) AS subscription_rate_pct,
        ROUND(100.0 * AVG(is_incentivized), 2) AS promo_dependency_pct,
        ROUND(100.0 * AVG(is_silent_discount), 2) AS silent_discount_pct,
        ROUND(AVG("Review Rating"), 2) AS avg_rating
    FROM master_data
    GROUP BY "Value_Segment", "Age_Group"
)
SELECT
    *,
    CASE
        WHEN "Value_Segment" IN ('VIP', 'Premium') AND veteran_density_pct >= 50 THEN 'High-value repeat profile'
        WHEN "Value_Segment" = 'Budget' AND promo_dependency_pct >= 45 THEN 'Low-value discount profile'
        WHEN subscription_rate_pct >= 25 AND avg_previous_purchases >= 25 THEN 'Upsell-ready repeat profile'
        ELSE 'Stable middle profile'
    END AS profile_interpretation
FROM segment_profile
ORDER BY avg_ltv DESC;


-- Q2. Season and category tenure relationships.
WITH season_category_tenure AS (
    SELECT
        "Season",
        "Category",
        "Tenure_Segment",
        COUNT(*) AS customer_volume,
        ROUND(AVG("Previous Purchases"), 2) AS avg_previous_purchases,
        ROUND(AVG("Annual_Spend"), 2) AS avg_annual_spend,
        ROUND(AVG("True_Lifetime_Value"), 2) AS avg_ltv,
        ROUND(100.0 * AVG(is_incentivized), 2) AS promo_dependency_pct,
        ROUND(AVG("Review Rating"), 2) AS avg_rating
    FROM master_data
    WHERE "Tenure_Segment" IN ('Newcomer', 'Veteran')
    GROUP BY "Season", "Category", "Tenure_Segment"
)
SELECT
    *,
    CASE
        WHEN "Tenure_Segment" = 'Newcomer' AND promo_dependency_pct >= 45 THEN 'Promo-led acquisition context'
        WHEN "Tenure_Segment" = 'Veteran' AND avg_ltv >= (SELECT AVG("True_Lifetime_Value") FROM master_data) THEN 'Retention-strength context'
        ELSE 'Mixed context'
    END AS tenure_context
FROM season_category_tenure
ORDER BY customer_volume DESC, avg_ltv DESC;


-- Q3. Geographic demand quality.
WITH geo_stats AS (
    SELECT
        "Location",
        COUNT(*) AS customers,
        ROUND(AVG("Annual_Spend"), 2) AS avg_annual_spend,
        ROUND(SUM("Annual_Spend"), 2) AS total_annual_spend,
        ROUND(100.0 * AVG(is_incentivized), 2) AS promo_dependency_pct,
        ROUND(100.0 * SUM(CASE WHEN is_incentivized = 0 THEN "Annual_Spend" ELSE 0 END) / SUM("Annual_Spend"), 2) AS organic_revenue_pct,
        ROUND(AVG("Review Rating"), 2) AS avg_rating,
        ROUND(AVG("True_Lifetime_Value"), 2) AS avg_ltv
    FROM master_data
    GROUP BY "Location"
),
benchmarks AS (
    SELECT
        AVG(avg_annual_spend) AS market_avg_spend,
        AVG(promo_dependency_pct) AS market_avg_promo_dependency,
        AVG(avg_rating) AS market_avg_rating
    FROM geo_stats
)
SELECT
    g.*,
    CASE
        WHEN g.avg_annual_spend >= b.market_avg_spend
         AND g.promo_dependency_pct < b.market_avg_promo_dependency
         AND g.avg_rating >= b.market_avg_rating THEN 'Organic Opportunity'
        WHEN g.avg_annual_spend >= b.market_avg_spend
         AND g.promo_dependency_pct >= b.market_avg_promo_dependency THEN 'Discount-Fueled Volume'
        WHEN g.promo_dependency_pct < b.market_avg_promo_dependency THEN 'Low-Discount Niche'
        ELSE 'Low-Priority Promo Market'
    END AS market_classification
FROM geo_stats g
CROSS JOIN benchmarks b
ORDER BY market_classification, total_annual_spend DESC;


-- Q4. Founder dashboard: customer pyramid.
SELECT
    "Value_Segment",
    COUNT(*) AS customers,
    ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM master_data), 2) AS customer_share_pct,
    ROUND(SUM("Annual_Spend"), 2) AS annual_spend,
    ROUND(100.0 * SUM("Annual_Spend") / (SELECT SUM("Annual_Spend") FROM master_data), 2) AS spend_share_pct,
    ROUND(AVG("Annual_Spend"), 2) AS avg_annual_spend,
    ROUND(AVG("True_Lifetime_Value"), 2) AS avg_ltv
FROM master_data
GROUP BY "Value_Segment"
ORDER BY CASE "Value_Segment"
    WHEN 'VIP' THEN 1 WHEN 'Premium' THEN 2 WHEN 'Standard' THEN 3 WHEN 'Budget' THEN 4 ELSE 5 END;


-- Q5. Founder dashboard: promo dependency vs retention proxy.
SELECT
    "Value_Segment",
    "Age_Group",
    COUNT(*) AS customers,
    ROUND(100.0 * AVG(is_incentivized), 2) AS promo_dependency_pct,
    ROUND(100.0 * AVG(CASE WHEN "Tenure_Segment" = 'Veteran' THEN 1 ELSE 0 END), 2) AS retention_proxy_pct,
    ROUND(AVG("Previous Purchases"), 2) AS avg_previous_purchases,
    ROUND(AVG("True_Lifetime_Value"), 2) AS avg_ltv
FROM master_data
GROUP BY "Value_Segment", "Age_Group"
ORDER BY promo_dependency_pct ASC, retention_proxy_pct DESC;


-- Q6. Founder dashboard: category funnel.
SELECT
    "Category",
    COUNT(*) AS customers,
    ROUND(100.0 * AVG(CASE WHEN "Tenure_Segment" = 'Newcomer' THEN 1 ELSE 0 END), 2) AS newcomer_share_pct,
    ROUND(100.0 * AVG(CASE WHEN "Tenure_Segment" = 'Veteran' THEN 1 ELSE 0 END), 2) AS veteran_share_pct,
    ROUND(AVG("Previous Purchases"), 2) AS avg_previous_purchases,
    ROUND(AVG("Annual_Spend"), 2) AS avg_annual_spend,
    ROUND(100.0 * AVG(is_incentivized), 2) AS promo_dependency_pct,
    CASE
        WHEN AVG(CASE WHEN "Tenure_Segment" = 'Newcomer' THEN 1 ELSE 0 END) >= 0.55 THEN 'Entry category'
        WHEN AVG(CASE WHEN "Tenure_Segment" = 'Veteran' THEN 1 ELSE 0 END) >= 0.55 THEN 'Retention category'
        ELSE 'Balanced category'
    END AS funnel_role
FROM master_data
GROUP BY "Category"
ORDER BY veteran_share_pct DESC, avg_annual_spend DESC;


-- Q7. Retention playbook: promotional sunset candidates.
WITH segment_stats AS (
    SELECT
        "Value_Segment",
        "Age_Group",
        COUNT(*) AS customers,
        ROUND(AVG("Annual_Spend"), 2) AS avg_annual_spend,
        ROUND(AVG("True_Lifetime_Value"), 2) AS avg_ltv,
        ROUND(100.0 * AVG(is_incentivized), 2) AS promo_dependency_pct,
        ROUND(100.0 * AVG(CASE WHEN "Tenure_Segment" = 'Veteran' THEN 1 ELSE 0 END), 2) AS retention_proxy_pct,
        ROUND(AVG("Review Rating"), 2) AS avg_rating
    FROM master_data
    GROUP BY "Value_Segment", "Age_Group"
)
SELECT
    *,
    CASE
        WHEN "Value_Segment" IN ('VIP', 'Premium') AND retention_proxy_pct >= 50 AND promo_dependency_pct <= 45
            THEN 'Phase 1: reduce promo depth by 10-15 pct over 30 days'
        WHEN "Value_Segment" IN ('VIP', 'Premium') AND retention_proxy_pct >= 50
            THEN 'Phase 2: test smaller private offers over 60 days'
        WHEN retention_proxy_pct >= 55 AND avg_rating >= 3.7
            THEN 'Phase 3: replace discounts with loyalty perks over 90 days'
        ELSE 'Do not sunset yet'
    END AS promo_sunset_action,
    'Track retention proxy, promo dependency pct, rating, and annual spend per customer' AS success_metric,
    'Trade-off: margin may improve, but order volume can fall if the segment was discount-trained' AS trade_off
FROM segment_stats
ORDER BY CASE WHEN promo_sunset_action = 'Do not sunset yet' THEN 2 ELSE 1 END, avg_ltv DESC;


-- Q8. Retention playbook: ideal customer profile.
WITH icp_segments AS (
    SELECT
        "Age_Group",
        "Category",
        "Value_Segment",
        "Tenure_Segment",
        COUNT(*) AS customers,
        ROUND(AVG("Annual_Spend"), 2) AS avg_annual_spend,
        ROUND(AVG("True_Lifetime_Value"), 2) AS avg_ltv,
        ROUND(AVG("Previous Purchases"), 2) AS avg_previous_purchases,
        ROUND(100.0 * AVG(is_incentivized), 2) AS promo_dependency_pct,
        ROUND(100.0 * AVG(CASE WHEN "Subscription Status" = 'yes' THEN 1 ELSE 0 END), 2) AS subscription_rate_pct,
        ROUND(AVG("Review Rating"), 2) AS avg_rating
    FROM master_data
    GROUP BY "Age_Group", "Category", "Value_Segment", "Tenure_Segment"
)
SELECT
    *,
    CASE
        WHEN "Value_Segment" IN ('VIP', 'Premium') AND "Tenure_Segment" = 'Veteran' AND promo_dependency_pct <= 45 THEN 'Primary ICP'
        WHEN "Value_Segment" IN ('VIP', 'Premium') AND avg_rating >= 3.7 THEN 'Secondary ICP'
        ELSE 'Not ICP'
    END AS icp_priority
FROM icp_segments
WHERE customers >= 10
ORDER BY CASE icp_priority WHEN 'Primary ICP' THEN 1 WHEN 'Secondary ICP' THEN 2 ELSE 3 END,
         avg_ltv DESC,
         avg_annual_spend DESC;
