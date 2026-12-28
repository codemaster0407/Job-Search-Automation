/**
 * Job Tracker — Node backend.
 *
 * Data lives in tracker/data/*.json. The BrowserOS search agent (run from the
 * OpenCode session) is the consumer of the search queue and the producer of
 * jobs:
 *
 *   GET  /api/agent/queue          -> queued search requests
 *   POST /api/agent/results        -> {requestId, jobs:[{company, role, jobId, url,
 *                                      location, description, source}]} (deduped on import)
 *   POST /api/agent/search-done    -> {requestId, status, note}
 *
 * CV generation shells out to the Python pipeline (job_search/resume_creation_tool.py),
 * which imports main.py — the manual CV process is untouched.
 */
import express from "express";
import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, "..");
const DATA = path.join(__dirname, "data");
const TMP = path.join(DATA, "tmp");
for (const d of [DATA, TMP]) fs.mkdirSync(d, { recursive: true });

const PYTHON_BIN = process.env.PYTHON_BIN ||
  "/Applications/anaconda3/envs/job-search/bin/python";
const PORT = process.env.PORT || 5001;

// ---------------------------------------------------------------------------
// tiny JSON store
// ---------------------------------------------------------------------------
const read = (file, fallback) => {
  try { return JSON.parse(fs.readFileSync(path.join(DATA, file), "utf8")); }
  catch { return fallback; }
};
const write = (file, value) =>
  fs.writeFileSync(path.join(DATA, file), JSON.stringify(value, null, 2));

const jobs = () => read("jobs.json", []);
const saveJobs = (j) => write("jobs.json", j);
const searches = () => read("search-requests.json", []);
const saveSearches = (s) => write("search-requests.json", s);

// Companies live in the PYTHON pipeline's job_search/companies.json so the
// Node UI and the Python tracker share one source of truth.
const COMPANIES_FILE = path.join(ROOT, "job_search", "companies.json");
const readCompanies = () => {
  try { return JSON.parse(fs.readFileSync(COMPANIES_FILE, "utf8")); }
  catch { return []; }
};
const writeCompanies = (list) => {
  fs.mkdirSync(path.dirname(COMPANIES_FILE), { recursive: true });
  fs.writeFileSync(COMPANIES_FILE, JSON.stringify(list, null, 2));
};

const jobKey = (j) =>
  `${(j.company || "").toLowerCase()}|${j.jobId || (j.role || "").toLowerCase()}`;
const findJob = (list, id) => list.find((j) => j.id === id);

/**
 * Launch the browser agent for queued searches via the opencode CLI.
 * The spawned session shares this repo's config (browseros-neo MCP, .env) and
 * runs the loop: GET /api/agent/queue -> search LinkedIn -> POST results.
 * Disable with TRACKER_AUTO_AGENT=0.
 */
function launchAgent(requestId) {
  if (process.env.TRACKER_AUTO_AGENT === "0") return;
  const prompt = `You are the job-search agent for the local Job Tracker app. Work from the repo root.
1. GET http://127.0.0.1:5001/api/agent/queue (use curl via shell). For each queued search with id ${requestId || "(any)"}, POST /api/agent/search-start {"requestId": "<id>"}.
2. For each queued search: build LinkedIn search URLs like https://www.linkedin.com/jobs/search-results/?keywords=<keywords>&geoId=<geo>&f_TPR=<code> (24h=r86400, week=r604800, month=r2592000; geoId UK=90009650, IND=102713980, LONDON=101457467, BENGALURU=102713685, HYDERABAD=102713725, REMOTE=92000000) and f_E=<levels>. Use the browseros-neo MCP 'run' tool to open them in the user's browser (their logged-in session), read the listings, and open each promising posting to expand the full description. Skip anything clearly senior (Staff/Principal/Lead/Director or 5+ years). NEVER click Apply or Easy Apply.
3. Collect postings: company, role, jobId (from the URL when present), url, location, and the FULL description text (max ~12000 chars).
4. POST them to http://127.0.0.1:5001/api/agent/results as {"requestId":"<id>","jobs":[...]}, then POST /api/agent/search-done {"requestId":"<id>","status":"done","note":"<n> jobs"}.
5. If nothing suitable is found, still call search-done with status done and an explanatory note. If the browser is not connected (browseros-neo run fails), call search-done with status "failed" and the reason.
Do not modify any files other than reading repo docs for context. Work quietly; no questions to the user.`;
  const log = fs.openSync(path.join(DATA, `agent-${requestId || "adhoc"}.log`), "a");
  fs.writeSync(log, `\n=== agent launched ${new Date().toISOString()} ===\n`);
  const child = spawn("opencode", ["run", prompt], { cwd: ROOT, detached: true, stdio: ["ignore", log, log] });
  child.unref();
  console.log(`[agent] launched opencode run (pid ${child.pid}) for ${requestId || "queue"}`);
}

