# SQL Templates

SQL templates are organized by dialect / backend:

```
sql/
├── odps/        # ODPS / MaxCompute templates
│   ├── L1_gmv_achievement.sql
│   ├── L2_strategy_attribution.sql
│   ├── L2_incremental_roi.sql
│   └── L3_funnel_breakdown.sql
└── holo/        # (future) Hologres templates
```

## Conventions

- Parameters use `${var}` placeholders. Substituted via `string.Template`.
- Required filters (e.g. `is_pay = 'Y'`, `is_ver_mccard = 'N'`) included in template.
- Each template's header comment documents output columns and required params.
- `__TODO_xxx__` markers identify tables not yet documented. Replace before running.

## Adding a new dialect

1. Create `sql/{dialect}/` directory
2. Drop templates with `${var}` placeholders
3. Implement a `BaseDataSource` subclass with `dialect = "{dialect}"` in `scripts/data_source/`
4. Register it in `scripts/data_source/__init__.py::get_data_source`
