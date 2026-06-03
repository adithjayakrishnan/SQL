-- =============================================================================
-- ENHANCED CUSTOMER INTELLIGENCE SQL LAYER  (v2)
-- =============================================================================
-- Target engine : SQLite (in-memory or file)
-- Source table  : master_data
--
-- Column groups used:
--   Original  – Customer ID, Age, Gender, Item Purchased, Category,
--               Purchase Amount (USD), Location, Size, Color, Season,
--               Review Rating, Subscription Status, Shipping Type,
--               Discount Applied, Promo Code Used, Previous Purchases,
--               Payment Method, Frequency of Purchases
--
--   Engineered (v1) – Annual_Spend, freq_multiplier, is_incentivized,
--               True_Lifetime_Value, Age_Group, Relative_Loyalty,
--               Value_Segment, is_express_shipping, Tenure_Segment,
--               is_silent_discount, is_tech_pay, is_credit_card,
--               is_vip, vip_revenue
--
--   Engineered (v2 — enhanced pipeline) –
--               Promo_Dependency_Score, is_double_incentivized, Organic_Buyer,
--               Satisfaction_Tier, Rating_vs_Category_Avg, is_promoter,
--               is_detractor, Shipping_Premium, Convenience_Score, Region,
--               State_Customer_Density, Purchase_Velocity, Maturity_Score,
--               Loyalty_Score_A, Loyalty_Score_B, Customer_Segment,
--               Revenue_Per_Purchase, Spend_Intensity
--
-- Design rules:
--   • Every label maps to observable variables — no assumed labels.
--   • CTEs for readability; window functions for ranking / percentiles.
--   • All decimals rounded to 2 places.
--   • SQLite-compatible (no FULL OUTER JOIN, no PIVOT, no stored procs).
-- =============================================================================


-- #############################################################################
-- Q0: LOYALTY MODEL A vs B — DECILE BENCHMARK
-- #############################################################################
-- Business question:
--   Which loyalty scoring model (Loyalty_Score_A: peer-velocity based, or
--   Loyalty_Score_B: value-weighted) better separates high-value from
--   low-value customers?  A wider LTV spread across deciles = better model.
--
-- How a founder uses this:
--   Pick the model whose top-decile LTV is furthest from its bottom-decile
--   LTV.  That model becomes the basis for loyalty tiers and rewards.
-- -----------------------------------------------------------------------------

WITH deciled AS (
    SELECT
        "Customer ID",
        NTILE(10) OVER (ORDER BY Loyalty_Score_A DESC) AS decile_a,
        NTILE(10) OVER (ORDER BY Loyalty_Score_B DESC) AS decile_b,
        True_Lifetime_Value,
        Annual_Spend,
        Promo_Dependency_Score,
        "Review Rating"
    FROM master_data
),
model_a AS (
    SELECT
        decile_a                                       AS decile_rank,
        ROUND(AVG(True_Lifetime_Value), 2)             AS avg_ltv_a,
        ROUND(AVG(Annual_Spend), 2)                    AS avg_spend_a,
        ROUND(AVG(Promo_Dependency_Score), 2)          AS avg_promo_dep_a,
        ROUND(AVG("Review Rating"), 2)                 AS avg_rating_a
    FROM deciled
    GROUP BY decile_a
),
model_b AS (
    SELECT
        decile_b                                       AS decile_rank,
        ROUND(AVG(True_Lifetime_Value), 2)             AS avg_ltv_b,
        ROUND(AVG(Annual_Spend), 2)                    AS avg_spend_b,
        ROUND(AVG(Promo_Dependency_Score), 2)          AS avg_promo_dep_b,
        ROUND(AVG("Review Rating"), 2)                 AS avg_rating_b
    FROM deciled
    GROUP BY decile_b
)
SELECT
    a.decile_rank,
    -- Model A metrics
    a.avg_ltv_a,
    a.avg_spend_a,
    a.avg_promo_dep_a,
    a.avg_rating_a,
    -- Model B metrics
    b.avg_ltv_b,
    b.avg_spend_b,
    b.avg_promo_dep_b,
    b.avg_rating_b,
    -- Lift: positive means Model B separates LTV better at this decile
    ROUND(b.avg_ltv_b - a.avg_ltv_a, 2)               AS model_b_ltv_lift
