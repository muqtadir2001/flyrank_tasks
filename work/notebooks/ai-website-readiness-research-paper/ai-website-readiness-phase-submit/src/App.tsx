import {useCallback, useEffect, useState} from 'react';
import {
  BarChart3,
  BookOpen,
  ChevronRight,
  GitCompare,
  Globe,
  Terminal,
} from 'lucide-react';
import {AuditWorkspace} from './components/AuditWorkspace';
import {CitationLogView} from './components/CitationLogView';
import {CompareView} from './components/CompareView';
import {ExperimentsView} from './components/ExperimentsView';
import {TestsAndFilesView} from './components/TestsAndFilesView';
import type {AuditRunSummary} from './types';

type TabId = 'audit' | 'compare' | 'experiments' | 'citations' | 'tests';

export default function App() {
  const [activeTab, setActiveTab] = useState<TabId>('audit');
  const [runs, setRuns] = useState<AuditRunSummary[]>([]);
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);

  const fetchRuns = useCallback(async (preferRunId?: string) => {
    try {
      const res = await fetch('/api/audits');
      if (!res.ok) return;
      const data = await res.json();
      const list: AuditRunSummary[] = data.runs ?? [];
      setRuns(list);
      if (preferRunId) {
        setSelectedRunId(preferRunId);
      } else if (list.length > 0) {
        const firstAudited = list.find((r) => r.pages_audited > 0) ?? list[0];
        setSelectedRunId((prev) => prev ?? firstAudited.run_id);
      }
    } catch {
      // ignore initial error
    }
  }, []);

  useEffect(() => {
    fetchRuns();
  }, [fetchRuns]);

  const navItems: {id: TabId; label: string; icon: typeof Globe}[] = [
    {id: 'audit', label: 'Website Audit', icon: Globe},
    {id: 'compare', label: 'Compare Sites', icon: GitCompare},
    {id: 'experiments', label: 'ML & Experiments', icon: BarChart3},
    {id: 'citations', label: 'Citation Protocol', icon: BookOpen},
    {id: 'tests', label: 'Source & Tests', icon: Terminal},
  ];

  const activeTitle = navItems.find((n) => n.id === activeTab)?.label ?? 'Website Audit';

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 flex">
      <aside className="w-64 shrink-0 bg-white border-r border-slate-200 flex flex-col justify-between">
        <div>
          <div className="px-5 py-5 border-b border-slate-200">
            <h1 className="text-sm font-semibold tracking-tight text-slate-900 leading-snug">
              AI Readiness &amp; Visibility Lab
            </h1>
            <p className="mt-1 text-xs text-slate-500">
              Crawler · Audit · NLP · ML Benchmark
            </p>
          </div>

          <nav className="p-3 space-y-1" aria-label="Workspace navigation">
            {navItems.map((item) => {
              const Icon = item.icon;
              const active = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setActiveTab(item.id)}
                  className={`w-full flex items-center gap-2.5 px-3 py-2 text-sm font-medium rounded-md transition-colors whitespace-nowrap shrink-0 ${
                    active
                      ? 'bg-teal-700 text-white'
                      : 'text-slate-700 hover:bg-slate-100 hover:text-slate-900'
                  }`}
                >
                  <Icon className="w-4 h-4 shrink-0" aria-hidden="true" />
                  <span className="truncate">{item.label}</span>
                </button>
              );
            })}
          </nav>
        </div>

        <div className="px-5 py-4 border-t border-slate-200 text-xs text-slate-500 space-y-1">
          <div className="font-mono tabular-nums">{runs.length} audit runs stored</div>
          <div>Python 3.11 · SQLite 3.40</div>
        </div>
      </aside>

      <div className="flex-1 min-w-0 flex flex-col">
        <header className="h-16 bg-white border-b border-slate-200 px-8 flex items-center justify-between gap-8 shrink-0">
          <div className="flex items-center gap-2 text-sm text-slate-600 min-w-0">
            <span className="font-medium text-slate-900 whitespace-nowrap shrink-0">
              AI Website Readiness System
            </span>
            <ChevronRight className="w-4 h-4 text-slate-400 shrink-0" aria-hidden="true" />
            <span className="truncate">{activeTitle}</span>
          </div>

          <button
            type="button"
            onClick={() => setActiveTab('experiments')}
            className="px-3.5 py-1.5 text-xs font-semibold text-teal-800 bg-teal-50 border border-teal-200 hover:bg-teal-100 rounded-md transition-colors whitespace-nowrap shrink-0"
          >
            View 10-Domain ML Benchmark
          </button>
        </header>

        <main className="flex-1 p-8 max-w-7xl w-full">
          {activeTab === 'audit' && (
            <AuditWorkspace
              runs={runs}
              selectedRunId={selectedRunId}
              onSelectRun={setSelectedRunId}
              onAuditCompleted={(runId) => fetchRuns(runId)}
            />
          )}
          {activeTab === 'compare' && <CompareView runs={runs} />}
          {activeTab === 'experiments' && <ExperimentsView />}
          {activeTab === 'citations' && <CitationLogView />}
          {activeTab === 'tests' && <TestsAndFilesView />}
        </main>
      </div>
    </div>
  );
}
