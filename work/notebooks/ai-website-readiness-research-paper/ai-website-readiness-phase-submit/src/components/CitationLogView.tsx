import {useEffect, useState} from 'react';
import type {CitationObservation} from '../types';

export function CitationLogView() {
  const [observations, setObservations] = useState<CitationObservation[]>([]);
  const [pageUrl, setPageUrl] = useState('https://schema.org/');
  const [domain, setDomain] = useState('schema.org');
  const [queryText, setQueryText] = useState('');
  const [aiPlatform, setAiPlatform] = useState('Perplexity');
  const [modelId, setModelId] = useState('sonar-pro');
  const [retrieved, setRetrieved] = useState(1);
  const [cited, setCited] = useState(1);
  const [notes, setNotes] = useState('');
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);

  async function loadObservations() {
    try {
      const res = await fetch('/api/observations');
      if (res.ok) {
        const data = await res.json();
        setObservations(data.observations ?? []);
      }
    } catch {
      // ignore
    }
  }

  useEffect(() => {
    loadObservations();
  }, []);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setFeedback(null);
    try {
      const res = await fetch('/api/observations', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({
          page_url: pageUrl,
          domain,
          query_text: queryText,
          ai_platform: aiPlatform,
          model_identifier: modelId,
          retrieved_in_search: retrieved,
          cited_in_answer: cited,
          notes,
        }),
      });
      if (!res.ok) {
        throw new Error('Failed to log observation.');
      }
      setQueryText('');
      setNotes('');
      setFeedback('Controlled citation observation saved to SQLite.');
      await loadObservations();
    } catch (err) {
      setFeedback(err instanceof Error ? err.message : 'Error saving observation.');
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-slate-900">
          AI Search Citation Observation Protocol
        </h2>
        <p className="mt-1 text-sm text-slate-600 max-w-3xl">
          Record verified external AI search retrieval and citation outcomes under controlled queries.
          These ground-truth labels are stored separately from technical readiness scores.
        </p>
      </div>

      <form
        onSubmit={handleSubmit}
        className="bg-white border border-slate-200 rounded-lg p-5 grid grid-cols-1 md:grid-cols-3 gap-4"
      >
        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">Page URL</label>
          <input
            type="url"
            required
            value={pageUrl}
            onChange={(e) => setPageUrl(e.target.value)}
            className="w-full px-3 py-2 text-sm border border-slate-300 rounded-md"
          />
        </div>
        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">Domain</label>
          <input
            type="text"
            required
            value={domain}
            onChange={(e) => setDomain(e.target.value)}
            className="w-full px-3 py-2 text-sm border border-slate-300 rounded-md"
          />
        </div>
        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">Controlled Query</label>
          <input
            type="text"
            required
            value={queryText}
            onChange={(e) => setQueryText(e.target.value)}
            placeholder="e.g. What is Schema.org JSON-LD?"
            className="w-full px-3 py-2 text-sm border border-slate-300 rounded-md"
          />
        </div>
        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">AI Platform</label>
          <select
            value={aiPlatform}
            onChange={(e) => setAiPlatform(e.target.value)}
            className="w-full px-3 py-2 text-sm border border-slate-300 rounded-md bg-white"
          >
            <option>ChatGPT Search</option>
            <option>Perplexity</option>
            <option>Claude</option>
            <option>Google AI Overviews</option>
          </select>
        </div>
        <div>
          <label className="block text-xs font-semibold text-slate-700 mb-1">Model Identifier</label>
          <input
            type="text"
            required
            value={modelId}
            onChange={(e) => setModelId(e.target.value)}
            className="w-full px-3 py-2 text-sm border border-slate-300 rounded-md"
          />
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Retrieved</label>
            <select
              value={retrieved}
              onChange={(e) => setRetrieved(Number(e.target.value))}
              className="w-full px-3 py-2 text-sm border border-slate-300 rounded-md bg-white"
            >
              <option value={1}>Yes (1)</option>
              <option value={0}>No (0)</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Cited</label>
            <select
              value={cited}
              onChange={(e) => setCited(Number(e.target.value))}
              className="w-full px-3 py-2 text-sm border border-slate-300 rounded-md bg-white"
            >
              <option value={1}>Yes (1)</option>
              <option value={0}>No (0)</option>
            </select>
          </div>
        </div>
        <div className="md:col-span-2">
          <label className="block text-xs font-semibold text-slate-700 mb-1">Notes</label>
          <input
            type="text"
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Optional response variation or run notes"
            className="w-full px-3 py-2 text-sm border border-slate-300 rounded-md"
          />
        </div>
        <div className="flex items-end">
          <button
            type="submit"
            disabled={saving}
            className="w-full px-4 py-2 text-sm font-semibold text-white bg-teal-700 hover:bg-teal-800 rounded-md"
          >
            {saving ? 'Saving...' : 'Log Observation'}
          </button>
        </div>
      </form>

      {feedback && <p className="text-xs font-medium text-teal-800">{feedback}</p>}

      <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-200">
          <h3 className="text-sm font-semibold text-slate-900">
            Recorded AI Citation Observations ({observations.length})
          </h3>
        </div>
        {observations.length === 0 ? (
          <div className="p-6 text-sm text-slate-500">
            No external AI citation observations logged yet. Use the form above to record verified controlled query results.
          </div>
        ) : (
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 text-xs font-medium text-slate-500">
                <th className="py-2.5 px-4">Platform · Model</th>
                <th className="py-2.5 px-4">Query</th>
                <th className="py-2.5 px-4">URL</th>
                <th className="py-2.5 px-4 text-right">Retrieved</th>
                <th className="py-2.5 px-4 text-right">Cited</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-xs">
              {observations.map((o) => (
                <tr key={o.observation_id} className="hover:bg-slate-50">
                  <td className="py-2.5 px-4 text-slate-900">
                    {o.ai_platform} · <span className="font-mono">{o.model_identifier}</span>
                  </td>
                  <td className="py-2.5 px-4 text-slate-700">{o.query_text}</td>
                  <td className="py-2.5 px-4 font-mono text-slate-700 truncate max-w-xs">{o.page_url}</td>
                  <td className="py-2.5 px-4 text-right font-mono">{o.retrieved_in_search}</td>
                  <td className="py-2.5 px-4 text-right font-mono">{o.cited_in_answer}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