FROM model_a a
JOIN model_b b
  ON a.decile_rank = b.decile_rank
ORDER BY a.decile_rank;


-- #############################################################################
-- Q1: HIGH-VALUE vs LOW-VALUE CUSTOMER PROFILE COMPARISON
-- #############################################################################
-- Business question:
--   What concretely differentiates VIP + Premium customers from Budget +
--   Standard customers?  Surface the behavioural gap so the founder knows
--   which levers (subscription, promo reduction, loyalty programs) move
--   customers up the value ladder.
-- -----------------------------------------------------------------------------

WITH segment_buckets AS (
    SELECT
        CASE
            WHEN Value_Segment IN ('VIP', 'Premium')    THEN 'High-Value'
            WHEN Value_Segment IN ('Budget', 'Standard') THEN 'Low-Value'
        END                                              AS value_tier,
        *
    FROM master_data
),
profile AS (
    SELECT
        value_tier,
        COUNT(*)                                                                 AS customers,
        ROUND(AVG(Annual_Spend), 2)                                              AS avg_annual_spend,
        ROUND(AVG(True_Lifetime_Value), 2)                                       AS avg_ltv,
        ROUND(AVG("Previous Purchases"), 2)                                      AS avg_previous_purchases,
        ROUND(100.0 * AVG(CASE WHEN Tenure_Segment = 'Veteran' THEN 1 ELSE 0 END), 2) AS veteran_density_pct,
        ROUND(100.0 * AVG(CASE WHEN "Subscription Status" = 'yes' THEN 1 ELSE 0 END), 2) AS subscription_rate_pct,
        ROUND(AVG(Promo_Dependency_Score), 2)                                    AS avg_promo_dependency,
        ROUND(AVG("Review Rating"), 2)                                           AS avg_rating,
        ROUND(AVG(Loyalty_Score_A), 2)                                           AS avg_loyalty_score
    FROM segment_buckets
    GROUP BY value_tier
)
SELECT
    *,
    CASE
        WHEN value_tier = 'High-Value' AND avg_promo_dependency < 0.4 AND subscription_rate_pct >= 25
            THEN 'Organically loyal — protect with experience, not discounts'
        WHEN value_tier = 'High-Value' AND avg_promo_dependency >= 0.4
            THEN 'High-value but promo-trained — sunset promos gradually'
        WHEN value_tier = 'Low-Value' AND avg_previous_purchases >= 15
            THEN 'Repeat but low-spend — upsell with bundles or premium tiers'
        WHEN value_tier = 'Low-Value' AND avg_previous_purchases < 15
            THEN 'Low engagement — re-activation or acquisition cost review needed'
        ELSE 'Review manually'
    END AS profile_interpretation
FROM profile
ORDER BY avg_ltv DESC;


-- #############################################################################
-- Q2: REPEAT PURCHASE BEHAVIOR ANALYSIS
-- #############################################################################
-- Business question:
--   How do customer behaviours (spend, promo dependency, satisfaction,
--   subscription) evolve as they accumulate more purchases?
--   This maps the maturity curve and reveals when customers "tip" into
--   higher-value habits.
-- -----------------------------------------------------------------------------

WITH purchase_bands AS (
    SELECT
        *,
        CASE
            WHEN "Previous Purchases" BETWEEN 0  AND 5  THEN '01. New (0–5)'
            WHEN "Previous Purchases" BETWEEN 6  AND 15 THEN '02. Developing (6–15)'
            WHEN "Previous Purchases" BETWEEN 16 AND 30 THEN '03. Established (16–30)'
            WHEN "Previous Purchases" > 30               THEN '04. Power (31+)'
        END AS purchase_band
    FROM master_data
)
SELECT
    purchase_band,
    COUNT(*)                                                                     AS customers,
    ROUND(AVG(Annual_Spend), 2)                                                  AS avg_annual_spend,
    ROUND(AVG(True_Lifetime_Value), 2)                                           AS avg_ltv,
    ROUND(AVG(Promo_Dependency_Score), 2)                                        AS avg_promo_dependency,
    ROUND(100.0 * AVG(Organic_Buyer), 2)                                         AS organic_buyer_pct,
    ROUND(AVG("Review Rating"), 2)                                               AS avg_rating,
    ROUND(100.0 * AVG(CASE WHEN "Subscription Status" = 'yes' THEN 1 ELSE 0 END), 2) AS subscription_pct,
    ROUND(AVG(Loyalty_Score_A), 2)                                               AS avg_loyalty_score,
    -- Maturity insight: how each band compares to overall average
    ROUND(AVG(True_Lifetime_Value)
        - (SELECT AVG(True_Lifetime_Value) FROM master_data), 2)                 AS ltv_vs_avg
