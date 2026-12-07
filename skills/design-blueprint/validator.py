#!/usr/bin/env python3
"""design-blueprint VALIDATOR v3.0 — CAD Schematic-First Gate (/design-blueprint + /show-me).
import os

Usage:   python3 validator.py <blueprint.md>
         python3 validator.py --selftest
Exit:    0 = PASS   1 = FAIL (each rejection named, with offending line/metric)

v3.0 (2026-11-30) fuses /design-blueprint with /show-me (ascii-diagrams,
ascii-graph, ascii-visualize, ascii-simulator):
  - Hard floor >= 60% ASCII schematics (target 70% schematics / <= 30% syntax)
  - >= 8 schematic blocks with >= 6 active-topology blocks (edges E >= 1)
  - Every major architectural section (§0, §1, §3, §4..§8, §14) has a schematic
  - Strict <= 76 columns on every schematic line (zero monospace wrap)
  - Unicode box-drawing only (no +---+ / --> plain-ASCII boxes)
  - Zero prose walls (<= 4 consecutive prose lines outside # SUMMARY, <= 12% prose)
  - Lean surgical typed schemas (>= 3 blocks, <= 20% raw code lines total)
  - Retains every v2.0 substance, pollution, contract, derivation, and exit gate.
"""
import re, sys, os

BOX_CHAR_RE = re.compile(r'[┌┐└┘├┤┬┴┼─│═║╔╗╚╝╠╣╦╩╬▼▲►◄→←]')
EDGE_RE = re.compile(r'[▼▲►◄→←├┤┬┴┼]|──►|──|├─|└─')
PLAIN_BOX_RE = re.compile(r'(?:\+[-=]{3,}\+|-->|<--)')
SCHEMATIC_LANGS = {'', 'ascii', 'text', 'diagram', 'box'}
CODE_LANGS = {'jsonc', 'json', 'ts', 'typescript', 'js', 'sql', 'bash', 'sh', 'yaml', 'yml', 'py', 'python'}

class Rej:
    def __init__(self): self.items = []
    def add(self, code, ln, text): self.items.append((code, ln, text.strip()[:120]))
    def fail(self): return bool(self.items)

# ── 1. POLLUTION — conversation context has no place in a blueprint ──────────
# Allowed ONLY inside a REVISION TABLE row (M6 sanctioned provenance).
POLLUTION = [
    (r'\bcontext-wave\b', 'POLLUTE_CONTEXT_WAVE'),
    (r'\bscout\b', 'POLLUTE_SCOUT'),
    (r'\b napkins?\b', 'POLLUTE_NAPKIN'),
    (r'\bDiscord\b', 'POLLUTE_DISCORD'),
    (r'\bthe operator (said|ruled|ordered|asked|told)\b', 'POLLUTE_OPERATOR_SPEECH'),
    (r'\bthis session\b', 'POLLUTE_SESSION'),
    (r'\bas I (read|measured|found|wrote|patched)\b', 'POLLUTE_FIRST_PERSON'),
    (r'\bwe (read|measured|found|wrote|patched|had)\b', 'POLLUTE_FIRST_PERSON'),
    (r'\bmy (earlier|previous|original) ', 'POLLUTE_FIRST_PERSON'),
    (r'\bsupersedes v\d', 'POLLUTE_SUPERSEDES_CLAIM'),
    (r'\bcorrected constraint\b', 'POLLUTE_CORRECTION_NOTE'),
    (r'\bhonestly (lost|named|unequal)\b', 'POLLUTE_HONESTLY'),
    (r'\bstated, not hidden\b', 'POLLUTE_HONESTLY'),
    (r'\binherited \(context-wave', 'POLLUTE_PROVENANCE_STATE'),
    (r'\bproduct state inherited\b', 'POLLUTE_PROVENANCE_STATE'),
    (r'\bthe operator[^.|]{0,40}(2026-11-\d\d)', 'POLLUTE_DATED_RULING'),
]

def in_revision_table(lines, i):
    if not lines[i].lstrip().startswith('|'): return False
    j = i
    while j >= 0 and lines[j].lstrip().startswith('|'): j -= 1
    while j >= 0:
        if lines[j].startswith('#'): return 'REVISION' in lines[j].upper()
        if lines[j].strip(): return False
        j -= 1
    return False

