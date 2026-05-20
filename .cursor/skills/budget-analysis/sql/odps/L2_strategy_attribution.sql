-- ============================================================
-- L2 · 策略贡献归因层 · 各权益工具引导 GMV / 预算消耗 / 渗透率
-- ------------------------------------------------------------
-- 输出字段（每个权益工具一行）：
--   tool                  权益工具枚举（manjian_redpacket / consumer_coupon / category_coupon / huobu）
--   layer                 'base' | 'overlay'（叠加层）
--   is_platform_funded    'Y' 平台出资 | 'N' 商家招商出资（如品类券）
--   guided_gmv            该权益工具引导 GMV（订单口径）
--   consumed_budget       该权益工具预算消耗
--   n_treatment           发券组用户数（增量测算用）
-- 参数：
--   ${biz_date}, ${cycle_start}
-- ============================================================
-- ⚠️ 本 SQL 依赖以下尚未提供文档的表，用 __TODO__ 占位：
--   __TODO_BENEFIT_USAGE_TABLE__  权益核销明细表
--                                 期望字段：order_id, buyer_id, tool, layer,
--                                          is_platform_funded, redeem_amount,
--                                          benefit_cost, ds
--   __TODO_BUDGET_CONSUME_TABLE__ 预算消耗汇总表
--                                 期望字段：tool, consumed_budget, ds
-- 替换为实际表名后即可运行。
-- ============================================================

WITH benefit_orders AS (
    -- 权益核销订单与对应订单 GMV 关联
    SELECT
        bu.tool,
        bu.layer,
        bu.is_platform_funded,
        bu.buyer_id,
        o.order_id,
        o.pay_amount,
        bu.benefit_cost
    FROM __TODO_BENEFIT_USAGE_TABLE__ bu
    JOIN txcs_cdm.dwd_tcls_trd_ord_ent_di o
      ON bu.order_id = o.order_id
     AND o.ds BETWEEN '${cycle_start}' AND '${biz_date}'
     AND o.is_pay = 'Y'
     AND o.is_ver_mccard = 'N'
    WHERE bu.ds BETWEEN '${cycle_start}' AND '${biz_date}'
),

aggregated AS (
    SELECT
        tool,
        MAX(layer)                                    AS layer,
        MAX(is_platform_funded)                       AS is_platform_funded,
        SUM(pay_amount)                               AS guided_gmv,
        SUM(benefit_cost)                             AS benefit_cost_from_orders,
        COUNT(DISTINCT buyer_id)                      AS n_treatment
    FROM benefit_orders
    GROUP BY tool
),

budget AS (
    SELECT
        tool,
        SUM(consumed_budget) AS consumed_budget
    FROM __TODO_BUDGET_CONSUME_TABLE__
    WHERE ds BETWEEN '${cycle_start}' AND '${biz_date}'
    GROUP BY tool
)

SELECT
    a.tool,
    a.layer,
    a.is_platform_funded,
    a.guided_gmv,
    -- 预算消耗优先用预算表，缺失则回退到核销明细
    COALESCE(b.consumed_budget, a.benefit_cost_from_orders) AS consumed_budget,
    a.n_treatment
FROM aggregated a
LEFT JOIN budget b ON a.tool = b.tool
ORDER BY a.guided_gmv DESC
;