FROM purchase_bands
GROUP BY purchase_band
ORDER BY purchase_band;


-- #############################################################################
-- Q3: CATEGORY × SEASON ASSOCIATION MATRIX
-- #############################################################################
-- Business question:
--   Which product categories peak in which seasons?  Where are the
--   above-average and below-average spend pockets?  This drives inventory
--   planning, marketing calendar, and seasonal promo allocation.
-- -----------------------------------------------------------------------------

WITH cross_tab AS (
    SELECT
        "Category",
        "Season",
        COUNT(*)                                       AS txn_volume,
        ROUND(AVG("Purchase Amount (USD)"), 2)         AS avg_spend,
        ROUND(AVG("Review Rating"), 2)                 AS avg_rating
    FROM master_data
    GROUP BY "Category", "Season"
),
overall AS (
    SELECT ROUND(AVG("Purchase Amount (USD)"), 2) AS global_avg_spend
    FROM master_data
),
ranked AS (
    SELECT
        ct.*,
        o.global_avg_spend,
        RANK() OVER (
            PARTITION BY ct."Category"
            ORDER BY ct.txn_volume DESC
        )                                              AS season_rank_by_volume,
        CASE
            WHEN ct.avg_spend >= o.global_avg_spend THEN 'Above Average'
            ELSE 'Below Average'
        END                                            AS spend_vs_avg
    FROM cross_tab ct
    CROSS JOIN overall o
)
SELECT
    "Category",
    "Season",
    txn_volume,
    avg_spend,
    avg_rating,
    global_avg_spend,
    spend_vs_avg,
    season_rank_by_volume,
    CASE
        WHEN season_rank_by_volume = 1 THEN '★ Peak Season'
        ELSE ''
    END                                                AS peak_flag
FROM ranked
ORDER BY "Category", season_rank_by_volume;


-- #############################################################################
-- Q4: GEOGRAPHIC DEMAND QUALITY ANALYSIS
-- #############################################################################
-- Business question:
--   At the Region level, where does the brand have organic strength vs
--   discount dependency?  Then drill into the top 10 states by revenue
--   for operational granularity.
-- -----------------------------------------------------------------------------

-- Part A: Regional overview
WITH region_stats AS (
    SELECT
        Region,
        COUNT(*)                                                                 AS customers,
        ROUND(SUM(Annual_Spend), 2)                                              AS total_revenue,
        ROUND(AVG(Annual_Spend), 2)                                              AS avg_annual_spend,
        ROUND(AVG(Promo_Dependency_Score), 2)                                    AS avg_promo_dependency,
        ROUND(100.0 * AVG(Organic_Buyer), 2)                                    AS organic_buyer_pct,
        ROUND(AVG("Review Rating"), 2)                                           AS avg_satisfaction,
        ROUND(AVG(True_Lifetime_Value), 2)                                       AS avg_ltv
    FROM master_data
    GROUP BY Region
),
region_benchmarks AS (
    SELECT
        AVG(avg_annual_spend)      AS bm_spend,
        AVG(avg_promo_dependency)  AS bm_promo,
        AVG(customers)             AS bm_volume
    FROM region_stats
)
SELECT
    r.*,
    CASE
        WHEN r.avg_promo_dependency < rb.bm_promo AND r.avg_annual_spend >= rb.bm_spend
            THEN 'Organic Stronghold'
        WHEN r.avg_promo_dependency >= rb.bm_promo AND r.avg_annual_spend >= rb.bm_spend
            THEN 'Discount-Dependent'
        WHEN r.customers < rb.bm_volume AND r.avg_ltv >= (SELECT AVG(True_Lifetime_Value) FROM master_data)
            THEN 'Emerging'
        ELSE 'Underperforming'
    END AS region_classification
FROM region_stats r
CROSS JOIN region_benchmarks rb
ORDER BY total_revenue DESC;

