"""训练新版薪资预测模型并评估"""
import sys
sys.path.insert(0, '/root/projects/job_analysis_platform')
from analysis.salary_predictor_v2 import SalaryPredictorV2, salary_predictor_v2

print('正在训练薪资预测模型 v2...')
print('='*50)

predictor = salary_predictor_v2

try:
    metrics = predictor.train()
    print(f'\n训练完成！有效样本: {int(metrics["train_size"] + metrics["test_size"])} 条')
    print(f'特征数量: {metrics["n_features"]}')
    print(f'\n评估指标:')
    print(f'  R²:        {metrics["r2"]:.4f}')
    print(f'  MAE:       {metrics["mae"]:.2f} K/月')
    print(f'  RMSE:      {metrics["rmse"]:.2f} K/月')
    print(f'  CV MAE:    {metrics.get("cv_mae_mean", 0):.2f} ± {metrics.get("cv_mae_std", 0):.2f} K/月')
    print(f'\n特征重要性 TOP 15:')
    for fi in predictor.get_feature_importance(15):
        bar = '█' * int(fi['importance'] * 1000)
        print(f'  {fi["feature"]:40s} {fi["importance"]:.6f} {bar}')
except ValueError as e:
    print(f'训练失败: {e}')
