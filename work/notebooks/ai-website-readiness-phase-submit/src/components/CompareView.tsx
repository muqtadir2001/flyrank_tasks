import {useEffect, useState} from 'react';
import type {AuditRunSummary, FullAuditReport, PageAuditDetail} from '../types';

interface Props {
  runs: AuditRunSummary[];
}

function summarizeCategories(report: FullAuditReport | null) {
  if (!report) return null;
  const avail = report.pages.filter((p) => p.is_available === 1);
  if (!avail.length) return null;
  const avg = (fn: (p: PageAuditDetail) => number | null) => {
    const vals = avail.map(fn).filter((v): v is number => v !== null);
    return vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : 0;
  };
  return {
    technical: avg((p) => p.technical_accessibility_score),
    schema: avg((p) => p.structured_data_quality_score),
    content: avg((p) => p.content_extractability_score),
    citation: avg((p) => p.information_citation_quality_score),
    policy: avg((p) => p.ai_crawler_policy_score),
  };
}

export function CompareView({runs}: Props) {
  const validRuns = runs.filter((r) => r.pages_audited > 0);
  const [runAId, setRunAId] = useState<string>(validRuns[0]?.run_id ?? '');
  const [runBId, setRunBId] = useState<string>(validRuns[1]?.run_id ?? validRuns[0]?.run_id ?? '');
  const [reportA, setReportA] = useState<FullAuditReport | null>(null);
  const [reportB, setReportB] = useState<FullAuditReport | null>(null);

  useEffect(() => {
    if (!runAId && validRuns[0]) setRunAId(validRuns[0].run_id);
    if (!runBId && (validRuns[1] || validRuns[0])) setRunBId((validRuns[1] ?? validRuns[0]).run_id);
  }, [validRuns, runAId, runBId]);

  useEffect(() => {
    if (!runAId) return;
    fetch(`/api/audits/${encodeURIComponent(runAId)}`)
      .then((r) => (r.ok ? r.json() : null))
      .then(setReportA)
      .catch(() => setReportA(null));
  }, [runAId]);

  useEffect(() => {
    if (!runBId) return;
    fetch(`/api/audits/${encodeURIComponent(runBId)}`)
      .then((r) => (r.ok ? r.json() : null))
      .then(setReportB)
      .catch(() => setReportB(null));
  }, [runBId]);

  const catsA = summarizeCategories(reportA);
  const catsB = summarizeCategories(reportB);

  const rows = [
    {label: 'Technical Accessibility (Max 25)', a: catsA?.technical ?? 0, b: catsB?.technical ?? 0, max: 25},
    {label: 'Structured Data Quality (Max 20)', a: catsA?.schema ?? 0, b: catsB?.schema ?? 0, max: 20},
    {label: 'Content Extractability (Max 25)', a: catsA?.content ?? 0, b: catsB?.content ?? 0, max: 25},
    {label: 'Information & Citation Quality (Max 15)', a: catsA?.citation ?? 0, b: catsB?.citation ?? 0, max: 15},
    {label: 'AI Crawler Policy (Max 15)', a: catsA?.policy ?? 0, b: catsB?.policy ?? 0, max: 15},
  ];

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-slate-900">Website Readiness Comparison</h2>
        <p className="mt-1 text-sm text-slate-600">
          Compare two audited domains side-by-side across overall score, crawl outcomes, and category averages.
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 bg-white border border-slate-200 rounded-lg p-5">
        <div>
          <label className="block text-xs font-semibold text-slate-600 mb-1.5">Website A</label>
          <select
            value={runAId}
            onChange={(e) => setRunAId(e.target.value)}
            className="w-full px-3 py-2 text-sm border border-slate-300 rounded-md bg-white"
          >
            {validRuns.map((r) => (
              <option key={r.run_id} value={r.run_id}>
                {r.domain} ({r.overall_readiness_score ?? 'N/A'}/100 · {r.run_id})
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="block text-xs font-semibold text-slate-600 mb-1.5">Website B</label>
          <select
            value={runBId}
            onChange={(e) => setRunBId(e.target.value)}
            className="w-full px-3 py-2 text-sm border border-slate-300 rounded-md bg-white"
          >
            {validRuns.map((r) => (
              <option key={r.run_id} value={r.run_id}>
                {r.domain} ({r.overall_readiness_score ?? 'N/A'}/100 · {r.run_id})
              </option>
            ))}
          </select>
        </div>
      </div>

      {reportA && reportB && (
        <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 text-xs font-medium text-slate-500">
                <th className="py-3 px-5">Metric</th>
                <th className="py-3 px-5 text-right">{reportA.run.domain}</th>
                <th className="py-3 px-5 text-right">{reportB.run.domain}</th>
                <th className="py-3 px-5 text-right">Delta (A - B)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-sm">
              <tr className="bg-slate-50/50 font-semibold">
                <td className="py-3 px-5 text-slate-900">Overall Readiness Score (100)</td>
                <td className="py-3 px-5 text-right font-mono tabular-nums text-slate-900">
                  {reportA.run.overall_readiness_score?.toFixed(2) ?? 'N/A'}
                </td>
                <td className="py-3 px-5 text-right font-mono tabular-nums text-slate-900">
                  {reportB.run.overall_readiness_score?.toFixed(2) ?? 'N/A'}
                </td>
                <td className="py-3 px-5 text-right font-mono tabular-nums text-teal-700">
                  {reportA.run.overall_readiness_score !== null &&
                  reportB.run.overall_readiness_score !== null
                    ? `${(
                        reportA.run.overall_readiness_score - reportB.run.overall_readiness_score
                      ).toFixed(2)}`
                    : '—'}
                </td>
              </tr>
              {rows.map((r) => {
                const diff = r.a - r.b;
                return (
                  <tr key={r.label} className="hover:bg-slate-50">
                    <td className="py-3 px-5 text-slate-700">{r.label}</td>
                    <td className="py-3 px-5 text-right font-mono tabular-nums text-slate-900">
                      {r.a.toFixed(2)}
                    </td>
                    <td className="py-3 px-5 text-right font-mono tabular-nums text-slate-900">
                      {r.b.toFixed(2)}
                    </td>
                    <td
                      className={`py-3 px-5 text-right font-mono tabular-nums ${
                        diff >= 0 ? 'text-emerald-700' : 'text-red-700'
                      }`}
                    >
                      {diff >= 0 ? '+' : ''}
                      {diff.toFixed(2)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