-- Part B: Top-10 states by revenue (drill-down)
SELECT
    "Location"                                                                   AS state,
    Region,
    COUNT(*)                                                                     AS customers,
    ROUND(SUM(Annual_Spend), 2)                                                  AS total_revenue,
    ROUND(AVG(Annual_Spend), 2)                                                  AS avg_annual_spend,
    ROUND(AVG(Promo_Dependency_Score), 2)                                        AS avg_promo_dependency,
    ROUND(100.0 * AVG(Organic_Buyer), 2)                                         AS organic_buyer_pct,
    ROUND(AVG("Review Rating"), 2)                                               AS avg_rating,
    ROUND(AVG(True_Lifetime_Value), 2)                                           AS avg_ltv
FROM master_data
GROUP BY "Location", Region
ORDER BY total_revenue DESC
LIMIT 10;


-- #############################################################################
-- Q5: PROMO DEPENDENCY DEEP DIVE
-- #############################################################################
-- Business question:
--   How much lifetime value are we leaving on the table by over-discounting?
--   Compare organic buyers, single-incentivized, and double-incentivized
--   customers to quantify the "promo tax."
-- -----------------------------------------------------------------------------

WITH promo_segments AS (
    SELECT
        CASE
            WHEN Organic_Buyer = 1                   THEN '1. Organic'
            WHEN is_double_incentivized = 1          THEN '3. Double-Incentivized'
            WHEN is_incentivized = 1                 THEN '2. Single-Incentivized'
            ELSE '1. Organic'
        END                                          AS promo_group,
        *
    FROM master_data
),
segment_metrics AS (
    SELECT
        promo_group,
        COUNT(*)                                                                 AS customers,
        ROUND(AVG(Annual_Spend), 2)                                              AS avg_annual_spend,
        ROUND(AVG(True_Lifetime_Value), 2)                                       AS avg_ltv,
        ROUND(AVG("Review Rating"), 2)                                           AS avg_rating,
        ROUND(100.0 * AVG(CASE WHEN "Subscription Status" = 'yes' THEN 1 ELSE 0 END), 2) AS subscription_pct,
        ROUND(100.0 * AVG(is_express_shipping), 2)                               AS express_shipping_pct
    FROM promo_segments
    GROUP BY promo_group
),
organic_ltv AS (
    SELECT avg_ltv AS organic_avg_ltv
    FROM segment_metrics
    WHERE promo_group = '1. Organic'
)
SELECT
    sm.*,
    -- Promo tax: how much LTV is lost compared to organic customers
    ROUND(o.organic_avg_ltv - sm.avg_ltv, 2)         AS promo_tax_vs_organic,
    CASE
        WHEN sm.promo_group = '1. Organic'
            THEN 'Baseline — highest margin potential'
        WHEN sm.promo_group = '2. Single-Incentivized' AND (o.organic_avg_ltv - sm.avg_ltv) > 0
            THEN 'Moderate leakage — test promo reduction'
        WHEN sm.promo_group = '3. Double-Incentivized'
            THEN 'Heavy leakage — prioritize sunset strategy'
        ELSE 'Neutral — monitor'
    END                                              AS action_commentary
FROM segment_metrics sm
CROSS JOIN organic_ltv o
ORDER BY sm.promo_group;


-- #############################################################################
-- Q6: CUSTOMER SEGMENT SCORECARD
-- #############################################################################
-- Business question:
--   Executive summary — where does the revenue sit across customer segments?
--   What is each segment's contribution, promo dependency, and satisfaction?
--   This is the first slide in any board deck.
-- -----------------------------------------------------------------------------