def analyze_cad_layout(lines):
    """Classify every line into schematic, code, table, prose, heading, or blank,
    and collect per-block width, edge-topology, and consecutive prose-run metrics."""
    in_fence = False
    fence_lang = ''
    fence_start = 0
    fence_buf = []
    schematic_blocks = []  # (start_ln, lines, has_edges, max_w, has_plain_box)
    code_blocks = []       # (lang, start_ln, lines)

    schematic_lines = 0
    code_lines = 0
    table_lines = 0
    prose_lines_non_summary = 0
    prose_lines_summary = 0
    max_prose_run = 0
    max_prose_run_ln = 0
    cur_prose_run = 0
    in_summary = False

    for idx, raw in enumerate(lines, 1):
        s = raw.strip()
        if s.startswith('```'):
            if not in_fence:
                in_fence = True
                fence_lang = s[3:].strip().lower()
                fence_start = idx
                fence_buf = []
            else:
                blk_text = '\n'.join(fence_buf)
                nonempty = [x for x in fence_buf if x.strip()]
                if fence_lang in SCHEMATIC_LANGS and BOX_CHAR_RE.search(blk_text):
                    max_w = max((len(x.rstrip()) for x in fence_buf), default=0)
                    has_edges = bool(EDGE_RE.search(blk_text))
                    has_plain = any(PLAIN_BOX_RE.search(x) for x in fence_buf)
                    schematic_blocks.append((fence_start, fence_buf, has_edges, max_w, has_plain))
                    schematic_lines += len(nonempty)
                elif fence_lang in CODE_LANGS:
                    code_blocks.append((fence_lang, fence_start, fence_buf))
                    code_lines += len(nonempty)
                else:
                    # Unlabeled non-box block counts as non-schematic code/text
                    code_lines += len(nonempty)
                in_fence = False
            cur_prose_run = 0
            continue

        if in_fence:
            fence_buf.append(raw)
            continue

        if re.match(r'^#{1,2}\s+SUMMARY\b', raw, re.I):
            in_summary = True
            cur_prose_run = 0
            continue
        elif raw.startswith('#'):
            in_summary = False
            cur_prose_run = 0
            continue

        if not s or s == '---':
            cur_prose_run = 0
            continue

        if raw.lstrip().startswith('|'):
            # Count real content table rows (skip pure separator lines |---|---|)
            if not re.match(r'^\|[\s:|-]+\|?\s*$', s):
                table_lines += 1
            cur_prose_run = 0
            continue

        if in_summary:
            prose_lines_summary += 1
            cur_prose_run = 0
        else:
            prose_lines_non_summary += 1
            cur_prose_run += 1
            if cur_prose_run > max_prose_run:
                max_prose_run = cur_prose_run
                max_prose_run_ln = idx

    prose_all = prose_lines_non_summary + prose_lines_summary
    body_lines = max(1, schematic_lines + code_lines + table_lines + prose_all)
    return {
        'schematic_blocks': schematic_blocks,
        'code_blocks': code_blocks,
        'schematic_lines': schematic_lines,
        'code_lines': code_lines,
        'table_lines': table_lines,
        'prose_non_summary': prose_lines_non_summary,
        'prose_all': prose_all,
        'body_lines': body_lines,
        'schematic_ratio': schematic_lines / body_lines,
        'prose_ratio': prose_lines_non_summary / body_lines,
        'code_ratio': code_lines / body_lines,
        'max_prose_run': max_prose_run,
        'max_prose_run_ln': max_prose_run_ln,
        'max_schematic_w': max((b[3] for b in schematic_blocks), default=0),
    }

def check_section_schematics(text, r):
    """Ensure every major architectural section (§0, §1, §3, §4..§8, §14) that is
    present carries at least one fenced Unicode box-drawing schematic."""
    sec_re = re.compile(r'(?m)^(#{1,2})\s+(.*)$')
    matches = list(sec_re.finditer(text))
    required_tags = [
        (r'§\s*0\b', '§0'),
        (r'§\s*1\b', '§1'),
        (r'§\s*3\b', '§3'),
        (r'§\s*4\b', '§4'),
        (r'§\s*5\b', '§5'),
        (r'§\s*6\b', '§6'),
        (r'§\s*7\b', '§7'),
        (r'§\s*8\b', '§8'),
        (r'§\s*14\b', '§14'),
    ]
    for idx, m in enumerate(matches):
        title = m.group(2)
        level = len(m.group(1))
        end = len(text)
        for nxt in matches[idx + 1:]:
            if len(nxt.group(1)) <= level:
                end = nxt.start()
                break
        body = text[m.end():end]
        for pat, tag in required_tags:
            if re.search(pat, title):
                # Look for at least one schematic fence inside this section
                fences = re.findall(r'(?ms)```(\w*)\n(.*?)```', body)
                has_diag = any(
                    (lang.lower() in SCHEMATIC_LANGS) and BOX_CHAR_RE.search(blk)
                    for lang, blk in fences
                )
                if not has_diag:
                    ln = text[:m.start()].count('\n') + 1
                    r.add('PLANE_MISSING_SCHEMATIC', ln,
                          f'{tag} ({title[:48]}) has NO ASCII box-drawing schematic')
                break

