# TMDB 电影回归分析：图片、代码与图解

研究问题：高预算电影通常票房更高吗？预算等条件相近时，不同题材和上映月份的电影表现有何差异？

## 当前样本与缺失值规则（2026-12-07更新）

本次已重新运行分析：**原3,719部电影加上ID 48382，共3,720部**，不加入ID 50875。输入为 `tmdb_6000_combined_filtered.csv`；源文件有3,721部，脚本核验ID集合后只排除明确未纳入的50875，不另行筛除异常值。

- 图01—03及M0、M1使用全部**3,720部**。ID 48382保留其预算200万和票房1,672,730，不补造题材。
- 按用户确认，含题材的M2、M3使用**3,719部题材完整电影**。图05、06明确标注这个实际样本数。题材缺失不等于不属于任何题材。
- 制作国家未知的15部归为 `Unknown`；题材完整样本中有14部。其他未进入模型的字段缺失不构成删除理由。
- 图04的所有交叉验证比较均使用同一批3,719部电影及相同五折；M0/M1系数仍使用3,720部。M1到M2同时改变样本和控制变量，不能将全部拟合差异归因于题材。
- 图03的票房至少5万、10万样本为3,697、3,684部；图06因使用M3，分别为3,696、3,683部。阈值仅用于敏感性检验，不改变总体样本。

## 文件说明

| 文件 | 用途 |
| --- | --- |
| [01_functional_forms.png](01_functional_forms.png) | 3,720部电影的2×2组合图，比较Linear-Linear、Log-Linear、Linear-Log、Log-Log。 |
| [02_residual_diagnostics.png](02_residual_diagnostics.png) | 同一批3,720部电影的四种双变量模型残差、LOWESS趋势及异方差检验。 |
| [03_low_revenue_sensitivity.png](03_low_revenue_sensitivity.png) | 完整样本及低票房阈值下的系数变化与预算翻倍情景。 |
| [04_budget_models.png](04_budget_models.png) | 逐步控制背景、题材和月份的预算关联；各模型分别标注样本数，交叉验证统一样本。 |
| [05_genre_month_effects.png](05_genre_month_effects.png) | 3,719部题材完整电影的Log-Log M3题材与月份关联及逐项HC3区间。 |
| [06_model_checks.png](06_model_checks.png) | 3,719部题材完整电影的M3残差诊断与低票房敏感性分析。 |
| [regression.py](regression.py) | 第一批源码，读取CSV、核验3,720部样本并生成01—03；详细数值打印到终端。 |
| [multivariable_regression.py](multivariable_regression.py) | 第二批源码，按明确缺失值规则生成04—06，运行HC3推断、共同样本五折验证、二次项及敏感性分析。 |
| [TMDB_regression_guide.pdf](TMDB_regression_guide.pdf) | 更新后的七页中文图解，嵌入本次六张图，解释样本口径、重算数值与研究局限。 |

## 运行代码

```bash
python -m pip install numpy pandas openpyxl scipy statsmodels matplotlib
python regression.py --input "tmdb_6000_combined_filtered.csv" --output "结果目录"
python multivariable_regression.py --input "tmdb_6000_combined_filtered.csv" --output "结果目录"
```

脚本也接受ID集合完全一致的3,720行文件，不会任意接受其他筛选表。默认从脚本所在目录的上一级读取源CSV；数据未上传到本目录，下载后运行时请用 `--input` 指定实际路径。脚本按电影ID排序，固定种子218；旧版按文件原行序划分的交叉验证误差可能略有不同。每个模型的实际样本数和估计结果打印到终端。

## 解释限制

回归描述统计关联，不代表增加预算或改变题材、档期的因果收益；票房也不是净利润。不同票房尺度的R²不能直接比较。金额预测在同一原始尺度与共同样本上比较，对数模型仅用训练残差重转换。HC3改善推断但不消除异方差、非线性、遗漏变量或数据错误。

图05展示未经多重比较校正的逐项95%区间。题材与月份分别做BH校正后，显著题材为恐怖、冒险、剧情、西部，月份为5、6、7、12月。低票房不等于记录错误；题材完整样本也可能受缺失机制影响。

文件用途统一写在本说明中。后续可通过Pull Request的文件差异评论讨论代码，或通过Issue讨论图表、方法和数据版本。