// ---------------------------------------------------------------------------
// app
// ---------------------------------------------------------------------------
const app = express();
app.use(express.json({ limit: "4mb" }));
app.use(express.static(path.join(__dirname, "public")));

// ---- pages / data ---------------------------------------------------------

app.get("/api/jobs", (_req, res) => res.json(jobs()));

app.patch("/api/jobs/:id", (req, res) => {
  const list = jobs();
  const job = findJob(list, req.params.id);
  if (!job) return res.status(404).json({ error: "job not found" });
  const allowed = ["status", "notes"];
  for (const k of allowed) if (k in req.body) job[k] = req.body[k];
  if (req.body.status === "applied") job.appliedAt = new Date().toISOString();
  saveJobs(list);
  res.json(job);
});

app.delete("/api/jobs/:id", (req, res) => {
  saveJobs(jobs().filter((j) => j.id !== req.params.id));
  res.json({ ok: true });
});

// ---- job search ------------------------------------------------------------

app.post("/api/search", (req, res) => {
  const { keywords, geo = "UK", levels = ["2", "3"], postedWithin = "24h" } = req.body;
  if (!keywords?.trim()) return res.status(400).json({ error: "keywords required" });
  const list = searches();
  const request = {
    id: crypto.randomUUID(),
    keywords: keywords.trim(),
    geo, levels, postedWithin,
    status: "queued",
    createdAt: new Date().toISOString(),
    resultCount: 0,
  };
  list.push(request);
  saveSearches(list);
  launchAgent(request.id);
  res.json(request);
});

app.get("/api/searches", (_req, res) =>
  res.json(searches().sort((a, b) => (b.createdAt || "").localeCompare(a.createdAt || ""))));

app.get("/api/agent/queue", (_req, res) =>
  res.json(searches().filter((s) => s.status === "queued" || s.status === "running")));

app.post("/api/agent/search-start", (req, res) => {
  const list = searches();
  const s = list.find((x) => x.id === req.body.requestId);
  if (!s) return res.status(404).json({ error: "unknown request" });
  s.status = "running";
  saveSearches(list);
  res.json(s);
});

// Manual (re)trigger if the auto-launch was disabled or the agent died
app.post("/api/search/:id/run", (req, res) => {
  const s = searches().find((x) => x.id === req.params.id);
  if (!s) return res.status(404).json({ error: "unknown request" });
  s.status = "queued";
  saveSearches(searches());
  launchAgent(s.id);
  res.json({ ok: true, launched: true });
});

app.post("/api/agent/results", (req, res) => {
  const list = jobs();
  const incoming = Array.isArray(req.body.jobs) ? req.body.jobs : [];
  const seen = new Set(list.map(jobKey));
  const added = [];
  for (const j of incoming) {
    const job = {
      id: crypto.randomUUID(),
      company: j.company || "Unknown",
      role: j.role || "Unknown role",
      jobId: j.jobId || "",
      url: j.url || "",
      location: j.location || "",
      description: j.description || "",
      source: j.source || "agent",
      searchDate: new Date().toISOString().slice(0, 10),
      status: "new",
      cvStatus: "",
      cvDir: "",
      error: "",
      notes: "",
    };
    if (seen.has(jobKey(job))) continue;
    seen.add(jobKey(job));
    list.push(job);
    added.push(job);
  }
  saveJobs(list);
  const searches_ = searches();
  const s = searches_.find((x) => x.id === req.body.requestId);
  if (s) s.resultCount = (s.resultCount || 0) + added.length;
  saveSearches(searches_);
  res.json({ added: added.length, total: list.length });
});

app.post("/api/agent/search-done", (req, res) => {
  const list = searches();
  const s = list.find((x) => x.id === req.body.requestId);
  if (s) {
    s.status = req.body.status || "done";
    s.note = req.body.note || "";
    s.finishedAt = new Date().toISOString();
    saveSearches(list);
  }
  res.json({ ok: true });
});

// ---- companies (shared with the Python pipeline's companies.json) ----------

app.get("/api/companies", (_req, res) => res.json(readCompanies()));

app.post("/api/companies", (req, res) => {
  const name = (req.body.company || "").trim();
  const careersUrl = (req.body.careersUrl || "").trim();
  const geo = (req.body.geo || "UK").trim().toUpperCase();
  if (!name) return res.status(400).json({ error: "company name required" });
  const list = readCompanies();
  if (list.some((c) => c.company.toLowerCase() === name.toLowerCase())) {
    return res.status(409).json({ error: `${name} is already in the list` });
  }
  if (careersUrl && !/^https?:\/\//.test(careersUrl)) {
    return res.status(400).json({ error: "career page URL must start with http(s)://" });
  }
  list.push({
    company: name,
    careers_url: careersUrl || null, // name-only -> agent picks its own search query
    ats: null,
    geo,
    enabled: true,
    last_checked: null,
  });
  writeCompanies(list);
  res.json(list);
});