def selftest() -> int:
    """Release gate: every negative fixture MUST reject, every positive MUST pass."""
    import pathlib
    fx = pathlib.Path(__file__).parent / 'fixtures'
    negs = sorted(fx.glob('neg-*.md')); poss = sorted(fx.glob('pos-*.md'))
    if not negs or not poss:
        print('SELFTEST_FAIL: fixtures missing (need >=1 neg-*.md and >=1 pos-*.md)'); return 1
    bad = 0
    for f in negs:
        rc = _run(f.read_text(encoding='utf-8'))
        if rc == 0: print(f'SELFTEST_FAIL: negative {f.name} PASSED (must reject)'); bad += 1
        else: print(f'selftest ok: {f.name} rejected')
    for f in poss:
        rc = _run(f.read_text(encoding='utf-8'))
        if rc != 0: print(f'SELFTEST_FAIL: positive {f.name} REJECTED (must pass)'); bad += 1
        else: print(f'selftest ok: {f.name} passed')
    print('SELFTEST_PASS' if not bad else f'SELFTEST_FAIL: {bad} fixture(s) wrong')
    return 1 if bad else 0

def _run(text: str) -> int:
    import tempfile
    p = tempfile.NamedTemporaryFile('w', suffix='.md', delete=False, encoding='utf-8')
    p.write(text); p.close()
    old_argv = sys.argv
    try:
        sys.argv = ['validator.py', p.name]
        return main()
    finally:
        sys.argv = old_argv
        os.unlink(p.name)

