import {useEffect, useState} from 'react';
import type {BenchmarkResults} from '../types';

export function ExperimentsView() {
  const [data, setData] = useState<BenchmarkResults | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetch('/api/experiments/results')
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error('Could not load benchmark results'))))
      .then(setData)
      .catch((e) => setError(e instanceof Error ? e.message : 'Error loading experiments'));
  }, []);

  if (error) {
    return (
      <div className="bg-red-50 border border-red-200 text-red-800 p-4 rounded-lg text-sm">
        {error}
      </div>
    );
  }

  if (!data) {
    return <div className="text-sm text-slate-500">Loading real experimental benchmark data...</div>;
  }

  const modelRows = Object.entries(data.model_comparison);
  const ablationRows = Object.entries(data.ablation_study);
  const domainErrorRows = Object.entries(data.domain_error_analysis);

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-slate-900">
          ML Models &amp; Experimental Benchmark Results
        </h2>
        <p className="mt-1 text-sm text-slate-600 max-w-4xl">{data.task_disclosure}</p>
      </div>

      {/* Benchmark KPIs */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="bg-white border border-slate-200 rounded-lg p-4">
          <div className="text-xs text-slate-500">Real Audited Pages</div>
          <div className="mt-1 text-2xl font-semibold font-mono tabular-nums text-slate-900">
            {data.total_audited_pages}
          </div>
        </div>
        <div className="bg-white border border-slate-200 rounded-lg p-4">
          <div className="text-xs text-slate-500">Distinct Domains (GroupKFold)</div>
          <div className="mt-1 text-2xl font-semibold font-mono tabular-nums text-slate-900">
            {data.distinct_domains}
          </div>
        </div>
        <div className="bg-white border border-slate-200 rounded-lg p-4">
          <div className="text-xs text-slate-500">Crawl Success Rate</div>
          <div className="mt-1 text-2xl font-semibold font-mono tabular-nums text-emerald-700">
            {(data.crawl_success_rate * 100).toFixed(1)}%
          </div>
        </div>
      </div>

      {/* Model Comparison Table */}
      <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-200">
          <h3 className="text-sm font-semibold text-slate-900">
            Out-of-Fold Domain-Grouped Model Comparison
          </h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 text-xs font-medium text-slate-500">
                <th className="py-2.5 px-5">System / Model</th>
                <th className="py-2.5 px-4 text-right">Accuracy</th>
                <th className="py-2.5 px-4 text-right">Precision</th>
                <th className="py-2.5 px-4 text-right">Recall</th>
                <th className="py-2.5 px-4 text-right">F1</th>
                <th className="py-2.5 px-4 text-right">ROC-AUC</th>
                <th className="py-2.5 px-4 text-right">PR-AUC</th>
                <th className="py-2.5 px-5 text-right">NDCG@10</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-sm">
              {modelRows.map(([name, m]) => (
                <tr key={name} className="hover:bg-slate-50">
                  <td className="py-3 px-5 font-medium text-slate-900 font-mono text-xs">{name}</td>
                  <td className="py-3 px-4 text-right font-mono tabular-nums">{m.accuracy.toFixed(4)}</td>
                  <td className="py-3 px-4 text-right font-mono tabular-nums">{m.precision.toFixed(4)}</td>
                  <td className="py-3 px-4 text-right font-mono tabular-nums">{m.recall.toFixed(4)}</td>
                  <td className="py-3 px-4 text-right font-mono tabular-nums">{m.f1.toFixed(4)}</td>
                  <td className="py-3 px-4 text-right font-mono tabular-nums font-semibold text-teal-800">
                    {m.roc_auc.toFixed(4)}
                  </td>
                  <td className="py-3 px-4 text-right font-mono tabular-nums">{m.pr_auc.toFixed(4)}</td>
                  <td className="py-3 px-5 text-right font-mono tabular-nums">{m.ndcg_at_10.toFixed(4)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Ablation & Feature Importance */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
          <div className="px-5 py-3.5 border-b border-slate-200">
            <h3 className="text-sm font-semibold text-slate-900">Feature-Group Ablation Study</h3>
          </div>
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 text-xs font-medium text-slate-500">
                <th className="py-2.5 px-4">Feature Subset</th>
                <th className="py-2.5 px-4 text-right">LR ROC-AUC</th>
                <th className="py-2.5 px-4 text-right">RF ROC-AUC</th>
                <th className="py-2.5 px-4 text-right">RF F1</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-xs">
              {ablationRows.map(([grp, res]) => (
                <tr key={grp} className="hover:bg-slate-50">
                  <td className="py-3 px-4 font-mono text-slate-900">{grp}</td>
                  <td className="py-3 px-4 text-right font-mono tabular-nums">
                    {res.logistic_regression.roc_auc.toFixed(4)}
                  </td>
                  <td className="py-3 px-4 text-right font-mono tabular-nums font-semibold text-teal-800">
                    {res.random_forest.roc_auc.toFixed(4)}
                  </td>
                  <td className="py-3 px-4 text-right font-mono tabular-nums">
                    {res.random_forest.f1.toFixed(4)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="bg-white border border-slate-200 rounded-lg p-5">
          <h3 className="text-sm font-semibold text-slate-900 mb-3">
            Top Standardized Logistic Regression Drivers
          </h3>
          <div className="space-y-2.5">
            {data.lr_coefficients.slice(0, 8).map((item) => {
              const absVal = Math.min(100, Math.round(Math.abs(item.coefficient) * 200));
              return (
                <div key={item.feature} className="text-xs">
                  <div className="flex justify-between mb-1">
                    <span className="font-mono text-slate-800">{item.feature}</span>
                    <span
                      className={`font-mono tabular-nums ${
                        item.coefficient >= 0 ? 'text-emerald-700' : 'text-red-700'
                      }`}
                    >
                      {item.coefficient >= 0 ? '+' : ''}
                      {item.coefficient.toFixed(4)}
                    </span>
                  </div>
                  <div className="w-full h-1.5 bg-slate-100 rounded-full overflow-hidden">
                    <div
                      className={`h-full ${item.coefficient >= 0 ? 'bg-teal-700' : 'bg-red-600'}`}
                      style={{width: `${absVal}%`}}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* Domain Error Analysis */}
      <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-200">
          <h3 className="text-sm font-semibold text-slate-900">
            Domain-Wise Error Analysis (Held-Out Folds)
          </h3>
        </div>
        <table className="w-full text-left border-collapse">
          <thead>
            <tr className="border-b border-slate-200 bg-slate-50 text-xs font-medium text-slate-500">
              <th className="py-2.5 px-5">Domain</th>
              <th className="py-2.5 px-4 text-right">Pages</th>
              <th className="py-2.5 px-4 text-right">Positives</th>
              <th className="py-2.5 px-4 text-right">Correct</th>
              <th className="py-2.5 px-4 text-right">FP</th>
              <th className="py-2.5 px-4 text-right">FN</th>
              <th className="py-2.5 px-5 text-right">Accuracy</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 text-sm">
            {domainErrorRows.map(([dom, st]) => (
              <tr key={dom} className="hover:bg-slate-50">
                <td className="py-2.5 px-5 font-mono text-xs text-slate-900">{dom}</td>
                <td className="py-2.5 px-4 text-right font-mono tabular-nums">{st.n_pages}</td>
                <td className="py-2.5 px-4 text-right font-mono tabular-nums">{st.positives}</td>
                <td className="py-2.5 px-4 text-right font-mono tabular-nums">{st.correct}</td>
                <td className="py-2.5 px-4 text-right font-mono tabular-nums">{st.false_positives}</td>
                <td className="py-2.5 px-4 text-right font-mono tabular-nums">{st.false_negatives}</td>
                <td className="py-2.5 px-5 text-right font-mono tabular-nums">
                  {(st.accuracy * 100).toFixed(1)}%
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
