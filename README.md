# 筛选结果排序

代码抽自临床试验智能体筛选模块，仅保留逐条判定后的聚合与排序，不包含病例 OCR、脱敏、项目召回和数据库访问。

- `ranking.py`：聚合、核心缺口及排序
- `case.json`：构造的测试病例和 5 个候选项目
- `run_example.py`：调用模型接口取得逐条判定后排序
- `output.json`：运行结果
- `config.json`：接口配置，默认为空

运行前在 `config.json` 填写 `base_url`、`api_key`、`model`，然后执行：

```bash
python run_example.py
```

排序口径：

1. 任一入排条款为 fail，判为明确不符合。
2. 核心条款中 unknown 超过 2 项，判为待补充；若缺失项均为非检测类且 pass≥15，保留强匹配。
3. 有核心入选条款且 pass≥2 判为强匹配，否则待补充。
4. 排序：强匹配 → 待补充 → 明确不符合；同档按低证据标志（pass<5）、加权核心缺口 `3×level1 + 2×level2 + 1×level3`、通过比例、通过条数排序。