WITH segment_totals AS (
    SELECT
        COUNT(*)           AS total_customers,
        SUM(Annual_Spend)  AS total_revenue
    FROM master_data
),
segment_detail AS (
    SELECT
        Customer_Segment,
        COUNT(*)                                                                 AS customers,
        ROUND(100.0 * COUNT(*) / st.total_customers, 2)                          AS pct_of_total,
        ROUND(AVG(True_Lifetime_Value), 2)                                       AS avg_ltv,
        ROUND(SUM(Annual_Spend), 2)                                              AS total_revenue,
        ROUND(100.0 * SUM(Annual_Spend) / st.total_revenue, 2)                   AS revenue_share_pct,
        ROUND(AVG(Promo_Dependency_Score), 2)                                    AS avg_promo_dependency,
        ROUND(AVG("Review Rating"), 2)                                           AS avg_rating,
        ROUND(AVG(Loyalty_Score_A), 2)                                           AS avg_loyalty_score
    FROM master_data
    CROSS JOIN segment_totals st
    GROUP BY Customer_Segment
)
SELECT
    *,
    CASE
        WHEN revenue_share_pct >= 30
            THEN 'Core revenue driver — protect at all costs'
        WHEN revenue_share_pct >= 15
            THEN 'Major contributor — invest in growth'
        WHEN revenue_share_pct >= 5
            THEN 'Moderate segment — optimise unit economics'
        ELSE 'Tail segment — evaluate cost to serve'
    END AS segment_commentary
FROM segment_detail
ORDER BY revenue_share_pct DESC;


-- #############################################################################
-- Q7: PROMOTIONAL SUNSET CANDIDATES
-- #############################################################################
-- Business question:
--   Which customer segments can we safely reduce promos for without losing
--   them?  Look for the paradox: high promo usage BUT also high satisfaction
--   and repeat purchase signals.  These customers are organically loyal
--   despite being promo-trained — the promos are wasted margin.
-- -----------------------------------------------------------------------------

WITH segment_stats AS (
    SELECT
        Customer_Segment,
        Value_Segment,
        Tenure_Segment,
        COUNT(*)                                                                 AS customers,
        ROUND(AVG(Annual_Spend), 2)                                              AS avg_annual_spend,
        ROUND(AVG(True_Lifetime_Value), 2)                                       AS avg_ltv,
        ROUND(AVG(Promo_Dependency_Score), 2)                                    AS avg_promo_dependency,
        ROUND(AVG("Previous Purchases"), 2)                                      AS avg_previous_purchases,
        ROUND(AVG("Review Rating"), 2)                                           AS avg_rating,
        ROUND(100.0 * AVG(CASE WHEN "Subscription Status" = 'yes' THEN 1 ELSE 0 END), 2) AS subscription_pct,
        ROUND(100.0 * AVG(Organic_Buyer), 2)                                     AS organic_buyer_pct
    FROM master_data
    GROUP BY Customer_Segment, Value_Segment, Tenure_Segment
),
sunset_scored AS (
    SELECT
        *,
        -- A segment is a sunset candidate when promo dependency is above median
        -- but organic loyalty signals (rating, repeat purchases) are also strong
        CASE
            WHEN avg_promo_dependency >= 0.4
             AND avg_rating >= 3.5
             AND avg_previous_purchases >= 15
             AND Value_Segment IN ('VIP', 'Premium')
                THEN 'Phase 1: Immediate — low risk, high loyalty signals despite promos'
            WHEN avg_promo_dependency >= 0.4
             AND avg_rating >= 3.3
             AND avg_previous_purchases >= 10
                THEN 'Phase 2: 30-day test — moderate risk, monitor rating closely'
            WHEN avg_promo_dependency >= 0.3
             AND avg_rating >= 3.0
             AND Tenure_Segment = 'Veteran'
                THEN 'Phase 3: 90-day gradual — veteran base but lower confidence'
            ELSE 'Not a sunset candidate — promos still driving behaviour'
        END AS sunset_phase,

        CASE
            WHEN avg_promo_dependency >= 0.4 AND avg_rating >= 3.5
                THEN 'Trade-off: Margin improves immediately; volume risk is low given high satisfaction'
            WHEN avg_promo_dependency >= 0.4 AND avg_rating < 3.5
                THEN 'Trade-off: Removing promos may accelerate churn — satisfaction is not a safety net'
            WHEN avg_promo_dependency < 0.4
                THEN 'Trade-off: Minimal — these customers are already semi-organic'
            ELSE 'Trade-off: Evaluate case by case'
        END AS trade_off_commentary
    FROM segment_stats
)
SELECT *
FROM sunset_scored
ORDER BY
    CASE
        WHEN sunset_phase LIKE 'Phase 1%' THEN 1
        WHEN sunset_phase LIKE 'Phase 2%' THEN 2
        WHEN sunset_phase LIKE 'Phase 3%' THEN 3
        ELSE 4
    END,
    avg_ltv DESC;


