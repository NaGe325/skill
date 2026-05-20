-- ============================================================
-- L3 · 动作效率拆解 · 曝光 × 领取率 × 转化率 × 笔单价 × 频次
-- ------------------------------------------------------------
-- 输出字段（当前周期 + 去年同期对照）：
--   exposure_uv          曝光去重 UV
--   claim_uv             领取 UV
--   redeem_orders        核销订单数
--   redeem_users         独立核销用户数
--   guided_amount        权益订单总金额
--   exposure_uv_yoy      去年同期 各项 同名 _yoy 字段
--   claim_uv_yoy
--   redeem_orders_yoy
--   redeem_users_yoy
--   guided_amount_yoy
-- 参数：
--   ${biz_date}, ${cycle_start}
-- ============================================================
-- ⚠️ 依赖以下 __TODO__ 占位表：
--   __TODO_BENEFIT_EXPOSURE_TABLE__   ：曝光明细
--                                      期望字段：user_id, ds, channel, activity_id
--   __TODO_BENEFIT_CLAIM_TABLE__      ：领取明细
--                                      期望字段：user_id, ds, benefit_id
--   __TODO_BENEFIT_USAGE_TABLE__      ：核销明细
--                                      期望字段：buyer_id, order_id, redeem_amount, ds
-- 当前 SQL 假设按【整体】统计；如需分工具，加 GROUP BY tool。
-- ============================================================

WITH yoy_ranges AS (
    SELECT
        '${cycle_start}'                                                              AS cs_curr,
        '${biz_date}'                                                                 AS bd_curr,
        TO_CHAR(DATEADD(TO_DATE('${cycle_start}','yyyymmdd'),-365,'dd'),'yyyymmdd')   AS cs_yoy,
        TO_CHAR(DATEADD(TO_DATE('${biz_date}','yyyymmdd'),-365,'dd'),'yyyymmdd')      AS bd_yoy
),

exposure_curr AS (
    SELECT COUNT(DISTINCT user_id) AS exposure_uv
    FROM __TODO_BENEFIT_EXPOSURE_TABLE__
    WHERE ds BETWEEN '${cycle_start}' AND '${biz_date}'
),
exposure_yoy AS (
    SELECT COUNT(DISTINCT user_id) AS exposure_uv_yoy
    FROM __TODO_BENEFIT_EXPOSURE_TABLE__
    WHERE ds BETWEEN
        TO_CHAR(DATEADD(TO_DATE('${cycle_start}','yyyymmdd'),-365,'dd'),'yyyymmdd')
        AND TO_CHAR(DATEADD(TO_DATE('${biz_date}','yyyymmdd'),-365,'dd'),'yyyymmdd')
),

claim_curr AS (
    SELECT COUNT(DISTINCT user_id) AS claim_uv
    FROM __TODO_BENEFIT_CLAIM_TABLE__
    WHERE ds BETWEEN '${cycle_start}' AND '${biz_date}'
),
claim_yoy AS (
    SELECT COUNT(DISTINCT user_id) AS claim_uv_yoy
    FROM __TODO_BENEFIT_CLAIM_TABLE__
    WHERE ds BETWEEN
        TO_CHAR(DATEADD(TO_DATE('${cycle_start}','yyyymmdd'),-365,'dd'),'yyyymmdd')
        AND TO_CHAR(DATEADD(TO_DATE('${biz_date}','yyyymmdd'),-365,'dd'),'yyyymmdd')
),

redeem_curr AS (
    SELECT
        COUNT(DISTINCT bu.order_id)         AS redeem_orders,
        COUNT(DISTINCT bu.buyer_id)         AS redeem_users,
        SUM(o.pay_amount)                   AS guided_amount
    FROM __TODO_BENEFIT_USAGE_TABLE__ bu
    JOIN txcs_cdm.dwd_tcls_trd_ord_ent_di o
      ON bu.order_id = o.order_id
     AND o.ds BETWEEN '${cycle_start}' AND '${biz_date}'
     AND o.is_pay = 'Y'
     AND o.is_ver_mccard = 'N'
    WHERE bu.ds BETWEEN '${cycle_start}' AND '${biz_date}'
),
redeem_yoy AS (
    SELECT
        COUNT(DISTINCT bu.order_id)         AS redeem_orders_yoy,
        COUNT(DISTINCT bu.buyer_id)         AS redeem_users_yoy,
        SUM(o.pay_amount)                   AS guided_amount_yoy
    FROM __TODO_BENEFIT_USAGE_TABLE__ bu
    JOIN txcs_cdm.dwd_tcls_trd_ord_ent_di o
      ON bu.order_id = o.order_id
     AND o.ds BETWEEN
            TO_CHAR(DATEADD(TO_DATE('${cycle_start}','yyyymmdd'),-365,'dd'),'yyyymmdd')
            AND TO_CHAR(DATEADD(TO_DATE('${biz_date}','yyyymmdd'),-365,'dd'),'yyyymmdd')
     AND o.is_pay = 'Y'
     AND o.is_ver_mccard = 'N'
    WHERE bu.ds BETWEEN
        TO_CHAR(DATEADD(TO_DATE('${cycle_start}','yyyymmdd'),-365,'dd'),'yyyymmdd')
        AND TO_CHAR(DATEADD(TO_DATE('${biz_date}','yyyymmdd'),-365,'dd'),'yyyymmdd')
)

SELECT
    ec.exposure_uv,
    cc.claim_uv,
    rc.redeem_orders,
    rc.redeem_users,
    rc.guided_amount,
    ey.exposure_uv_yoy,
    cy.claim_uv_yoy,
    ry.redeem_orders_yoy,
    ry.redeem_users_yoy,
    ry.guided_amount_yoy
FROM exposure_curr ec
CROSS JOIN claim_curr cc
CROSS JOIN redeem_curr rc
CROSS JOIN exposure_yoy ey
CROSS JOIN claim_yoy cy
CROSS JOIN redeem_yoy ry
;
