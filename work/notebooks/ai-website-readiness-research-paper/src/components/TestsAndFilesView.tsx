import {useCallback, useEffect, useState} from 'react';
import {CheckCircle2, FolderTree, Play, XCircle} from 'lucide-react';

interface ManifestFile {
  path: string;
  bytes: number;
  lines: number;
}

interface TestResult {
  passed: boolean;
  testsRun: number;
  totalDurationMs: number;
  testOutput: string;
}

export function TestsAndFilesView() {
  const [files, setFiles] = useState<ManifestFile[]>([]);
  const [selectedPath, setSelectedPath] = useState<string>('app/pipeline.py');
  const [content, setContent] = useState<string>('');
  const [testResult, setTestResult] = useState<TestResult | null>(null);
  const [running, setRunning] = useState(false);

  const loadFile = useCallback(async (filePath: string) => {
    setSelectedPath(filePath);
    const res = await fetch(`/api/project/file?path=${encodeURIComponent(filePath)}`);
    if (res.ok) {
      const data = await res.json();
      setContent(data.content);
    }
  }, []);

  useEffect(() => {
    fetch('/api/project/overview')
      .then((r) => r.json())
      .then((data) => {
        setFiles(data.files ?? []);
        loadFile('app/pipeline.py');
      })
      .catch(() => {});
  }, [loadFile]);

  async function runSuite() {
    setRunning(true);
    try {
      const res = await fetch('/api/tests/run', {method: 'POST'});
      if (res.ok) setTestResult(await res.json());
    } finally {
      setRunning(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold text-slate-900">
            Automated Verification Suite &amp; Source Explorer
          </h2>
          <p className="mt-1 text-sm text-slate-600">
            Executes all Python unit &amp; integration tests across crawler, audit, NLP, scoring, ML, and SQLite.
          </p>
        </div>
        <button
          type="button"
          onClick={runSuite}
          disabled={running}
          className="inline-flex items-center gap-2 px-4 py-2 text-xs font-semibold text-white bg-teal-700 hover:bg-teal-800 disabled:opacity-60 rounded-md whitespace-nowrap shrink-0"
        >
          <Play className="w-3.5 h-3.5" aria-hidden="true" />
          <span>{running ? 'Running All Tests...' : 'Run Python Test Suite'}</span>
        </button>
      </div>

      {testResult && (
        <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-200 flex items-center gap-2 text-sm font-semibold">
            {testResult.passed ? (
              <CheckCircle2 className="w-4 h-4 text-emerald-700" aria-hidden="true" />
            ) : (
              <XCircle className="w-4 h-4 text-red-700" aria-hidden="true" />
            )}
            <span>
              {testResult.passed ? 'All Tests Passed' : 'Test Failure'} · {testResult.testsRun} tests ·{' '}
              <span className="font-mono tabular-nums">{testResult.totalDurationMs} ms</span>
            </span>
          </div>
          <pre className="p-4 text-xs font-mono text-slate-800 overflow-x-auto max-h-60">
            {testResult.testOutput}
          </pre>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-4 bg-white border border-slate-200 rounded-lg overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-200 flex items-center gap-2 text-xs font-semibold text-slate-700">
            <FolderTree className="w-4 h-4 text-slate-500" aria-hidden="true" />
            <span>Repository Files ({files.length})</span>
          </div>
          <ul className="divide-y divide-slate-100 max-h-[500px] overflow-y-auto">
            {files.map((f) => (
              <li key={f.path}>
                <button
                  type="button"
                  onClick={() => loadFile(f.path)}
                  className={`w-full text-left px-4 py-2 text-xs flex items-center justify-between gap-2 ${
                    f.path === selectedPath
                      ? 'bg-teal-50 text-teal-800 font-semibold'
                      : 'text-slate-700 hover:bg-slate-50'
                  }`}
                >
                  <span className="font-mono truncate">{f.path}</span>
                  <span className="font-mono tabular-nums text-slate-400 shrink-0">{f.lines}L</span>
                </button>
              </li>
            ))}
          </ul>
        </div>

        <div className="lg:col-span-8 bg-white border border-slate-200 rounded-lg overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-200 bg-slate-50 text-xs font-mono text-slate-800">
            project/{selectedPath}
          </div>
          <pre className="p-4 text-xs font-mono text-slate-800 overflow-x-auto max-h-[500px] leading-relaxed">
            {content}
          </pre>
        </div>
      </div>
    </div>
  );
}
