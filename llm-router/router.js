#!/usr/bin/env node
// router.js — task-type → Claude model router.
//
// A small, dependency-free router that maps a *task type* to the cheapest Claude
// model that can do the job well, shells out to the Claude Code CLI, and returns
// a normalized result. Built for a solo-operator LLM stack where the right default
// is "use the smallest model that holds quality, fall back on quota, never queue."
//
// Design notes:
//   - An earlier version routed light tasks to a local 8B model (Ollama). That branch
//     was removed: at low/medium volume, Haiku covers everything the 8B model did at
//     better quality with zero infra and predictable cost. The lesson kept here is the
//     interesting part — *quality-as-policy beats premature cost optimization*.
//   - Routing is plain data (the ROUTING table). Changing behavior is a one-line edit,
//     not an API change. This is the whole point of the pattern.
//
// Modes:
//   1. Library:  const { route } = require('./router');
//   2. CLI:      node router.js --task=classify --prompt="..."
//                node router.js --task=summarize --stdin
//
// Output shape: {model, response, source, latency_ms, cost_usd, task_type}.
//
// Tiers:
//   haiku  — light classification / extraction / short drafts (cheapest)
//   sonnet — default; reasoning, multi-tool, voice-sensitive drafting
//   opus   — heavy creative work; rarely auto-selected
//
// On 429/quota: retries once with the fallback model. No queue, no backoff storm.

'use strict';

const { spawn } = require('child_process');
const fs = require('fs');

// `claude` is expected on PATH. Override with CLAUDE_BIN for a pinned install.
const CLAUDE_BIN = process.env.CLAUDE_BIN || 'claude';
// Where the CLI runs. Defaults to the current working directory.
const WORKDIR = process.env.WORKDIR || process.cwd();

// Task → model. Edit here, no code changes needed elsewhere.
const ROUTING = {
  classify: 'haiku',
  tag: 'haiku',
  summarize: 'haiku',
  extract: 'haiku',
  'draft-short': 'haiku',

  reasoning: 'sonnet',
  'multi-tool': 'sonnet',
  orchestrate: 'sonnet',
  'draft-email-cold': 'sonnet',
  'draft-email-warm': 'sonnet',
  'follow-up': 'sonnet',

  default: 'sonnet',
};

// When the primary model 429s, fall to this. Haiku is the most available tier even
// when higher tiers are throttled, so it makes a safe floor.
const FALLBACK = 'haiku';

function runClaude(prompt, system, model) {
  return new Promise((resolve, reject) => {
    const start = Date.now();
    const args = ['-p', prompt, '--model', model, '--fallback-model', FALLBACK, '--output-format', 'json'];
    if (system) args.unshift('--append-system-prompt', system);
    const proc = spawn(CLAUDE_BIN, args, {
      stdio: ['ignore', 'pipe', 'pipe'],
      cwd: WORKDIR,
      env: { ...process.env, PATH: process.env.PATH },
    });
    let out = '';
    let err = '';
    proc.stdout.on('data', (c) => out += c.toString('utf8'));
    proc.stderr.on('data', (c) => err += c.toString('utf8'));
    proc.on('error', (e) => reject(e));
    proc.on('close', (code) => {
      if (code !== 0) {
        const e = new Error(`claude exit ${code}: ${err.slice(0, 300)}`);
        if (/429|quota|rate.?limit|exceeded/i.test(err)) e.code = 429;
        return reject(e);
      }
      try {
        const parsed = JSON.parse(out);
        resolve({
          response: parsed.result || parsed.content || out,
          latency_ms: Date.now() - start,
          model: parsed.model || model,
          cost_usd: parsed.total_cost_usd,
        });
      } catch (e) {
        resolve({
          response: out.trim(),
          latency_ms: Date.now() - start,
          model,
        });
      }
    });
  });
}

async function route(req) {
  const { task_type, prompt, system } = req;
  if (!prompt || typeof prompt !== 'string') {
    throw new Error('route() requires non-empty prompt string');
  }
  const model = ROUTING[task_type] || ROUTING.default;
  const r = await runClaude(prompt, system, model);
  return { ...r, source: 'claude', task_type };
}

function parseCli() {
  const args = {};
  for (let i = 2; i < process.argv.length; i++) {
    const a = process.argv[i];
    if (a.startsWith('--')) {
      const eq = a.indexOf('=');
      if (eq >= 0) args[a.slice(2, eq)] = a.slice(eq + 1);
      else args[a.slice(2)] = process.argv[++i] ?? 'true';
    }
  }
  return args;
}

async function main() {
  const args = parseCli();
  if (!args.task) {
    console.error('Usage: node router.js --task=<task_type> --prompt="..." [--system="..."] [--stdin]');
    console.error(`Known task types: ${Object.keys(ROUTING).filter(k => k !== 'default').join(', ')}`);
    process.exit(2);
  }
  let prompt = args.prompt || '';
  if (args.stdin === 'true' || args.stdin === true) {
    prompt = fs.readFileSync(0, 'utf8');
  }
  if (!prompt) {
    console.error('Need --prompt or --stdin');
    process.exit(2);
  }
  try {
    const result = await route({
      task_type: args.task,
      prompt,
      system: args.system,
    });
    if (args.json === 'true' || args.json === true) {
      console.log(JSON.stringify(result, null, 2));
    } else {
      console.log(result.response);
      console.error(`[meta] model=${result.model} latency=${result.latency_ms}ms cost=${result.cost_usd ?? 'n/a'}`);
    }
    process.exit(0);
  } catch (e) {
    console.error('router error:', e.message);
    process.exit(1);
  }
}

if (require.main === module) {
  main();
}

module.exports = { route, ROUTING, runClaude };
