import {useEffect, useMemo, useState} from 'react';
import {Download, ExternalLink, Play} from 'lucide-react';
import type {AuditRunSummary, FullAuditReport, PageAuditDetail} from '../types';

interface Props {
  runs: AuditRunSummary[];
  selectedRunId: string | null;
  onSelectRun: (runId: string) => void;
  onAuditCompleted: (runId: string) => void;
}

interface JobProgress {
  jobId: string;
  status: 'running' | 'completed' | 'failed';
  discovered: number;
  processed: number;
  maxPages: number;
  currentUrl: string | null;
  currentStatus: string | null;
  runId: string | null;
  error: string | null;
}

export function AuditWorkspace({
  runs,
  selectedRunId,
  onSelectRun,
  onAuditCompleted,
}: Props) {
  const [urlInput, setUrlInput] = useState('https://example.com');
  const [maxDepth, setMaxDepth] = useState(1);
  const [maxPages, setMaxPages] = useState(8);
  const [job, setJob] = useState<JobProgress | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);

  const [report, setReport] = useState<FullAuditReport | null>(null);
  const [loadingReport, setLoadingReport] = useState(false);
  const [selectedPageUrl, setSelectedPageUrl] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState<'all' | 'available' | 'issues'>('all');

  useEffect(() => {
    if (!selectedRunId) {
      setReport(null);
      return;
    }
    let active = true;
    setLoadingReport(true);
    fetch(`/api/audits/${encodeURIComponent(selectedRunId)}`)
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error('Failed to load audit details'))))
      .then((data: FullAuditReport) => {
        if (!active) return;
        setReport(data);
        setSelectedPageUrl(data.pages[0]?.url ?? null);
      })
      .catch(() => {
        if (active) setReport(null);
      })
      .finally(() => {
        if (active) setLoadingReport(false);
      });
    return () => {
      active = false;
    };
  }, [selectedRunId]);

  useEffect(() => {
    if (!job || job.status !== 'running') return;
    const timer = setInterval(async () => {
      try {
        const res = await fetch(`/api/audits/jobs/${encodeURIComponent(job.jobId)}`);
        if (!res.ok) return;
        const updated: JobProgress = await res.json();
        setJob(updated);
        if (updated.status === 'completed' && updated.runId) {
          clearInterval(timer);
          onAuditCompleted(updated.runId);
        } else if (updated.status === 'failed') {
          clearInterval(timer);
        }
      } catch {
        // ignore transient poll error
      }
    }, 600);
    return () => clearInterval(timer);
  }, [job, onAuditCompleted]);

  async function handleStartCrawl(e: React.FormEvent) {
    e.preventDefault();
    setSubmitError(null);
    try {
      const res = await fetch('/api/audits/start', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({url: urlInput.trim(), maxDepth, maxPages}),
      });
      const data = await res.json();
      if (!res.ok) {
        setSubmitError(data.error || 'Could not start audit.');
        return;
      }
      setJob({
        jobId: data.jobId,
        status: 'running',
        discovered: 0,
        processed: 0,
        maxPages,
        currentUrl: urlInput.trim(),
        currentStatus: 'starting',
        runId: null,
        error: null,
      });
    } catch (err) {
      setSubmitError(err instanceof Error ? err.message : 'Request failed.');
    }
  }

  const categoryAverages = useMemo(() => {
    if (!report) return [];
    const avail = report.pages.filter((p) => p.is_available === 1);
    if (avail.length === 0) return [];
    const avg = (fn: (p: PageAuditDetail) => number | null) => {
      const vals = avail.map(fn).filter((v): v is number => v !== null);
      return vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : 0;
    };
    return [
      {label: 'Technical Accessibility', max: 25, val: avg((p) => p.technical_accessibility_score)},
      {label: 'Structured Data Quality', max: 20, val: avg((p) => p.structured_data_quality_score)},
      {label: 'Content Extractability', max: 25, val: avg((p) => p.content_extractability_score)},
      {label: 'Information & Citation Quality', max: 15, val: avg((p) => p.information_citation_quality_score)},
      {label: 'AI Crawler Policy', max: 15, val: avg((p) => p.ai_crawler_policy_score)},
    ];
  }, [report]);

  const filteredPages = useMemo(() => {
    if (!report) return [];
    if (statusFilter === 'available') return report.pages.filter((p) => p.is_available === 1);
    if (statusFilter === 'issues') {
      return report.pages.filter((p) => p.is_available === 0 || (p.recommendations?.length ?? 0) > 0);
    }
    return report.pages;
  }, [report, statusFilter]);

  const activePage = useMemo(
    () => report?.pages.find((p) => p.url === selectedPageUrl) ?? filteredPages[0] ?? null,
    [report, selectedPageUrl, filteredPages],
  );

  return (
    <div className="space-y-6">
      {/* Submission Form */}
      <section className="bg-white border border-slate-200 rounded-lg p-5">
        <form onSubmit={handleStartCrawl} className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-end">
          <div className="lg:col-span-6">
            <label htmlFor="audit-url" className="block text-xs font-semibold text-slate-700 mb-1.5">
              Target Website URL
            </label>
            <input
              id="audit-url"
              type="url"
              required
              value={urlInput}
              onChange={(e) => setUrlInput(e.target.value)}
              placeholder="https://example.com"
              className="w-full px-3 py-2 text-sm border border-slate-300 rounded-md focus:outline-none focus:ring-2 focus:ring-teal-600"
            />
          </div>
          <div className="lg:col-span-2">
            <label htmlFor="max-depth" className="block text-xs font-semibold text-slate-700 mb-1.5">
              Max Depth
            </label>
            <select
              id="max-depth"
              value={maxDepth}
              onChange={(e) => setMaxDepth(Number(e.target.value))}
              className="w-full px-3 py-2 text-sm border border-slate-300 rounded-md bg-white"
            >
              {[0, 1, 2, 3].map((d) => (
                <option key={d} value={d}>
                  Depth {d}
                </option>
              ))}
            </select>
          </div>
          <div className="lg:col-span-2">
            <label htmlFor="max-pages" className="block text-xs font-semibold text-slate-700 mb-1.5">
              Page Limit
            </label>
            <select
              id="max-pages"
              value={maxPages}
              onChange={(e) => setMaxPages(Number(e.target.value))}
              className="w-full px-3 py-2 text-sm border border-slate-300 rounded-md bg-white"
            >
              {[5, 8, 12, 20, 30].map((n) => (
                <option key={n} value={n}>
                  {n} pages
                </option>
              ))}
            </select>
          </div>
          <div className="lg:col-span-2">
            <button
              type="submit"
              disabled={job?.status === 'running'}
              className="w-full inline-flex items-center justify-center gap-2 px-4 py-2 text-sm font-semibold text-white bg-teal-700 hover:bg-teal-800 disabled:opacity-60 rounded-md transition-colors whitespace-nowrap shrink-0"
            >
              <Play className="w-4 h-4" aria-hidden="true" />
              <span>{job?.status === 'running' ? 'Auditing...' : 'Run Audit'}</span>
            </button>
          </div>
        </form>

        {submitError && (
          <p className="mt-3 text-xs text-red-700 font-medium">{submitError}</p>
        )}

        {job && (
          <div className="mt-4 pt-4 border-t border-slate-100 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-1.5">
              <span className="font-medium text-slate-800">
                {job.status === 'running'
                  ? `Crawling: ${job.currentUrl ?? ''} (${job.currentStatus ?? ''})`
                  : job.status === 'completed'
                  ? `Audit complete (${job.runId})`
                  : `Audit failed: ${job.error}`}
              </span>
              <span className="font-mono tabular-nums text-slate-600">
                Discovered {job.discovered} · Processed {job.processed}/{job.maxPages}
              </span>
            </div>
            <div className="w-full h-1.5 bg-slate-100 rounded-full overflow-hidden">
              <div
                className={`h-full transition-all ${
                  job.status === 'failed' ? 'bg-red-600' : 'bg-teal-700'
                }`}
                style={{
                  width: `${
                    job.status === 'completed'
                      ? 100
                      : Math.min(95, Math.round((job.processed / Math.max(1, job.maxPages)) * 100))
                  }%`,
                }}
              />
            </div>
          </div>
        )}
      </section>

      {/* Historical Run Selector + Exports */}
      <section className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <label htmlFor="history-select" className="text-xs font-semibold text-slate-600 whitespace-nowrap">
            Audit Run
          </label>
          <select
            id="history-select"
            value={selectedRunId ?? ''}
            onChange={(e) => onSelectRun(e.target.value)}
            className="px-3 py-1.5 text-sm border border-slate-300 rounded-md bg-white max-w-md"
          >
            {runs.map((r) => (
              <option key={r.run_id} value={r.run_id}>
                {r.domain} · Score {r.overall_readiness_score ?? 'N/A'} · {r.pages_audited} audited ({r.run_id})
              </option>
            ))}
          </select>
        </div>

        {report && (
          <div className="flex items-center gap-2">
            <a
              href={`/api/audits/${encodeURIComponent(report.run.run_id)}/export.csv`}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-slate-700 bg-white border border-slate-300 hover:bg-slate-50 rounded-md whitespace-nowrap shrink-0"
            >
              <Download className="w-3.5 h-3.5" aria-hidden="true" />
              <span>Export CSV</span>
            </a>
            <a
              href={`/api/audits/${encodeURIComponent(report.run.run_id)}/export.pdf`}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-white bg-slate-900 hover:bg-slate-800 rounded-md whitespace-nowrap shrink-0"
            >
              <Download className="w-3.5 h-3.5" aria-hidden="true" />
              <span>Export PDF</span>
            </a>
          </div>
        )}
      </section>

      {loadingReport && (
        <div className="bg-white border border-slate-200 rounded-lg p-8 text-sm text-slate-500">
          Loading audit findings...
        </div>
      )}

      {!loadingReport && report && (
        <>
          {/* KPI Summary Strip */}
          <section className="grid grid-cols-2 md:grid-cols-5 gap-4">
            <div className="bg-white border border-slate-200 rounded-lg p-4">
              <div className="text-xs text-slate-500">Overall Readiness</div>
              <div className="mt-1 text-2xl font-semibold font-mono tabular-nums text-slate-900">
                {report.run.overall_readiness_score !== null
                  ? `${report.run.overall_readiness_score.toFixed(1)} / 100`
                  : 'Unavailable'}
              </div>
              <div className="mt-1 text-xs text-slate-500 font-mono tabular-nums">
                Confidence {((report.run.confidence_index ?? 0) * 100).toFixed(0)}%
              </div>
            </div>
            <div className="bg-white border border-slate-200 rounded-lg p-4">
              <div className="text-xs text-slate-500">Pages Discovered</div>
              <div className="mt-1 text-2xl font-semibold font-mono tabular-nums text-slate-900">
                {report.run.pages_discovered}
              </div>
              <div className="mt-1 text-xs text-slate-500">Sitemap &amp; internal links</div>
            </div>
            <div className="bg-white border border-slate-200 rounded-lg p-4">
              <div className="text-xs text-slate-500">Successfully Audited</div>
              <div className="mt-1 text-2xl font-semibold font-mono tabular-nums text-emerald-700">
                {report.run.pages_audited}
              </div>
              <div className="mt-1 text-xs text-slate-500">Scored HTML pages</div>
            </div>
            <div className="bg-white border border-slate-200 rounded-lg p-4">
              <div className="text-xs text-slate-500">Failed Pages</div>
              <div className="mt-1 text-2xl font-semibold font-mono tabular-nums text-red-700">
                {report.run.pages_failed}
              </div>
              <div className="mt-1 text-xs text-slate-500">HTTP / Timeout errors</div>
            </div>
            <div className="bg-white border border-slate-200 rounded-lg p-4">
              <div className="text-xs text-slate-500">Filtered Pages</div>
              <div className="mt-1 text-2xl font-semibold font-mono tabular-nums text-amber-700">
                {report.run.pages_filtered}
              </div>
              <div className="mt-1 text-xs text-slate-500">Robots / Limit / Non-HTML</div>
            </div>
          </section>

          <p className="text-xs text-slate-500">
            Scope note: Readiness measures crawl accessibility, schema validity, and NLP extractability. It does not guarantee citation by external AI systems.
          </p>

          {/* Category Breakdown */}
          {categoryAverages.length > 0 && (
            <section className="bg-white border border-slate-200 rounded-lg p-5">
              <h3 className="text-sm font-semibold text-slate-900 mb-4">
                Category-Wise Mean Readiness Scores
              </h3>
              <div className="grid grid-cols-1 md:grid-cols-5 gap-5">
                {categoryAverages.map((c) => {
                  const pct = Math.min(100, Math.round((c.val / c.max) * 100));
                  return (
                    <div key={c.label}>
                      <div className="flex items-baseline justify-between text-xs mb-1.5">
                        <span className="font-medium text-slate-700 truncate pr-2">{c.label}</span>
                        <span className="font-mono tabular-nums text-slate-900 shrink-0">
                          {c.val.toFixed(1)}/{c.max}
                        </span>
                      </div>
                      <div className="w-full h-2 bg-slate-100 rounded-full overflow-hidden">
                        <div className="h-full bg-teal-700" style={{width: `${pct}%`}} />
                      </div>
                    </div>
                  );
                })}
              </div>
            </section>
          )}

          {/* Page Table & Inspector Split */}
          <section className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            <div className="lg:col-span-6 bg-white border border-slate-200 rounded-lg overflow-hidden">
              <div className="px-4 py-3 border-b border-slate-200 flex items-center justify-between gap-2">
                <h3 className="text-sm font-semibold text-slate-900">
                  Page-Level Audit Records ({filteredPages.length})
                </h3>
                <div className="flex items-center gap-1 p-0.5 bg-slate-100 rounded-md text-xs">
                  {(['all', 'available', 'issues'] as const).map((f) => (
                    <button
                      key={f}
                      type="button"
                      onClick={() => setStatusFilter(f)}
                      className={`px-2.5 py-1 rounded capitalize transition-colors ${
                        statusFilter === f
                          ? 'bg-white text-slate-900 font-medium shadow-xs'
                          : 'text-slate-600 hover:text-slate-900'
                      }`}
                    >
                      {f}
                    </button>
                  ))}
                </div>
              </div>
              <div className="divide-y divide-slate-100 max-h-[620px] overflow-y-auto">
                {filteredPages.map((p) => {
                  const selected = activePage?.url === p.url;
                  return (
                    <button
                      key={p.url}
                      type="button"
                      onClick={() => setSelectedPageUrl(p.url)}
                      className={`w-full text-left px-4 py-3 flex items-center justify-between gap-3 transition-colors ${
                        selected ? 'bg-teal-50' : 'hover:bg-slate-50'
                      }`}
                    >
                      <div className="min-w-0">
                        <div className="text-xs font-mono text-slate-900 truncate">{p.url}</div>
                        <div className="mt-1 text-xs text-slate-500">
                          {p.status} · HTTP {p.http_status_code ?? '—'} · {p.extracted_word_count} words ·{' '}
                          {p.recommendations.length} fixes
                        </div>
                      </div>
                      <div className="text-right shrink-0">
                        <div className="text-sm font-semibold font-mono tabular-nums text-slate-900">
                          {p.overall_score !== null ? p.overall_score.toFixed(1) : 'N/A'}
                        </div>
                        <div className="text-[11px] text-slate-500">
                          {p.is_available ? '/ 100' : 'Unavailable'}
                        </div>
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Active Page Detail Panel */}
            <div className="lg:col-span-6 bg-white border border-slate-200 rounded-lg p-5 space-y-5">
              {!activePage ? (
                <div className="text-sm text-slate-500">Select a page to inspect evidence and fixes.</div>
              ) : (
                <>
                  <div className="pb-4 border-b border-slate-100 flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <div className="text-xs text-slate-500">
                        {activePage.discovery_source} · Depth {activePage.depth} · HTTP{' '}
                        {activePage.http_status_code ?? 'None'}
                      </div>
                      <h4 className="mt-1 text-sm font-semibold text-slate-900 break-all">
                        {activePage.title || activePage.url}
                      </h4>
                      <a
                        href={activePage.url}
                        target="_blank"
                        rel="noreferrer"
                        className="mt-1 inline-flex items-center gap-1 text-xs font-mono text-teal-700 hover:underline break-all"
                      >
                        <span>{activePage.url}</span>
                        <ExternalLink className="w-3 h-3 shrink-0" aria-hidden="true" />
                      </a>
                    </div>
                    <div className="text-right shrink-0">
                      <div className="text-xl font-semibold font-mono tabular-nums text-slate-900">
                        {activePage.overall_score !== null
                          ? `${activePage.overall_score.toFixed(1)} / 100`
                          : 'Unavailable'}
                      </div>
                      <div className="text-xs text-slate-500 font-mono tabular-nums">
                        Conf {Math.round(activePage.confidence_index * 100)}%
                      </div>
                    </div>
                  </div>

                  {!activePage.is_available ? (
                    <div className="p-3 bg-red-50 border border-red-200 rounded text-xs text-red-800">
                      Unavailable for scoring: {activePage.unavailable_reason || activePage.failure_reason}
                    </div>
                  ) : (
                    <>
                      {/* ML Prediction */}
                      {activePage.ml_prediction && (
                        <div className="pb-4 border-b border-slate-100">
                          <div className="flex items-center justify-between text-xs mb-2">
                            <span className="font-semibold text-slate-900">
                              ML Extractability Prediction (Domain-Grouped Model)
                            </span>
                            <span className="font-mono tabular-nums text-teal-800 font-semibold">
                              P(High Extractability) ={' '}
                              {(activePage.ml_prediction.predicted_probability * 100).toFixed(1)}%
                            </span>
                          </div>
                          <div className="grid grid-cols-2 gap-2 text-xs">
                            {activePage.ml_prediction.top_feature_contributions.map((drv) => (
                              <div
                                key={drv.feature}
                                className="flex items-center justify-between px-2.5 py-1.5 bg-slate-50 rounded border border-slate-200"
                              >
                                <span className="font-mono text-slate-700 truncate pr-2">
                                  {drv.feature}
                                </span>
                                <span
                                  className={`font-mono tabular-nums shrink-0 ${
                                    drv.log_odds_contribution >= 0
                                      ? 'text-emerald-700'
                                      : 'text-red-700'
                                  }`}
                                >
                                  {drv.log_odds_contribution >= 0 ? '+' : ''}
                                  {drv.log_odds_contribution.toFixed(3)}
                                </span>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}

                      {/* AI Crawler Policy Matrix */}
                      <div className="pb-4 border-b border-slate-100">
                        <div className="text-xs font-semibold text-slate-900 mb-2">
                          AI Crawler robots.txt Directives (Distinct from Live Indexing)
                        </div>
                        <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 text-xs">
                          {activePage.ai_crawler_policies.map((pol) => (
                            <div
                              key={pol.user_agent}
                              className="px-2.5 py-1.5 bg-slate-50 border border-slate-200 rounded flex items-center justify-between"
                            >
                              <span className="font-mono text-slate-800 truncate pr-1">
                                {pol.user_agent}
                              </span>
                              <span
                                className={`font-medium capitalize ${
                                  pol.robots_directive === 'disallowed'
                                    ? 'text-red-700'
                                    : pol.robots_directive === 'allowed'
                                    ? 'text-emerald-700'
                                    : 'text-slate-600'
                                }`}
                              >
                                {pol.robots_directive}
                              </span>
                            </div>
                          ))}
                        </div>
                      </div>

                      {/* NLP & Schema Summary */}
                      <div className="pb-4 border-b border-slate-100 grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                        <div>
                          <div className="text-slate-500">Flesch Ease</div>
                          <div className="font-mono tabular-nums font-medium text-slate-900">
                            {activePage.readability_flesch_ease ?? 'N/A'}
                          </div>
                        </div>
                        <div>
                          <div className="text-slate-500">Main Content</div>
                          <div className="font-mono tabular-nums font-medium text-slate-900">
                            {(activePage.main_to_boilerplate_ratio * 100).toFixed(0)}%
                          </div>
                        </div>
                        <div>
                          <div className="text-slate-500">Valid JSON-LD</div>
                          <div className="font-mono tabular-nums font-medium text-slate-900">
                            {activePage.json_ld_valid_count} / {activePage.json_ld_blocks_found}
                          </div>
                        </div>
                        <div>
                          <div className="text-slate-500">External Refs</div>
                          <div className="font-mono tabular-nums font-medium text-slate-900">
                            {activePage.external_citation_count}
                          </div>
                        </div>
                      </div>

                      {/* Deductions & Recommendations */}
                      <div className="space-y-3 max-h-[300px] overflow-y-auto pr-1">
                        <div className="text-xs font-semibold text-slate-900">
                          Actionable Recommendations ({activePage.recommendations.length})
                        </div>
                        {activePage.recommendations.length === 0 ? (
                          <p className="text-xs text-emerald-700">
                            No remediation issues detected on this page.
                          </p>
                        ) : (
                          activePage.recommendations.map((rec, idx) => (
                            <div
                              key={`${rec.category}-${idx}`}
                              className="p-3 bg-slate-50 border border-slate-200 rounded-md space-y-1.5 text-xs"
                            >
                              <div className="flex items-center justify-between gap-2">
                                <span className="font-semibold text-slate-900">
                                  {rec.problem_description}
                                </span>
                                <span
                                  className={`uppercase font-mono text-[11px] font-semibold shrink-0 ${
                                    rec.severity === 'high'
                                      ? 'text-red-700'
                                      : rec.severity === 'medium'
                                      ? 'text-amber-700'
                                      : 'text-slate-600'
                                  }`}
                                >
                                  {rec.severity}
                                </span>
                              </div>
                              <p className="text-slate-600">
                                <span className="font-medium text-slate-800">Evidence:</span> {rec.evidence}
                              </p>
                              <p className="text-slate-700">
                                <span className="font-medium text-slate-900">Fix:</span>{' '}
                                {rec.recommended_solution} ({rec.expected_improvement})
                              </p>
                              {rec.suggested_snippet && (
                                <pre className="mt-1 p-2 bg-white border border-slate-200 rounded font-mono text-[11px] text-slate-800 overflow-x-auto">
                                  {rec.suggested_snippet}
                                </pre>
                              )}
                            </div>
                          ))
                        )}
                      </div>
                    </>
                  )}
                </>
              )}
            </div>
          </section>
        </>
      )}
    </div>
  );
}
