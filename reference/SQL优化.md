# 功能说明

分析用户提供的SQL，识别性能瓶颈并提供优化建议。

# 输入

- 待优化的SQL语句
- 表结构和数据量信息（可选）
- 当前执行性能指标（可选）

# 优化分析步骤

## 步骤1：SQL结构分析

分析SQL的整体结构，识别以下要素：

1. **查询类型**：SELECT / INSERT / CREATE TABLE AS SELECT
2. **表数量**：单表 / 多表JOIN
3. **数据操作**：聚合 / 排序 / 窗口函数 / 子查询
4. **过滤条件**：分区过滤 / 普通WHERE条件

## 步骤2：性能瓶颈识别

按优先级检查以下常见问题：

### 2.1 分区裁剪检查
- [ ] 是否所有大表都使用了分区过滤
- [ ] 分区条件是否能有效裁剪数据
- [ ] 是否存在函数导致分区失效（如 `SUBSTR(ds,1,6) = '202401'`）

### 2.2 JOIN优化检查
- [ ] JOIN顺序是否合理（大表左，小表右）
- [ ] 是否可以使用MAPJOIN优化小表JOIN
- [ ] JOIN Key是否有数据倾斜
- [ ] 是否有多余的JOIN条件

### 2.3 聚合优化检查
- [ ] GROUP BY字段是否过多
- [ ] 是否可以使用预聚合减少数据量
- [ ] COUNT(DISTINCT)是否可以优化

### 2.4 子查询检查
- [ ] 关联子查询是否可以改为JOIN
- [ ] 是否可以展开子查询减少嵌套
- [ ] 是否可以使用WITH子句提高可读性

### 2.5 数据倾斜检查
- [ ] GROUP BY Key分布是否均匀
- [ ] JOIN Key是否有热点值
- [ ] 是否需要使用SKEWJOIN

## 步骤3：优化建议生成

针对识别到的问题，按优先级提供优化方案：

### 优先级1：必须优化（影响性能或正确性）
- 缺少分区过滤
- 明显的数据倾斜
- 错误的JOIN类型

### 优先级2：建议优化（显著提升性能）
- JOIN顺序调整
- 小表MAPJOIN
- 子查询改写

### 优先级3：可选优化（提升可读性）
- 代码格式化
- 使用CTE简化逻辑
- 添加注释

## 步骤4：输出优化报告

# 输出格式

## 优化报告结构

### 1. 原始SQL分析摘要
- SQL类型：...
- 涉及表数：...
- 预估数据量：...
- 主要操作：...

### 2. 发现的问题

#### 问题1：[问题类型]
- **位置**：第X行
- **描述**：...
- **影响**：...
- **优化建议**：...

#### 问题2：[问题类型]
...

### 3. 优化后的SQL
```sql
-- 优化后的完整SQL
```

### 4. 优化点说明
| 优化项 | 原始写法 | 优化后 | 预期收益 |
|--------|----------|--------|----------|
| 优化1 | ... | ... | 减少XX%执行时间 |
| 优化2 | ... | ... | 避免数据倾斜 |

### 5. 进一步优化建议
- 建议1：...
- 建议2：...

# 常见优化模式

## 模式1：分区裁剪优化
```sql
-- 优化前（全表扫描）
SELECT * FROM big_table WHERE SUBSTR(ds, 1, 6) = '202401';

-- 优化后（分区裁剪）
SELECT * FROM big_table 
WHERE ds >= '20240101' AND ds <= '20240131';
```

## 模式2：小表MAPJOIN
```sql
-- 优化前（普通JOIN）
SELECT a.*, b.name 
FROM big_table a 
JOIN small_table b ON a.id = b.id;

-- 优化后（MAPJOIN）
SELECT /*+ MAPJOIN(b) */ a.*, b.name 
FROM big_table a 
JOIN small_table b ON a.id = b.id;
```

## 模式3：数据倾斜处理
```sql
-- 优化前（倾斜）
SELECT city, COUNT(*) 
FROM orders 
GROUP BY city;

-- 优化后（加盐处理）
SELECT city, SUM(cnt) 
FROM (
    SELECT CONCAT(city, '_', CAST(RAND() * 10 AS INT)) as salt_city, 
           city, 
           COUNT(*) as cnt
    FROM orders 
    GROUP BY CONCAT(city, '_', CAST(RAND() * 10 AS INT)), city
) t 
GROUP BY city;
```

## 模式4：COUNT DISTINCT优化
```sql
-- 优化前（多次COUNT DISTINCT）
SELECT 
    COUNT(DISTINCT user_id) as uv,
    COUNT(DISTINCT order_id) as order_cnt
FROM orders;

-- 优化后（GROUP BY去重）
SELECT 
    COUNT(user_id) as uv,
    COUNT(order_id) as order_cnt
FROM (
    SELECT user_id, NULL as order_id FROM orders GROUP BY user_id
    UNION ALL
    SELECT NULL as user_id, order_id FROM orders GROUP BY order_id
) t;
```

## 模式5：子查询展开
```sql
-- 优化前（关联子查询）
SELECT a.* 
FROM orders a
WHERE a.amount > (SELECT AVG(amount) FROM orders WHERE category = a.category);

-- 优化后（JOIN改写）
SELECT a.* 
FROM orders a
JOIN (
    SELECT category, AVG(amount) as avg_amount 
    FROM orders 
    GROUP BY category
) b ON a.category = b.category AND a.amount > b.avg_amount;
```

# 性能评估标准

## 执行时间评估
- < 1分钟：优秀
- 1-5分钟：良好
- 5-30分钟：可接受
- > 30分钟：需要优化

## 资源消耗评估
- 扫描数据量 < 1GB：优秀
- 扫描数据量 1-10GB：良好
- 扫描数据量 10-100GB：可接受
- 扫描数据量 > 100GB：需要优化

## 数据倾斜评估
- 最大分区 / 平均分区 < 2：正常
- 最大分区 / 平均分区 2-5：轻度倾斜
- 最大分区 / 平均分区 > 5：严重倾斜，必须处理