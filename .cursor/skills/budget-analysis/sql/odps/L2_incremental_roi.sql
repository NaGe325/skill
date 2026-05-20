-- ============================================================
-- L2 · 增量 ROI · 发 vs 不发口径
-- ------------------------------------------------------------
-- 增量 GMV = 发券组 GMV - 不发券对照组 GMV
-- 实验分组通过 growth_os_log_tt.ext_map.context.flash 提取：
--   flash.ab_action = 'algo' / 'control' / 'manual'
--   flash.ab_value  = 'plan' / 'control_holdout'
-- 输出字段（每个工具一行）：
--   tool, guided_gmv, control_gmv,
--   n_treatment, n_control,
--   var_treatment, var_control,
--   consumed_budget, is_platform_funded
-- 参数：
--   ${biz_date}, ${cycle_start}
-- ============================================================
-- ⚠️ 仍然依赖 __TODO__ 占位表：
--   __TODO_BENEFIT_USAGE_TABLE__   ：拿到 tool 维度
--   __TODO_BUDGET_CONSUME_TABLE__  ：拿到 consumed_budget
-- 同时假设 growth_os_log_tt 里 module_id='SmartInvestUnifiedCapacityV1'
-- 且 ext_map.CODE='SMART_INVEST_FINAL_RESULT' 是分组真值来源。
-- ============================================================

WITH ab_assignment AS (
    -- 步骤 1：从日志表抽用户的实验分组（control vs treatment）
    SELECT
        user_id,
        log_time,
        -- 提取 flash JSON 字符串再解析
        SUBSTR(
            CAST(JSON_EXTRACT(JSON_PARSE(ext_map), '$.context') AS STRING),
            INSTR(CAST(JSON_EXTRACT(JSON_PARSE(ext_map), '$.context') AS STRING), 'flash:') + 6,
            INSTR(CAST(JSON_EXTRACT(JSON_PARSE(ext_map), '$.context') AS STRING), ';',
                  INSTR(CAST(JSON_EXTRACT(JSON_PARSE(ext_map), '$.context') AS STRING), 'flash:'))
                - INSTR(CAST(JSON_EXTRACT(JSON_PARSE(ext_map), '$.context') AS STRING), 'flash:') - 6
        ) AS flash_json,
        ROW_NUMBER() OVER (PARTITION BY user_id ORDER BY log_time DESC) AS rn
    FROM tmall_sm.growth_os_log_tt
    WHERE ds BETWEEN '${cycle_start}' AND '${biz_date}'
      AND et = '0'
      AND module_id = 'SmartInvestUnifiedCapacityV1'
      AND biz_id = 'latourSmartInvestAlgoService'
      AND CAST(JSON_EXTRACT(JSON_PARSE(ext_map), '$.CODE') AS STRING) = 'SMART_INVEST_FINAL_RESULT'
),

user_group AS (
    SELECT
        user_id,
        CAST(JSON_EXTRACT(JSON_PARSE(flash_json), '$.ab_action') AS STRING) AS ab_action,
        CAST(JSON_EXTRACT(JSON_PARSE(flash_json), '$.ab_value')  AS STRING) AS ab_value
    FROM ab_assignment
    WHERE rn = 1
      AND flash_json IS NOT NULL
      AND flash_json <> ''
),

-- 步骤 2：用户的当周期 GMV 汇总
user_gmv AS (
    SELECT
        buyer_id AS user_id,
        SUM(pay_amount)                               AS user_gmv,
        SUM(pay_amount * pay_amount)                  AS user_gmv_sq  -- for variance
    FROM txcs_cdm.dwd_tcls_trd_ord_ent_di
    WHERE ds BETWEEN '${cycle_start}' AND '${biz_date}'
      AND is_pay = 'Y'
      AND is_ver_mccard = 'N'
    GROUP BY buyer_id
),

-- 步骤 3：用户与权益工具映射
user_tool AS (
    SELECT DISTINCT
        bu.buyer_id AS user_id,
        bu.tool,
        bu.is_platform_funded
    FROM __TODO_BENEFIT_USAGE_TABLE__ bu
    WHERE bu.ds BETWEEN '${cycle_start}' AND '${biz_date}'
),

-- 步骤 4：按工具 + 分组聚合
group_stats AS (
    SELECT
        ut.tool,
        ut.is_platform_funded,
        CASE
            WHEN ug.ab_value = 'control_holdout' OR ug.ab_action = 'control'
                THEN 'control'
            ELSE 'treatment'
        END                                            AS arm,
        COUNT(DISTINCT u.user_id)                      AS n_users,
        SUM(u.user_gmv)                                AS total_gmv,
        SUM(u.user_gmv_sq)                             AS sum_sq
    FROM user_gmv u
    JOIN user_group ug ON u.user_id = ug.user_id
    JOIN user_tool ut ON u.user_id = ut.user_id
    GROUP BY ut.tool, ut.is_platform_funded,
             CASE
                 WHEN ug.ab_value = 'control_holdout' OR ug.ab_action = 'control'
                     THEN 'control'
                 ELSE 'treatment'
             END
),

pivot AS (
    SELECT
        tool,
        MAX(is_platform_funded)                                          AS is_platform_funded,
        SUM(CASE WHEN arm = 'treatment' THEN total_gmv ELSE 0 END)       AS guided_gmv,
        SUM(CASE WHEN arm = 'control'   THEN total_gmv ELSE 0 END)       AS control_gmv,
        SUM(CASE WHEN arm = 'treatment' THEN n_users   ELSE 0 END)       AS n_treatment,
        SUM(CASE WHEN arm = 'control'   THEN n_users   ELSE 0 END)       AS n_control,
        -- variance ≈ E[X²] - E[X]²
        AVG(CASE WHEN arm = 'treatment' THEN sum_sq / NULLIF(n_users,0) END)
            - POW(AVG(CASE WHEN arm = 'treatment' THEN total_gmv / NULLIF(n_users,0) END), 2)
                                                                          AS var_treatment,
        AVG(CASE WHEN arm = 'control'   THEN sum_sq / NULLIF(n_users,0) END)
            - POW(AVG(CASE WHEN arm = 'control'   THEN total_gmv / NULLIF(n_users,0) END), 2)
                                                                          AS var_control
    FROM group_stats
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
    p.tool,
    'base'                                                          AS layer,  -- TODO: 真值来自 benefit_usage.layer
    p.is_platform_funded,
    p.guided_gmv,
    p.control_gmv,
    p.n_treatment,
    p.n_control,
    p.var_treatment,
    p.var_control,
    COALESCE(b.consumed_budget, 0)                                  AS consumed_budget
FROM pivot p
LEFT JOIN budget b ON p.tool = b.tool
ORDER BY p.guided_gmv DESC
;