app.patch("/api/companies/:name", (req, res) => {
  const list = readCompanies();
  const c = list.find((x) => x.company.toLowerCase() === req.params.name.toLowerCase());
  if (!c) return res.status(404).json({ error: "company not found" });
  if (typeof req.body.enabled === "boolean") c.enabled = req.body.enabled;
  writeCompanies(list);
  res.json(list);
});

app.delete("/api/companies/:name", (req, res) => {
  const list = readCompanies().filter(
    (x) => x.company.toLowerCase() !== req.params.name.toLowerCase());
  writeCompanies(list);
  res.json(list);
});

// ---- personal profile -------------------------------------------------------
// profile.json holds the structured candidate details the filter uses; the
// master CV text is written straight to master_data/master_cv_context.md so
// the CV pipeline (main.py / resume_creation_tool.py) always reads the latest.

const MASTER_CV_FILE = path.join(ROOT, "master_data", "master_cv_context.md");

const DEFAULT_PROFILE = {
  yearsExperience: 2,
  education: "",
  workExperience: "",
  techStack: [],
  roleKeywords: [],
  preferredLocations: [],
  updatedAt: null,
};

const readProfile = () => ({ ...DEFAULT_PROFILE, ...read("profile.json", {}) });

app.get("/api/profile", (_req, res) => {
  let masterCv = "";
  try { masterCv = fs.readFileSync(MASTER_CV_FILE, "utf8"); } catch { /* new file */ }
  res.json({ ...readProfile(), masterCv });
});

app.put("/api/profile", (req, res) => {
  const b = req.body || {};
  const toList = (v) =>
    Array.isArray(v) ? v : String(v || "").split(/[\n,;]+/).map(s => s.trim()).filter(Boolean);

  const profile = {
    yearsExperience: Math.max(0, Number(b.yearsExperience) || 0),
    education: String(b.education || "").trim(),
    workExperience: String(b.workExperience || "").trim(),
    techStack: toList(b.techStack),
    roleKeywords: toList(b.roleKeywords),
    preferredLocations: toList(b.preferredLocations),
    updatedAt: new Date().toISOString(),
  };
  write("profile.json", profile);

  if (typeof b.masterCv === "string" && b.masterCv.trim()) {
    fs.mkdirSync(path.dirname(MASTER_CV_FILE), { recursive: true });
    fs.writeFileSync(MASTER_CV_FILE, b.masterCv);
  }
  res.json({ ...profile, saved: true });
});

// ---- CV generation ---------------------------------------------------------

function runCreateCv(job, country) {
  const jdFile = path.join(TMP, `${job.id}.txt`);
  fs.writeFileSync(jdFile, job.description || "");
  return new Promise((resolve) => {
    const proc = spawn(PYTHON_BIN, [
      path.join(ROOT, "job_search", "resume_creation_tool.py"),
      "--jd-file", jdFile,
      "--country", country,
    ], { cwd: ROOT });
    let out = "";
    proc.stdout.on("data", (d) => (out += d));
    proc.stderr.on("data", (d) => (out += d));
    proc.on("close", (code) => {
      // the tool prints a JSON summary as its last output
      const match = out.match(/\{[\s\S]*"ok"[\s\S]*\}/);
      let result = { ok: code === 0, job_dir: null, error: `exit code ${code}` };
      if (match) {
        try { result = JSON.parse(match[0]); } catch { /* keep default */ }
      }
      resolve({ result, output: out.slice(-4000) });
    });
    proc.on("error", (err) => resolve({ result: { ok: false, error: err.message }, output: "" }));
  });
}

app.post("/api/jobs/:id/cv", (req, res) => {
  const list = jobs();
  const job = findJob(list, req.params.id);
  if (!job) return res.status(404).json({ error: "job not found" });
  if (job.cvStatus === "running") return res.json({ alreadyRunning: true });
  if (!job.description) {
    return res.status(400).json({
      error: "No job description stored for this posting — open the posting link and re-scrape it with the agent.",
    });
  }
  const country = req.body.country === "IND" ? "IND" : "UK";
  job.cvStatus = "running";
  job.error = "";
  saveJobs(list);

  runCreateCv(job, country).then(({ result, output }) => {
    const fresh = findJob(jobs(), job.id);
    if (!fresh) return;
    fresh.cvStatus = result.ok ? "done" : "failed";
    fresh.cvDir = result.job_dir || "";
    fresh.cvFile = result.cv_file || "";
    fresh.error = result.ok ? "" : `${result.error}\n${output}`;
    saveJobs(jobs());
  });

  res.json({ status: "running" });
});

// Reveal the CV folder in Finder
app.post("/api/jobs/:id/reveal", (req, res) => {
  const job = findJob(jobs(), req.params.id);
  if (!job?.cvDir || !fs.existsSync(job.cvDir)) {
    return res.status(400).json({ error: "no CV folder for this job yet" });
  }
  spawn("open", ["-R", job.cvDir]); // macOS Finder reveal
  res.json({ ok: true });
});

app.listen(PORT, () =>
  console.log(`Job Tracker ready → http://127.0.0.1:${PORT}`));
