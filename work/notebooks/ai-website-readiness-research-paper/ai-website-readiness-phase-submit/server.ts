import express from 'express';
import {execFile, spawn} from 'node:child_process';
import crypto from 'node:crypto';
import fs from 'node:fs/promises';
import path from 'node:path';
import {promisify} from 'node:util';
import {createServer as createViteServer} from 'vite';

const execFileAsync = promisify(execFile);

const ROOT_DIR = process.cwd();
const PROJECT_DIR = path.resolve(ROOT_DIR, 'project');

const ALLOWED_PROJECT_FILES = [
  'README.md',
  'requirements.txt',
  'config/settings.json',
  'docs/PHASE_1_ARCHITECTURE.md',
  'docs/FINAL_REPORT.md',
  'app/main.py',
  'app/config.py',
  'app/pipeline.py',
  'app/api.py',
  'app/core/schemas.py',
  'app/crawler/crawler.py',
  'app/audit/technical_auditor.py',
  'app/extractors/content_analyzer.py',
  'app/scoring/readiness_scorer.py',
  'app/recommendations/engine.py',
  'app/ml/metrics.py',
  'app/ml/models.py',
  'app/ml/pipeline.py',
  'app/ml/citation_protocol.py',
  'app/reports/exporter.py',
  'app/database/schema.sql',
  'app/database/db_manager.py',
  'app/dashboard/streamlit_app.py',
  'experiments/run_experiments.py',
  'tests/test_phase1_architecture.py',
  'tests/test_crawler_and_audit.py',
  'tests/test_extract_score_recommend.py',
  'tests/test_ml_and_end_to_end.py',
];

interface CrawlJob {
  jobId: string;
  url: string;
  status: 'running' | 'completed' | 'failed';
  discovered: number;
  processed: number;
  maxPages: number;
  currentUrl: string | null;
  currentStatus: string | null;
  runId: string | null;
  error: string | null;
}

const crawlJobs = new Map<string, CrawlJob>();

async function runPythonJson(script: string, args: string[] = []): Promise<unknown> {
  const {stdout} = await execFileAsync('python3', ['-c', script, ...args], {
    cwd: ROOT_DIR,
    env: {...process.env, PYTHONPATH: PROJECT_DIR},
    timeout: 20000,
    maxBuffer: 10 * 1024 * 1024,
  });
  return JSON.parse(stdout);
}

