# TMDB 电影回归分析：图片、代码与图解

研究问题：高预算电影通常票房更高吗？预算等条件相近时，不同类型和上映月份的电影表现有何差异？

## 当前版本

本目录保存的是 **3,719 部电影版本**的现有分析文件，作为阶段性记录。之后指定的新数据 `tmdb_6000_combined_filtered.csv` 有 **3,721 部电影**，并新增了演员和剧组字段；本目录文件尚未按该数据重跑，不能将这里的数值称为新版结果。原始数据不包含在本次上传中。

## 文件说明

| 文件 | 用途 |
| --- | --- |
| [01_functional_forms.png](01_functional_forms.png) | 2×2组合图：比较 Linear-Linear、Log-Linear、Linear-Log、Log-Log；蓝点为电影，红线为OLS拟合，黄点为分箱均值。 |
| [02_residual_diagnostics.png](02_residual_diagnostics.png) | 四种双变量模型的学生化残差、LOWESS趋势和异方差检验，检查函数形式及误差波动。 |
| [03_low_revenue_sensitivity.png](03_low_revenue_sensitivity.png) | 保留全部电影与排除收入低于5万、10万记录的对照，展示斜率变化及固定预算翻倍时的拟合差异。 |
| [04_budget_models.png](04_budget_models.png) | 多元模型逐步加入年代、语言、制作国家、类型及月份，比较预算系数、相对拟合曲线、交叉验证及二次项扩展。 |
| [05_genre_month_effects.png](05_genre_month_effects.png) | 完整Log-Log模型中的类型标签与上映月份关联；展示逐项95% HC3置信区间，月份以1月为参照。 |
| [06_model_checks.png](06_model_checks.png) | 多元模型残差诊断、预算系数对低收入筛选的敏感性，以及类型和月份点估计的稳定性。 |
| [regression.py](regression.py) | 第一批分析源码，生成01—03三张英文PNG；检查旧版电影ID集合，数值结果打印到终端。 |
| [multivariable_regression.py](multivariable_regression.py) | 第二批分析源码，生成04—06三张英文PNG；运行两种函数形式的多元模型、HC3推断、共同五折验证、二次项和敏感性分析。 |
| [TMDB_regression_guide.pdf](TMDB_regression_guide.pdf) | 七页中文图解，逐页解释六张图及研究逻辑。内容对应旧版3,719部电影，数值为近似解释。 |

## 运行代码

```bash
python -m pip install numpy pandas openpyxl scipy statsmodels matplotlib
python regression.py --input "旧版3719部电影筛选表.xlsx" --output "结果目录"
python multivariable_regression.py --input "旧版3719部电影筛选表.xlsx" --output "结果目录"
```

两份脚本当前默认读取用户下载目录下的 `tmdb_movies_filtered.xlsx`，并校验旧版ID集合。直接传入新版CSV不适用，需要先按新数据更新读取逻辑、版本校验和缺失类型处理。文件上传未修改现有代码或重新估计模型。

## 阅读结果时的注意事项

- 回归描述的是统计关联，不是追加预算或改变档期的因果收益；票房差异也不是投资回报率。
- 不同因变量尺度的R²不能直接比较。金额预测比较采用同一原始票房尺度及相同五折划分；对数模型的重转换只使用训练集残差。
- HC3改善异方差下的标准误估计，但不能消除异方差、非线性、遗漏变量或数据错误。
- 图05显示未经多重比较校正的逐项95%区间。旧版BH校正后证据较明确的类型是恐怖、冒险、剧情、西部，月份是5、6、7、12月；家庭、爱情、科幻和11月不能同样称为校正后显著。
- 低收入阈值仅用于敏感性检查；低收入本身不代表记录错误，主分析保留完整样本。

## 如何添加注释或讨论

文件用途统一写在本说明中，避免把解释塞进图片或改写PDF。后续可通过Pull Request的文件差异评论讨论代码，也可以用Issue讨论图表、方法或数据版本问题。
