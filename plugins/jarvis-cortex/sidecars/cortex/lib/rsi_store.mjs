import { existsSync, readFileSync, readdirSync, statSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';
import { redactValue } from './redact.mjs';

function _loadAgiCfg() {
  try {
    const p = join(homedir(), '.antigravity-agi', 'config.json');
    if (existsSync(p)) return JSON.parse(readFileSync(p, 'utf-8'));
  } catch {}
  return {};
}
const _DATA_ROOT = process.env.AGY_DATA_ROOT || _loadAgiCfg().data_root || join(homedir(), '.antigravity-agi', 'data');
const RSI_DIR = join(_DATA_ROOT, 'rsi-circuit');
const PROFILE_PATH = join(_DATA_ROOT, 'docs', 'OPERATOR_COGNITIVE_PROFILE_V1.md');
const DOCS_DIR = join(_DATA_ROOT, 'docs');
const REPORTS_DIR = join(_DATA_ROOT, 'reports');

function listMarkdownDir(dir) {
  if (!existsSync(dir)) return [];
  return readdirSync(dir)
    .filter((f) => f.endsWith('.md') || f.endsWith('.json') || f.endsWith('.jsonl'))
    .sort()
    .map((f) => {
      const p = join(dir, f);
      let size = 0;
      let mtime = 0;
      try {
        const s = statSync(p);
        size = s.size;
        mtime = s.mtimeMs;
      } catch {
        // ignore
      }
      return { name: f, path: p, size, mtime };
    });
}

export function getRsiAndProfile() {
  const rsiExists = existsSync(RSI_DIR);
  const receipts = rsiExists
    ? readdirSync(RSI_DIR)
        .sort()
        .reverse()
        .slice(0, 40)
        .map((f) => {
          const p = join(RSI_DIR, f);
          let preview = '';
          try {
            preview = readFileSync(p, 'utf8').slice(0, 2400);
          } catch {
            preview = '';
          }
          return { file: f, path: p, preview };
        })
    : [];

  const profileExists = existsSync(PROFILE_PATH);
  let profileMarkdown = '';
  if (profileExists) {
    try {
      profileMarkdown = readFileSync(PROFILE_PATH, 'utf8').slice(0, 12000);
    } catch {
      profileMarkdown = '';
    }
  }

  return redactValue({
    ok: true,
    rsi: {
      dir: RSI_DIR,
      present: rsiExists,
      receiptsCount: receipts.length,
      receipts,
    },
    profile: {
      path: PROFILE_PATH,
      present: profileExists,
      markdown: profileMarkdown,
    },
    docs: listMarkdownDir(DOCS_DIR),
    reports: listMarkdownDir(REPORTS_DIR),
  });
}