async function startServer() {
  const app = express();
  app.use(express.json());

  app.get('/api/audits', async (_req, res) => {
    try {
      const runs = await runPythonJson(`
import json
from app.config import load_settings
from app.database.db_manager import DatabaseManager
cfg = load_settings()
db = DatabaseManager(cfg.database.sqlite_path, cfg.database.enable_foreign_keys)
db.initialize_database()
print(json.dumps(db.list_audit_runs(limit=50)))
`);
      res.json({runs});
    } catch (error) {
      res.status(500).json({error: error instanceof Error ? error.message : 'Failed to list audits'});
    }
  });

  app.get('/api/audits/jobs/:jobId', (req, res) => {
    const job = crawlJobs.get(req.params.jobId);
    if (!job) {
      res.status(404).json({error: 'Crawl job not found'});
      return;
    }
    res.json(job);
  });

  app.post('/api/audits/start', (req, res) => {
    const rawUrl = typeof req.body?.url === 'string' ? req.body.url.trim() : '';
    const maxDepth = Math.min(4, Math.max(0, Number(req.body?.maxDepth ?? 2)));
    const maxPages = Math.min(40, Math.max(1, Number(req.body?.maxPages ?? 10)));

    if (!rawUrl || (!rawUrl.startsWith('http://') && !rawUrl.startsWith('https://'))) {
      res.status(400).json({error: 'Please enter a valid http:// or https:// website URL.'});
      return;
    }

    const jobId = `job-${crypto.randomUUID().slice(0, 8)}`;
    const job: CrawlJob = {
      jobId,
      url: rawUrl,
      status: 'running',
      discovered: 0,
      processed: 0,
      maxPages,
      currentUrl: rawUrl,
      currentStatus: 'initializing',
      runId: null,
      error: null,
    };
    crawlJobs.set(jobId, job);

    const child = spawn(
      'python3',
      [
        '-m',
        'app.pipeline',
        '--url',
        rawUrl,
        '--max-depth',
        String(maxDepth),
        '--max-pages',
        String(maxPages),
        '--delay',
        '0.15',
        '--json-events',
      ],
      {
        cwd: ROOT_DIR,
        env: {...process.env, PYTHONPATH: PROJECT_DIR},
      },
    );

    let buffer = '';
    let stderrBuf = '';

    child.stdout.on('data', (chunk: Buffer) => {
      buffer += chunk.toString('utf-8');
      const lines = buffer.split('\n');
      buffer = lines.pop() ?? '';
      for (const line of lines) {
        const trimmed = line.trim();
        if (!trimmed) continue;
        try {
          const ev = JSON.parse(trimmed) as Record<string, unknown>;
          if (ev.event === 'started' && typeof ev.run_id === 'string') {
            job.runId = ev.run_id;
          } else if (ev.event === 'crawl_progress') {
            job.discovered = Number(ev.discovered ?? job.discovered);
            job.processed = Number(ev.processed ?? job.processed);
            job.currentUrl = typeof ev.url === 'string' ? ev.url : job.currentUrl;
            job.currentStatus = typeof ev.status === 'string' ? ev.status : job.currentStatus;
          } else if (ev.event === 'result' && typeof ev.run_id === 'string') {
            job.runId = ev.run_id;
            job.status = 'completed';
          }
        } catch {
          // ignore non-JSON log lines
        }
      }
    });

    child.stderr.on('data', (chunk: Buffer) => {
      stderrBuf += chunk.toString('utf-8');
    });

    child.on('close', (code) => {
      if (code === 0 && job.runId) {
        job.status = 'completed';
      } else if (job.status !== 'completed') {
        job.status = 'failed';
        job.error = stderrBuf.trim() || `Pipeline exited with code ${code}`;
      }
    });

    res.json({jobId});
  });

  app.get('/api/audits/:runId', async (req, res) => {
    try {
      const report = await runPythonJson(
        `
import json, sys
from pathlib import Path
from app.config import PROJECT_ROOT, load_settings
from app.database.db_manager import DatabaseManager
from app.ml.pipeline import predict_from_saved_model

cfg = load_settings()
db = DatabaseManager(cfg.database.sqlite_path, cfg.database.enable_foreign_keys)
report = db.get_full_run_report(sys.argv[1])
if report is None:
    print("null")
else:
    model_path = PROJECT_ROOT / "models" / "extractability_lr_model.json"
    for p in report["pages"]:
        if p.get("is_available"):
            p["ml_prediction"] = predict_from_saved_model(p, model_path)
    print(json.dumps(report))
`,
        [req.params.runId],
      );
      if (!report) {
        res.status(404).json({error: 'Audit run not found'});
        return;
      }
      res.json(report);
    } catch (error) {
      res.status(500).json({error: error instanceof Error ? error.message : 'Failed to load audit'});
    }
  });

  app.get('/api/audits/:runId/export.csv', async (req, res) => {
    try {
      const {stdout} = await execFileAsync(
        'python3',
        [
          '-c',
          `
import sys
from app.config import load_settings
from app.database.db_manager import DatabaseManager
from app.reports.exporter import export_run_to_csv
cfg = load_settings()
db = DatabaseManager(cfg.database.sqlite_path, cfg.database.enable_foreign_keys)
report = db.get_full_run_report(sys.argv[1])
if report is None:
    sys.exit(2)
sys.stdout.write(export_run_to_csv(report))
`,
          req.params.runId,
        ],
        {cwd: ROOT_DIR, env: {...process.env, PYTHONPATH: PROJECT_DIR}},
      );
      res.setHeader('Content-Type', 'text/csv; charset=utf-8');
      res.setHeader('Content-Disposition', `attachment; filename="${req.params.runId}.csv"`);
      res.send(stdout);
    } catch {
      res.status(404).json({error: 'Audit run not found for CSV export'});
    }
  });

  app.get('/api/audits/:runId/export.pdf', async (req, res) => {
    try {
      const {stdout} = await execFileAsync(
        'python3',
        [
          '-c',
          `
import sys
from app.config import load_settings
from app.database.db_manager import DatabaseManager
from app.reports.exporter import export_run_to_pdf
cfg = load_settings()
db = DatabaseManager(cfg.database.sqlite_path, cfg.database.enable_foreign_keys)
report = db.get_full_run_report(sys.argv[1])
if report is None:
    sys.exit(2)
sys.stdout.buffer.write(export_run_to_pdf(report))
`,
          req.params.runId,
        ],
        {
          cwd: ROOT_DIR,
          env: {...process.env, PYTHONPATH: PROJECT_DIR},
          encoding: 'buffer',
          maxBuffer: 10 * 1024 * 1024,
        },
      );
      res.setHeader('Content-Type', 'application/pdf');
      res.setHeader('Content-Disposition', `attachment; filename="${req.params.runId}.pdf"`);
      res.send(stdout);
    } catch {
      res.status(404).json({error: 'Audit run not found for PDF export'});
    }
  });

  app.get('/api/experiments/results', async (_req, res) => {
    try {
      const raw = await fs.readFile(
        path.join(PROJECT_DIR, 'experiments', 'results', 'benchmark_results.json'),
        'utf-8',
      );
      res.json(JSON.parse(raw));
    } catch (error) {
      res.status(500).json({
        error: error instanceof Error ? error.message : 'Benchmark results not found',
      });
    }
  });

  app.get('/api/observations', async (_req, res) => {
    try {
      const observations = await runPythonJson(`
import json
from app.config import load_settings
from app.database.db_manager import DatabaseManager
cfg = load_settings()
db = DatabaseManager(cfg.database.sqlite_path, cfg.database.enable_foreign_keys)
db.initialize_database()
print(json.dumps(db.list_citation_observations(limit=100)))
`);
      res.json({observations});
    } catch (error) {
      res.status(500).json({error: error instanceof Error ? error.message : 'Failed to load observations'});
    }
  });

  app.post('/api/observations', async (req, res) => {
    try {
      const payload = JSON.stringify(req.body ?? {});
      const created = await runPythonJson(
        `
import json, sys
from dataclasses import asdict
from app.config import load_settings
from app.database.db_manager import DatabaseManager
from app.ml.citation_protocol import log_citation_observation

data = json.loads(sys.argv[1])
cfg = load_settings()
db = DatabaseManager(cfg.database.sqlite_path, cfg.database.enable_foreign_keys)
db.initialize_database()
obs = log_citation_observation(
    db=db,
    page_url=str(data["page_url"]),
    domain=str(data["domain"]),
    query_text=str(data["query_text"]),
    ai_platform=str(data["ai_platform"]),
    model_identifier=str(data["model_identifier"]),
    retrieved_in_search=int(data.get("retrieved_in_search", 0)),
    cited_in_answer=int(data.get("cited_in_answer", 0)),
    readiness_score_at_observation=(
        float(data["readiness_score_at_observation"])
        if data.get("readiness_score_at_observation") not in (None, "")
        else None
    ),
    run_number=int(data.get("run_number", 1)),
    notes=data.get("notes"),
)
print(json.dumps(asdict(obs)))
`,
        [payload],
      );
      res.json({observation: created});
    } catch (error) {
      res.status(400).json({
        error: error instanceof Error ? error.message : 'Invalid observation payload',
      });
    }
  });

  app.get('/api/project/overview', async (_req, res) => {
    try {
      const files = await Promise.all(
        ALLOWED_PROJECT_FILES.map(async (relPath) => {
          const fullPath = path.join(PROJECT_DIR, relPath);
          const stat = await fs.stat(fullPath);
          const content = await fs.readFile(fullPath, 'utf-8');
          return {path: relPath, bytes: stat.size, lines: content.split('\n').length};
        }),
      );
      res.json({files});
    } catch (error) {
      res.status(500).json({error: error instanceof Error ? error.message : 'Failed to list files'});
    }
  });

  app.get('/api/project/file', async (req, res) => {
    const requestedPath = typeof req.query.path === 'string' ? req.query.path : '';
    if (!ALLOWED_PROJECT_FILES.includes(requestedPath)) {
      res.status(400).json({error: 'Requested file path is not in the project manifest.'});
      return;
    }
    try {
      const fullPath = path.resolve(PROJECT_DIR, requestedPath);
      const content = await fs.readFile(fullPath, 'utf-8');
      res.json({path: requestedPath, content});
    } catch (error) {
      res.status(500).json({error: error instanceof Error ? error.message : 'Unable to read file'});
    }
  });

  app.post('/api/tests/run', async (_req, res) => {
    const startedAt = Date.now();
    try {
      const testResult = await execFileAsync(
        'python3',
        ['-m', 'unittest', 'discover', '-s', 'project/tests', '-v'],
        {cwd: ROOT_DIR, timeout: 30000},
      );
      const durationMs = Date.now() - startedAt;
      const combined = `${testResult.stdout}\n${testResult.stderr}`.trim();
      const match = combined.match(/Ran (\d+) tests? in ([\d.]+)s/);
      res.json({
        passed: true,
        testsRun: match ? Number(match[1]) : 0,
        totalDurationMs: durationMs,
        testOutput: combined,
      });
    } catch (error: unknown) {
      const durationMs = Date.now() - startedAt;
      const errObj = error as {stdout?: string; stderr?: string; message?: string};
      res.status(200).json({
        passed: false,
        testsRun: 0,
        totalDurationMs: durationMs,
        testOutput: `${errObj.stdout ?? ''}\n${errObj.stderr ?? ''}\n${errObj.message ?? ''}`.trim(),
      });
    }
  });

  if (process.env.NODE_ENV !== 'production') {
    const vite = await createViteServer({
      server: {middlewareMode: true},
      appType: 'spa',
    });
    app.use(vite.middlewares);
  } else {
    const distDir = path.resolve(ROOT_DIR, 'dist');
    app.use(express.static(distDir));
    app.get('*', (_req, res) => {
      res.sendFile(path.join(distDir, 'index.html'));
    });
  }

  const port = Number(process.env.PORT) || 3000;
  app.listen(port, '0.0.0.0', () => {
    console.log(`Server listening on http://0.0.0.0:${port}`);
  });
}

startServer();