-- #############################################################################
-- Q8: IDEAL CUSTOMER PROFILE (ICP)
-- #############################################################################
-- Business question:
--   Who is our ideal customer?  Intersection of high LTV (top 30%), low promo
--   dependency (below median), high satisfaction (≥ 3.5 rating), and repeat
--   purchaser (≥ 15 previous purchases).  Profile them so marketing can
--   build a look-alike targeting brief.
-- -----------------------------------------------------------------------------

WITH thresholds AS (
    -- Compute the top-30% LTV cutoff and median promo dependency
    SELECT
        (SELECT True_Lifetime_Value
         FROM (SELECT True_Lifetime_Value,
                      NTILE(10) OVER (ORDER BY True_Lifetime_Value DESC) AS decile
               FROM master_data)
         WHERE decile = 3
         ORDER BY True_Lifetime_Value ASC
         LIMIT 1)                                     AS ltv_p70,
        -- Approximate median via NTILE(2)
        (SELECT MAX(Promo_Dependency_Score)
         FROM (SELECT Promo_Dependency_Score,
                      NTILE(2) OVER (ORDER BY Promo_Dependency_Score ASC) AS half
               FROM master_data)
         WHERE half = 1)                              AS promo_median
),
icp_customers AS (
    SELECT
        m.*
    FROM master_data m
    CROSS JOIN thresholds t
    WHERE m.True_Lifetime_Value    >= t.ltv_p70
      AND m.Promo_Dependency_Score <= t.promo_median
      AND m."Review Rating"        >= 3.5
      AND m."Previous Purchases"   >= 15
),
icp_profile AS (
    SELECT
        Age_Group,
        Gender,
        "Category"                                     AS top_category,
        "Payment Method"                               AS payment_method,
        "Shipping Type"                                AS shipping_preference,
        Region,
        "Subscription Status"                          AS subscription_status,
        COUNT(*)                                       AS icp_count,
        ROUND(AVG(True_Lifetime_Value), 2)             AS avg_ltv,
        ROUND(AVG(Annual_Spend), 2)                    AS avg_annual_spend,
        ROUND(AVG(Promo_Dependency_Score), 2)          AS avg_promo_dependency,
        ROUND(AVG("Review Rating"), 2)                 AS avg_rating,
        ROUND(AVG("Previous Purchases"), 2)            AS avg_previous_purchases
    FROM icp_customers
    GROUP BY Age_Group, Gender, "Category", "Payment Method",
             "Shipping Type", Region, "Subscription Status"
)
SELECT
    *,
    RANK() OVER (ORDER BY icp_count DESC)              AS profile_rank
FROM icp_profile
ORDER BY icp_count DESC
LIMIT 25;


-- #############################################################################
-- Q9: CUSTOMER PYRAMID FOR DASHBOARD
-- #############################################################################
-- Business question:
--   Classic 4-tier revenue pyramid.  What share of customers generates what
--   share of revenue?  The concentration ratio shows if the brand is
--   dangerously top-heavy or healthily diversified.
-- -----------------------------------------------------------------------------

WITH pyramid AS (
    SELECT
        Value_Segment,
        COUNT(*)                                       AS customers,
        ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM master_data), 2)
                                                       AS customer_share_pct,
        ROUND(SUM(Annual_Spend), 2)                    AS total_revenue,
        ROUND(100.0 * SUM(Annual_Spend) / (SELECT SUM(Annual_Spend) FROM master_data), 2)
                                                       AS revenue_share_pct,
        ROUND(AVG(True_Lifetime_Value), 2)             AS avg_ltv,
        ROUND(AVG(Loyalty_Score_A), 2)                 AS avg_loyalty_score
    FROM master_data
    GROUP BY Value_Segment
),
running AS (
    SELECT
        *,
        -- Cumulative customer share (ordered by tier value)
        SUM(customer_share_pct) OVER (
            ORDER BY CASE Value_Segment
                WHEN 'VIP' THEN 1 WHEN 'Premium' THEN 2
                WHEN 'Standard' THEN 3 WHEN 'Budget' THEN 4 ELSE 5
            END
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        )                                              AS cum_customer_pct,
        -- Cumulative revenue share
        SUM(revenue_share_pct) OVER (
            ORDER BY CASE Value_Segment
                WHEN 'VIP' THEN 1 WHEN 'Premium' THEN 2
                WHEN 'Standard' THEN 3 WHEN 'Budget' THEN 4 ELSE 5
            END
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        )                                              AS cum_revenue_pct
    FROM pyramid
)
SELECT
    Value_Segment,
    customers,
    customer_share_pct,
    total_revenue,
    revenue_share_pct,
    avg_ltv,
    avg_loyalty_score,
    ROUND(cum_customer_pct, 2)                         AS cum_customer_pct,
    ROUND(cum_revenue_pct, 2)                          AS cum_revenue_pct,
    -- Concentration ratio: revenue share ÷ customer share
    -- Values > 1.0 mean the tier punches above its weight
    ROUND(revenue_share_pct / NULLIF(customer_share_pct, 0), 2)
                                                       AS concentration_ratio
