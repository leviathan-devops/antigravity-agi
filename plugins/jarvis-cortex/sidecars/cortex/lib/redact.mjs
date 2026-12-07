import { execFile } from 'node:child_process';
import { promisify } from 'node:util';

const execFileAsync = promisify(execFile);

const SECRET_RULES = [
  { re: /Bearer\s+[A-Za-z0-9._~+/=-]{12,}/gi, label: 'Bearer [REDACTED]' },
  { re: /\bsk-[A-Za-z0-9_-]{12,}\b/g, label: 'sk-[REDACTED]' },
  { re: /\b(?:ghp|gho|glpat|xoxb|xoxp|AIza)[A-Za-z0-9_-]{12,}\b/g, label: '[REDACTED_TOKEN]' },
  {
    re: /\b(api[_-]?key|token|password|passwd|secret|authorization|x-tdai-user-key)\b(\s*[:=]\s*)(['"]?)([^\s'"\n]{8,})\3/gi,
    replace: '$1$2[REDACTED]',
  },
  {
    re: /-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----/g,
    label: '[REDACTED_PRIVATE_KEY]',
  },
  {
    re: /-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----/g,
    label: '[REDACTED_PRIVATE_KEY_HEADER]',
  },
];

export function redactString(input) {
  if (typeof input !== 'string' || !input) return input;
  let out = input;
  for (const rule of SECRET_RULES) {
    if (rule.replace) {
      out = out.replace(rule.re, rule.replace);
    } else {
      out = out.replace(rule.re, rule.label);
    }
  }
  return out;
}

export function redactValue(val) {
  if (typeof val === 'string') return redactString(val);
  if (Array.isArray(val)) return val.map(redactValue);
  if (val && typeof val === 'object') {
    const out = {};
    for (const [k, v] of Object.entries(val)) {
      out[k] = redactValue(v);
    }
    return out;
  }
  return val;
}

export function containsSecret(text) {
  if (typeof text !== 'string' || !text) return false;
  for (const rule of SECRET_RULES) {
    rule.re.lastIndex = 0;
    if (rule.re.test(text)) {
      rule.re.lastIndex = 0;
      return true;
    }
    rule.re.lastIndex = 0;
  }
  return false;
}

export async function sqliteJson(dbPath, sql) {
  const { stdout } = await execFileAsync(
    'sqlite3',
    ['-readonly', '-json', dbPath, sql],
    { maxBuffer: 16 * 1024 * 1024, timeout: 8000 }
  );
  const trimmed = (stdout || '').trim();
  if (!trimmed) return [];
  return JSON.parse(trimmed);
}

export function sqlQuote(val) {
  return `'${String(val).replace(/'/g, "''")}'`;
}