def main():
    if len(sys.argv) != 2:
        print("usage: validator.py <blueprint.md>"); return 2
    path = sys.argv[1]
    if not os.path.isfile(path):
        print(f"REJECT VALIDATOR_INPUT_MISSING: {path} does not exist"); return 1
    text = open(path, encoding='utf-8').read()
    lines = text.splitlines()
    r = Rej()

    # ── 1. POLLUTION SCAN ────────────────────────────────────────────────────
    for i, l in enumerate(lines):
        if in_revision_table(lines, i): continue
        if l.lstrip().startswith('#'): continue
        for pat, code in POLLUTION:
            if re.search(pat, l, re.I):
                r.add(code, i+1, l); break

    # ── 2. STRUCTURE — the skill's output shape is mandatory ─────────────────
    heads = [l for l in lines if re.match(r'^#{1,2} ', l)]
    def has(sec): return any(re.search(sec, h, re.I) for h in heads)
    if not has(r'§\s*0|THE CONSTRAINT'): r.add('MISSING_S0_CONSTRAINT', 0, 'no §0 constraint section')
    if not has(r'§\s*1|THE STACK'): r.add('MISSING_S1_STACK', 0, 'no §1 stack section')
    if not has(r'§\s*2|MACRO ARCH'): r.add('MISSING_S2_MACRO', 0, 'no §2 macro architecture')
    if not has(r'§\s*3|PROCESS IT PRESERVES'): r.add('MISSING_S3_PROCESS', 0, 'no §3 process section')
    if not has(r'§\s*(9|II)|DELIVERY'): r.add('MISSING_S9_DELIVERY', 0, 'no §9 delivery section')
    if not has(r'§\s*11|ANTI-?PATTERN'): r.add('MISSING_S11_ANTI', 0, 'no §11 anti-pattern section')
    if not has(r'§\s*12|BUILD SEQUENCE'): r.add('MISSING_S12_BUILD', 0, 'no §12 build sequence')
    if not has(r'§\s*13|INHERITS'): r.add('MISSING_S13_INHERITS', 0, 'no §13 inherits section')
    if not has(r'§\s*14|FILE LAYOUT'): r.add('MISSING_S14_LAYOUT', 0, 'no §14 file layout')
    if not has(r'§\s*15|RISK'): r.add('MISSING_S15_RISK', 0, 'no §15 risk register')
    if not has(r'^#\s*SUMMARY|SUMMARY —'): r.add('MISSING_SUMMARY', 0, 'no one-paragraph summary')

    if not re.search(r'(?m)^```\s*$', text) or '┌' not in text:
        r.add('CONSTRAINT_NOT_BOXED', 0, 'the hard constraint is not in an ASCII box')

    stack = re.search(r'(?ms)^#{1,2}[^#]*?(#{1,2} [^#]*STACK.*?)```(.*?)```', text)
    if not stack or not re.search(r'L[0-4]', stack.group(0)):
        r.add('STACK_NOT_PLANED', 0, 'no L0..L4 plane diagram in the stack section')

    # ── 3. TYPED CONTRACTS (M4): component tables with failure modes ─────────
    tbl_rows = [l for l in lines if l.lstrip().startswith('|') and '---' not in l]
    hdr = [l for l in tbl_rows if re.search(r'consumes', l, re.I) and re.search(r'produces', l, re.I)]
    if not hdr: r.add('NO_TYPED_CONTRACT_TABLE', 0, 'no table with consumes/produces columns')
    else:
        for h in hdr:
            if not re.search(r'invariant|failure|on failure', h, re.I):
                r.add('CONTRACT_TABLE_NO_FAILURE_COL', lines.index(h)+1, h)

    # ── 4. EXACTNESS — typed schemas, failure tokens, verbatim artifacts ─────
    fences = re.findall(r'(?ms)```(\w*)\n(.*?)```', text)
    code_ok = any(f[0] in ('jsonc','json','ts','sql','bash','sh','yaml') and len(f[1].splitlines()) >= 4 for f in fences)
    if not code_ok: r.add('NO_EXACT_SCHEMA_OR_CODE', 0, 'no typed schema/code block >= 4 lines (jsonc/ts/sql/etc)')

    tokens = set(re.findall(r'\b[A-Z][A-Z0-9]+(?:_[A-Z0-9]+){1,}\b', text))
    if len(tokens) < 8:
        r.add('FAILURE_SURFACE_THIN', 0, f'only {len(tokens)} named failure tokens (need >= 8)')

    if not (re.search(r'(?i)instructions\s*\|', text) or re.search(r'(?i)criteria\s*\|', text)
            or re.search(r'(?i)"(schema|ledger|verdict|row)"\s*:', text)
            or re.search(r'(?i)interface\s+\w+\s*\{', text)):
        r.add('NO_VERBATIM_ARTIFACT', 0, 'no verbatim question table / artifact schema / typed interface')

    deriv = (re.search(r'(?i)(derived|sweep|calibrat|threshold).{0,140}(never (picked|chosen|re-?picked|copied)|decided BEFORE|from (the )?(sweep|data|label|calibration))', text)
             or re.search(r'(?i)\|\s*derivation\s*\|', text)
             or re.search(r'(?im)^#+.*where each is derived', text))
    if not deriv:
        r.add('THRESHOLDS_UNDERIVED', 0, 'no threshold-derivation statement or table')

    # ── 5. ANTI-PATTERNS with mechanical detectors (§11 mandatory) ───────────
    m11 = re.search(r'(?ms)^#{1,2}[^#]*ANTI-?PATTERN.*?(?=\n# |\Z)', text)
    if m11:
        sec = m11.group(0)
        det = re.findall(r'(?im)^\|.*\|.*(grep|assert|exit|lint|fail|void|must be 0|== 0|count|probe|mutation)', sec)
        if len(det) < 3:
            r.add('DETECTORS_NOT_MECHANICAL', 0, f'§11 has {len(det)} mechanical detectors (need >= 3)')

    # ── 6. BUILD SEQUENCE: exits that can FAIL (no time estimates) ───────────
    m12 = re.search(r'(?ms)^#{1,2}[^#]*BUILD SEQUENCE.*?(?=\n# |\Z)', text)
    if m12:
        sec = m12.group(0)
        if not re.search(r'(?i)EXIT|exit criterion|failable|FAIL', sec):
            r.add('PHASES_NO_FAILABLE_EXIT', 0, '§12 phases have no exit criteria that can fail')
        if re.search(r'(?i)\b(hours?|days?|weeks?)\b\s*(to|of work)?\s*[:|]', sec) and not re.search(r'(?i)EXIT', sec):
            r.add('PHASES_TIME_ESTIMATES', 0, '§12 uses time estimates instead of exit criteria')

    # ── 7. RISK REGISTER ranked with mitigations (M7) ────────────────────────
    m15 = re.search(r'(?ms)^#{1,2}[^#]*RISK.*?(?=\n# |\Z)', text)
    if m15:
        sec = m15.group(0)
        if not re.search(r'(?i)CRIT|HIGH|MED|LOW|\bsev', sec):
            r.add('RISKS_UNRANKED', 0, '§15 risks carry no severity')
        if len([l for l in sec.splitlines() if l.startswith('|') and '---' not in l]) < 4:
            r.add('RISKS_THIN', 0, 'risk register has fewer than 4 rows')

    # ── 8. DELIVERY: the impossible option must be named (M9) ────────────────
    if not re.search(r'(?i)(✗|impossible|never be built|named impossible)', text):
        r.add('IMPOSSIBLE_NOT_NAMED', 0, 'the delivery section does not name the impossible option')

    # ── 9. REGISTER HARDENING (v2.0) ─────────────────────────────────────────
    n = len(lines)
    rhet = [l for l in lines if re.search(r"(?i)think of it as|in other words|the idea is|note that|why this matters|the lesson|put simply|to be clear|the takeaway|as mentioned", l)]
    if rhet:
        r.add('RHETORIC_BAN', lines.index(rhet[0])+1, f'lecture phrasing ({len(rhet)} lines), first: {rhet[0].strip()[:80]}')
    sm = re.search(r'(?ms)^#\s*SUMMARY\s*\n+(.+?)(?=\n#|\Z)', text)
    if sm:
        words = len(sm.group(1).split())
        paras = [p for p in sm.group(1).split('\n\n') if p.strip()]
        if not (60 <= words <= 220) or len(paras) > 1:
            r.add('SUMMARY_SHAPE', 0, f'summary is {words} words in {len(paras)} paragraph(s) — one paragraph, 60-220 words')
    typed = [f for f in fences if f[0] in ('jsonc','json','ts','sql','bash','sh','yaml') and len(f[1].splitlines()) >= 4]
    if len(typed) < 3:
        r.add('SCHEMA_FLOOR', 0, f'{len(typed)} typed schema/code blocks (need >= 3)')
    s3 = re.search(r'(?ms)^#{1,2}\s*§3.*?(?=^#{1,2}\s*§4)', text)
    if s3 and not re.search(r'[▼►→]|──►', s3.group(0)):
        r.add('WIRING_DIAGRAM', 0, '§3 process path has no flow arrows')
    bad_cells = [l for l in lines if l.lstrip().startswith('|') and re.search(r'\|\s*(—|–|-|n/a|TBD)\s*\|?\s*$', l)]
    if len(bad_cells) > 3:
        r.add('EMPTY_FAILURE_CELLS', 0, f'{len(bad_cells)} table rows with placeholder failure cells')

    # ── 10. SUBSTANCE CHECKS (v2.0) ──────────────────────────────────────────
    box = re.search(r'(?ms)^```\s*\n(┌.*?┘)[\s]*?```', text)
    box_text = box.group(1) if box else ""
    if box and not re.search(r'(?i)EXECUTES ON|RUNS ON|IS REACHABLE|LIVES ON|ONLY FROM|CARRIES', box_text):
        r.add('CONSTRAINT_NOT_PHYSICS', 0, '§0 constraint box states no execution/physical fact')
    if box and re.search(r'(?i)\b(agent|attacker|adversary|committer)\b.{0,60}\b(can|could|may)\b|(?<!non-)(?<!NON-)\b(?:editable|deletable|skippable|bypassable)\b|tamper', box_text):
        r.add('CONSTRAINT_IS_NARRATIVE', 0, '§0 constraint box describes actor capabilities, not substrate physics')
    nar = [l for l in lines
           if re.search(r'(?i)was rejected|derailment|went off the rails|the operator (caught|rejected|was angry)|last run|previous run|the failure that|why this failed|we discovered', l)
           and not l.lstrip().startswith('|') and '§11' not in l]
    if nar:
        r.add('NARRATIVE_REGISTER', lines.index(nar[0])+1, f'{len(nar)} narrative line(s) outside tables/§11')
    layout = re.search(r'(?ms)^#{1,2} .*FILE LAYOUT.*?```(.*?)```', text)
    if layout:
        files = set(re.findall(r'[\w./-]+\.(?:ts|py|sh|yml|yaml|json|tmpl|md)', layout.group(1)))
        stems = {f: f.rsplit('/',1)[-1].rsplit('.',1)[0] for f in files}
        dead = [f for f in files if not re.search(r'(?<![\w-])' + re.escape(stems[f]) + r'(?![\w-])', text)]
        if len(dead) > max(2, len(files)//4):
            r.add('OBJECT_UNWIRED', 0, f'{len(dead)} layout files unreferenced: {", ".join(sorted(dead)[:5])}')
    head = '\n'.join(lines[:12])
    if not re.search(r'(?i)^\s*\*\*Object|^Object[:.]|^Object:', head, re.M) or not re.search(r'(?i)manufacture', head):
        r.add('OBJECT_UNDECLARED', 0, 'missing Object/Manufacture declaration in lines 1..12')
    if n < 400: r.add('TOO_THIN', 0, f'{n} lines (< 400 hard floor)')

    # ── 11. CAD SCHEMATIC-FIRST GATES (v3.0 — /show-me 70/30 fusion) ─────────
    cad = analyze_cad_layout(lines)
    edge_blocks = sum(1 for b in cad['schematic_blocks'] if b[2])
    if cad['schematic_ratio'] < 0.60:
        r.add('SCHEMATIC_RATIO_LOW', 0,
              f"schematics={cad['schematic_ratio']*100:.1f}% (syntax={(1-cad['schematic_ratio'])*100:.1f}%) — v3.0 floor >= 60% schematics (target 70%/30%)")
    if len(cad['schematic_blocks']) < 8 or edge_blocks < 6:
        r.add('SCHEMATIC_BLOCKS_THIN', 0,
              f"{len(cad['schematic_blocks'])} schematic blocks ({edge_blocks} with active edges) — need >= 8 blocks and >= 6 with edges E>=1")
    check_section_schematics(text, r)
    for start_ln, buf, _edges, max_w, has_plain in cad['schematic_blocks']:
        if max_w > 76:
            bad_off = next((j for j, x in enumerate(buf, 1) if len(x.rstrip()) > 76), 1)
            r.add('DIAGRAM_WIDTH_OVERFLOW', start_ln + bad_off,
                  f'schematic line width {max_w} > 76 cols (violates /show-me 76-col monospace law)')
            break
    for start_ln, buf, _edges, _max_w, has_plain in cad['schematic_blocks']:
        if has_plain:
            r.add('PLAIN_ASCII_BOX_BANNED', start_ln,
                  'plain ASCII +---+/--> box in schematic; use Unicode ┌─┐│└┘├┤┬┴┼▼►')
            break
    if cad['max_prose_run'] > 4:
        r.add('PROSE_WALL_DETECTED', cad['max_prose_run_ln'],
              f"{cad['max_prose_run']} consecutive prose lines outside # SUMMARY (max 4)")
    if cad['prose_ratio'] > 0.12:
        r.add('PROSE_RATIO_EXCEEDED', 0,
              f"plain prose={cad['prose_ratio']*100:.1f}% of body lines outside # SUMMARY (max 12%)")
    if cad['code_ratio'] > 0.20:
        r.add('CODE_DUMP_BLOATED', 0,
              f"raw code/schema blocks={cad['code_ratio']*100:.1f}% of body lines (max 20% — keep schemas surgical)")

    # ── VERDICT ──────────────────────────────────────────────────────────────
    summary_stats = (f"{n} lines, schematics={cad['schematic_ratio']*100:.1f}%, "
                     f"syntax={(1-cad['schematic_ratio'])*100:.1f}%, "
                     f"blocks={len(cad['schematic_blocks'])}[edges={edge_blocks}], "
                     f"max_w={cad['max_schematic_w']}/76, tokens={len(tokens)}, contracts={len(tbl_rows)}")
    if r.fail():
        print(f"BLUEPRINT REJECTED: {os.path.basename(path)} ({summary_stats}, {len(r.items)} rejections)")
        for code, ln, text_ in r.items:
            print(f"  REJECT {code} @L{ln}: {text_}")
        return 1
    print(f"BLUEPRINT PASS: {os.path.basename(path)} ({summary_stats})")
    return 0

if __name__ == '__main__':
    if len(sys.argv) == 2 and sys.argv[1] == '--selftest':
        sys.exit(selftest())
    sys.exit(main())
