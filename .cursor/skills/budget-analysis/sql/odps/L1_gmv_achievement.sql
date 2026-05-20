-- ============================================================
-- L1 · 目标达成层 · 累计 GMV / 用户数 / 同比 GMV
-- ------------------------------------------------------------
-- 输出字段：
--   gmv               当周期累计 GMV（元）
--   pay_buyers        当周期累计支付买家数
--   pay_orders        当周期累计支付订单数
--   gmv_yoy           去年同期累计 GMV
--   pay_buyers_yoy    去年同期累计买家数
-- 参数：
--   ${biz_date}       截止日期 yyyymmdd
--   ${cycle_start}    周期起始日 yyyymmdd
-- 表口径：
--   txcs_cdm.dwd_tcls_trd_ord_ent_di 是【增量表】，必须用区间扫描，不能用 MAX_PT()
-- 必加过滤：
--   is_pay='Y' AND is_ver_mccard='N'
-- ============================================================

SELECT
    SUM(CASE WHEN ds BETWEEN '${cycle_start}' AND '${biz_date}'
             THEN pay_amount ELSE 0 END)                              AS gmv,
    COUNT(DISTINCT CASE WHEN ds BETWEEN '${cycle_start}' AND '${biz_date}'
                        THEN buyer_id END)                            AS pay_buyers,
    COUNT(DISTINCT CASE WHEN ds BETWEEN '${cycle_start}' AND '${biz_date}'
                        THEN order_id END)                            AS pay_orders,
    SUM(CASE WHEN ds BETWEEN
              TO_CHAR(DATEADD(TO_DATE('${cycle_start}','yyyymmdd'),-365,'dd'),'yyyymmdd')
              AND TO_CHAR(DATEADD(TO_DATE('${biz_date}','yyyymmdd'),-365,'dd'),'yyyymmdd')
             THEN pay_amount ELSE 0 END)                              AS gmv_yoy,
    COUNT(DISTINCT CASE WHEN ds BETWEEN
              TO_CHAR(DATEADD(TO_DATE('${cycle_start}','yyyymmdd'),-365,'dd'),'yyyymmdd')
              AND TO_CHAR(DATEADD(TO_DATE('${biz_date}','yyyymmdd'),-365,'dd'),'yyyymmdd')
                        THEN buyer_id END)                            AS pay_buyers_yoy
FROM txcs_cdm.dwd_tcls_trd_ord_ent_di
WHERE is_pay = 'Y'
  AND is_ver_mccard = 'N'
  AND (
        ds BETWEEN '${cycle_start}' AND '${biz_date}'
     OR ds BETWEEN
            TO_CHAR(DATEADD(TO_DATE('${cycle_start}','yyyymmdd'),-365,'dd'),'yyyymmdd')
            AND TO_CHAR(DATEADD(TO_DATE('${biz_date}','yyyymmdd'),-365,'dd'),'yyyymmdd')
      )
;
