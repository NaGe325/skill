# 表说明模板

> 复制此模板创建新的表说明文件，文件名格式：`{项目名}.{表名}.md`

# 表概要

数据空间：{project_name}

表名：{table_name}

表说明：{一句话描述表的业务含义}

**数据类型：{增量表 / 全量表}** ⚠️ **重要：查询方式完全不同，详见下方「数据类型说明」**

数据更新频次：{离线T+1 / 实时 / 小时级}

数据存储周期：{保留多少天/月的数据}

# 字段说明

## 基础信息字段

| 字段名 | 字段类型 | 说明 | 示例值 |
|--------|----------|------|--------|
| pk_id | STRING | 主键ID | 2024010112345678 |
| gmt_create | TIMESTAMP | 记录创建时间 | 2024-01-01 12:00:00 |
| gmt_modified | TIMESTAMP | 记录修改时间 | 2024-01-01 12:00:00 |

## 业务字段

| 字段名 | 字段类型 | 说明 | 示例值 | 常用值 |
|--------|----------|------|--------|--------|
| business_id | STRING | 业务ID |  |  |
| status | STRING | 状态 | Y | Y-是, N-否 |
| amount | DECIMAL(18,2) | 金额 | 100.50 |  |
| category | STRING | 品类 | ELECTRONICS | 见维度表 |

## 分区字段

| 字段名 | 字段类型 | 说明 | 格式 | 更新频率 |
|--------|----------|------|------|----------|
| ds | STRING | 数据日期分区 | yyyymmdd | 每日 |
| hh | STRING | 小时分区 | hh | 每小时 |

# 数据类型说明 ⚠️ 重要

## 本表为：{增量表 / 全量表}

### 如果是增量表
- **定义**：每个分区仅包含该日期当天新增/变更的数据
- **分区数据特点**：单分区数据量较小，仅包含当日增量
- **查询注意事项**：
  - 统计累计指标需累加多个分区
  - 查询最新状态需用窗口函数取最新记录
  - 不可仅用 `ds = MAX_PT()` 获取全量数据

### 如果是全量表
- **定义**：每个分区包含截止到该日期的全量快照数据
- **分区数据特点**：单分区即为全量，数据量较大
- **查询注意事项**：
  - 单分区查询即可获取全量（`ds = MAX_PT()`）
  - 无需累加多分区，避免数据重复
  - 历史快照直接取对应日期分区

# 表默认条件约束

1. **数据有效性过滤**：`is_deleted = 'N'`（仅查询未删除数据）
2. **业务状态过滤**：`status = 'SUCCESS'`（仅查询成功状态）
3. **时间范围限制**：默认查询最近30天数据
4. **数据类型约束**：根据「数据类型说明」选择正确的查询方式
5. **其他约束**：...

# 常用查询场景

## 场景1：查询某日数据

### 增量表 - 查询某日增量
```sql
-- 仅取当日新增/变更的数据
SELECT *
FROM {project}.{table}
WHERE ds = '20240101';
```

### 全量表 - 查询某日全量快照
```sql
-- 取截止到当日的全量数据
SELECT *
FROM {project}.{table}
WHERE ds = '20240101';
```

## 场景2：查询最近N天数据

### 增量表 - 累加多日增量（累计指标）
```sql
-- 累加最近7天的增量数据
SELECT 
    category,
    COUNT(*) as cnt,
    SUM(amount) as total_amount
FROM {project}.{table}
WHERE ds >= TO_CHAR(DATEADD(TO_DATE('${biz_date}','yyyymmdd'),-7,'dd'),'yyyymmdd')
  AND ds < '${biz_date}'
GROUP BY category;
```

### 全量表 - 取最新分区（无需累加）
```sql
-- 直接取最新分区的全量数据
SELECT 
    category,
    COUNT(*) as cnt,
    SUM(amount) as total_amount
FROM {project}.{table}
WHERE ds = MAX_PT('{project}.{table}')
GROUP BY category;
```

## 场景3：查询最新状态（增量表特有）
```sql
-- 增量表取每个对象的最新状态
SELECT *
FROM (
    SELECT *,
           ROW_NUMBER() OVER(PARTITION BY business_id ORDER BY ds DESC, gmt_modified DESC) as rn
    FROM {project}.{table}
    WHERE ds <= '${biz_date}'
) t 
WHERE rn = 1;
```

## 场景4：关联维度表查询
```sql
SELECT 
    a.business_id,
    b.category_name,
    a.amount
FROM {project}.{table} a
LEFT JOIN {project}.dim_category b ON a.category = b.category_code
WHERE a.ds = '${biz_date}';
```

# 注意事项

1. **数据类型**：本表为{增量表/全量表}，查询时必须使用对应的查询模式
2. **数据延迟**：T+1数据通常在每天XX点后可用
3. **数据倾斜**：{某字段}分布不均，GROUP BY时注意
4. **特殊值**：{某字段}的NULL值表示...
5. **关联建议**：与{某某表}关联时使用{某某字段}
6. **增量表特别提醒**：
   - 统计累计指标需累加多分区
   - 取最新状态需用窗口函数
   - 与全量表JOIN时需做时间对齐

# 血缘关系

## 上游表
- {project}.{upstream_table}：提供{某某数据}

## 下游表
- {project}.{downstream_table}：消费{某某数据}

## 相关维度表
- {project}.dim_{xxx}：{某某维度}