FROM running
ORDER BY CASE Value_Segment
    WHEN 'VIP' THEN 1 WHEN 'Premium' THEN 2
    WHEN 'Standard' THEN 3 WHEN 'Budget' THEN 4 ELSE 5
END;


-- #############################################################################
-- Q10: CATEGORY FUNNEL ANALYSIS
-- #############################################################################
-- Business question:
--   Which product categories acquire new customers (entry categories) vs
--   retain existing ones (retention categories)?  This tells the brand
--   where to invest acquisition spend vs loyalty programmes.
-- -----------------------------------------------------------------------------

WITH category_base AS (
    SELECT
        "Category",
        COUNT(*)                                       AS total_customers,
        -- Newcomer vs Veteran split
        SUM(CASE WHEN Tenure_Segment = 'Newcomer' THEN 1 ELSE 0 END) AS newcomers,
        SUM(CASE WHEN Tenure_Segment = 'Veteran'  THEN 1 ELSE 0 END) AS veterans,
        ROUND(100.0 * AVG(CASE WHEN Tenure_Segment = 'Newcomer' THEN 1 ELSE 0 END), 2)
                                                       AS newcomer_pct,
        ROUND(100.0 * AVG(CASE WHEN Tenure_Segment = 'Veteran' THEN 1 ELSE 0 END), 2)
                                                       AS veteran_pct,
        -- Spend by tenure
        ROUND(AVG(CASE WHEN Tenure_Segment = 'Newcomer' THEN Annual_Spend END), 2)
                                                       AS avg_spend_newcomer,
        ROUND(AVG(CASE WHEN Tenure_Segment = 'Veteran' THEN Annual_Spend END), 2)
                                                       AS avg_spend_veteran,
        -- Promo dependency by tenure
        ROUND(AVG(CASE WHEN Tenure_Segment = 'Newcomer' THEN Promo_Dependency_Score END), 2)
                                                       AS promo_dep_newcomer,
        ROUND(AVG(CASE WHEN Tenure_Segment = 'Veteran' THEN Promo_Dependency_Score END), 2)
                                                       AS promo_dep_veteran,
        -- Overall metrics
        ROUND(AVG(Annual_Spend), 2)                    AS avg_spend_overall,
        ROUND(AVG("Review Rating"), 2)                 AS avg_rating
    FROM master_data
    GROUP BY "Category"
)
SELECT
    *,
    -- Spend uplift from newcomer → veteran (retention payoff)
    ROUND(COALESCE(avg_spend_veteran, 0) - COALESCE(avg_spend_newcomer, 0), 2)
                                                       AS veteran_spend_uplift,
    -- Funnel role classification
    CASE
        WHEN newcomer_pct >= 55
            THEN 'Entry Category — invest in acquisition here'
        WHEN veteran_pct >= 55
            THEN 'Retention Category — invest in loyalty here'
        ELSE 'Balanced Category — serves both roles'
    END                                                AS funnel_role,
    -- Promo dependency shift
    CASE
        WHEN COALESCE(promo_dep_veteran, 0) < COALESCE(promo_dep_newcomer, 0)
            THEN 'Positive: Promo dependency declines with maturity'
        WHEN COALESCE(promo_dep_veteran, 0) > COALESCE(promo_dep_newcomer, 0)
            THEN 'Warning: Veterans more promo-dependent than newcomers'
        ELSE 'Neutral: No meaningful shift'
    END                                                AS promo_maturity_signal
FROM category_base
ORDER BY veteran_pct DESC, avg_spend_overall DESC;
