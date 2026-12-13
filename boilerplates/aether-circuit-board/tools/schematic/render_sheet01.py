"""AETHER-CB-REF sheet 1 (top level) renderer, rev B.

Convention (as in a real schematic): refdes above the symbol, part value inside,
inputs left, outputs right, power top, ground (the journal) bottom. Status by
line style: solid = BUILT, blue dash = BLUEPRINTED, orange dash = PROPOSED,
purple dash-dot = DESIGN RULING. Source anchors live in the BOM, not on the sheet.

Run: python3 render_sheet1.py OUT.png
"""
import sys
import schemdraw
import schemdraw.elements as elm
from schemdraw.elements import IcPin

schemdraw.use('matplotlib')

PS = 0.62
W, HT = 50.0, 32.0
BP = dict(ls='--', color='#1f4fbf')
PR = dict(ls='--', color='#c25e00')
DR = dict(ls='-.', color='#7a1fa2')
RED = '#b00020'


def txt(d, xy, s, fs=8.0, color='black', ha='center'):
    d.add(elm.Label().at(xy).label(s, fontsize=fs, color=color, halign=ha))


def ic(d, xy, ref, value=None, left=(), right=(), w=3.4, style=None, nmin=1, vfs=7.5, vin=False):
    """IC symbol. left/right: [(pin, name)] listed top -> bottom. value inside (vin) or below."""
    pins = [IcPin(name=n, pin=str(p), side='left', anchorname=f"p{p}") for p, n in reversed(left)]
    pins += [IcPin(name=n, pin=str(p), side='right', anchorname=f"p{p}") for p, n in reversed(right)]
    h = max(len(left), len(right), nmin) * PS + 0.6
    st = style or {}
    col = st.get('color', 'black')
    e = elm.Ic(pins=pins, size=(w, h), pinspacing=PS, lofst=0.12, plblsize=8,
               lsize=8.2, **st).right().anchor('center').at(xy)
    if value and vin:
        e = e.label(value, loc='center', fontsize=vfs, color=col)
    e = d.add(e)
    e.cx, e.cy, e.w, e.h = xy[0], xy[1], w, h
    txt(d, (xy[0] - w / 2, xy[1] + h / 2 + 0.32), ref, 10.5, col, 'left')
    if value and not vin:
        n = value.count('\n') + 1
        txt(d, (xy[0], xy[1] - h / 2 - 0.12 - 0.15 * n), value, vfs, col)
    return e


def tpin(d, e, side, frac, num, name, length=0.5, **kw):
    """A pin stub on the top or bottom edge; returns the outer end point."""
    x = e.cx - e.w / 2 + frac * e.w
    y0 = e.cy + e.h / 2 if side == 'top' else e.cy - e.h / 2
    y1 = y0 + length if side == 'top' else y0 - length
    d.add(elm.Line(**kw).at((x, y0)).to((x, y1)))
    txt(d, (x + 0.2, (y0 + y1) / 2), str(num), 7.5, kw.get('color', 'black'))
    txt(d, (x, y0 - 0.27 if side == 'top' else y0 + 0.27), name, 8, kw.get('color', 'black'))
    return (x, y1)


def tw(name, fs=8.5):
    return max(0.95, 0.152 * len(name) * fs / 8.5 + 0.55)


def tag(d, a, name, right=True, lead=0.5, fs=8.5, **kw):
    d.add(elm.Line(**kw).at(a).length(lead).right() if right
          else elm.Line(**kw).at(a).length(lead).left())
    t = elm.Tag(width=tw(name, fs), **kw)
    d.add((t.right() if right else t.left()).label(name, fontsize=fs))


def path(d, pts, **kw):
    for a, b in zip(pts, pts[1:]):
        d.add(elm.Line(**kw).at(a).to(b))


def dot(d, p):
    d.add(elm.Dot().at(p))


def nc(d, a):
    d.add(elm.Line().at(a).right().length(0.25))
    txt(d, (a[0] + 0.4, a[1]), '×', 10)


def gnd(d, a, drop=0.3, **kw):
    d.add(elm.Line(**kw).at(a).down().length(drop))
    d.add(elm.Ground(**kw))


def rail(d, a, name, rise=0.3, color=RED, **kw):
    d.add(elm.Line(**kw).at(a).up().length(rise))
    d.add(elm.Vdd(lead=False).label(name, loc='right', fontsize=8).color(color))


def draw(out):
    with schemdraw.Drawing(file=out, show=False, dpi=150, fontsize=9) as d:
        d.config(unit=2, inches_per_unit=0.42)
        d.add(elm.Rect(corner1=(0, 0), corner2=(W, HT)).at((0, 0)))
        d.add(elm.Rect(corner1=(0, 0), corner2=(W - 1, HT - 1)).at((0.5, 0.5)))
        for i, c in enumerate("123456"):
            txt(d, (0.5 + (i + 0.5) * (W - 1) / 6, HT - 0.24), c, 9)
        for i, r in enumerate("DCBA"):
            txt(d, (0.24, 0.5 + (i + 0.5) * (HT - 1) / 4), r, 9)

        # ── ZONE A · POWER + CLOCK ──────────────────────────────────────
        J1 = ic(d, (2.6, 26.4), 'J1', None,
                right=[(1, 'callModel'), (2, 'invokeTool'), (3, 'dispatchSubagent'), (4, 'ask')], w=3.2)
        txt(d, (2.6, 26.4 - J1.h / 2 - 0.35), 'HostTransport ≈ card-edge', 7.5)
        U20 = ic(d, (10.2, 26.4), 'U20', 'makeOpenCodeLive ⊃ CliLive ≈ 7805 bank',
                 left=[(1, 'callModel'), (2, 'invokeTool'), (3, 'dispatch'), (4, 'ask')],
                 right=[(5, '+LLM'), (6, '+TOOL'), (7, '+SUB'), (8, '+SHELL'), (9, '+FS'),
                        (10, '+HTTP'), (11, '+JRNL'), (12, 'HASH'), (13, '+SESS'), (14, 'BUS')], w=4.3)
        for i in range(1, 5):
            path(d, [getattr(J1, f'p{i}'), (getattr(U20, f'p{i}')[0], getattr(J1, f'p{i}')[1])])
        for p, nm in [(6, '+TOOL'), (7, '+SUB'), (8, '+SHELL'), (9, '+FS'), (10, '+HTTP'),
                      (11, '+JRNL'), (12, 'HASH'), (13, '+SESS'), (14, 'BUS')]:
            tag(d, getattr(U20, f'p{p}'), nm, lead=0.35)
        JP1 = ic(d, (16.4, U20.p5[1]), 'JP1', None, left=[(1, 'host')], right=[(2, '+LLM')],
                 w=2.3, nmin=2, style=DR)
        jp_am = tpin(d, JP1, 'bottom', 0.5, 3, 'am', **DR)
        txt(d, (16.4 + 1.5, U20.p5[1] - 1.45), 'LAW-04: one\nsource only', 7, DR['color'], 'left')
        path(d, [U20.p5, JP1.p1])
        d.add(elm.Line().at(JP1.p2).right().length(0.35))
        d.add(elm.Vdd(lead=False).label('+LLM', loc='right', fontsize=8.5).color(RED))

        KEY = ic(d, (2.4, 18.6), 'KEYS', None, right=[(1, 'key0'), (2, 'key1'), (3, 'key2')], w=2.2)
        txt(d, (2.4, 18.6 - KEY.h / 2 - 0.35), 'go-key-pool · FAIL-01', 7.5)
        PS1 = ic(d, (10.4, 18.6), 'PS1', 'AM transport · probe 5 s · stall 60 s',
                 left=[(1, 'RUNG0'), (2, 'RUNG1'), (3, 'RUNG2')], right=[(4, 'V_AM'), (5, 'FAULT_AM')], w=4.0)
        for i in range(1, 4):
            a = getattr(KEY, f'p{i}')
            d.add(elm.Fuse().at(a).to((getattr(PS1, f'p{i}')[0], a[1])))
        txt(d, (KEY.p1[0] + 2.4, KEY.p1[1] + 0.55), 'F1–F3 · 429 dead-window', 7)
        tag(d, PS1.p5, 'FAULT_AM', lead=0.35)
        U23 = ic(d, (10.4, 13.4), 'U23', 'aether.transport ≈ 74LS245', left=[(1, 'IN')], right=[(2, 'OUT')],
                 w=3.6, style=BP, nmin=2)
        path(d, [PS1.p4, (14.3, PS1.p4[1]), (14.3, 15.4), (7.2, 15.4), (7.2, U23.p1[1]), U23.p1], **BP)
        path(d, [U23.p2, (jp_am[0], U23.p2[1]), jp_am], **BP)

        Y1 = d.add(elm.Crystal().at((2.8, 10.2)).right().label('Y1', loc='top', fontsize=10.5)
                   .label('Effect.runPromise\nONE edge', loc='bottom', fontsize=7.5))
        d.add(elm.Line().at(Y1.end).right().length(0.4))
        d.add(elm.Tag(width=tw('CLK')).right().label('CLK', fontsize=8.5))
        d.add(elm.Line().at(Y1.start).left().length(0.4))
        d.add(elm.Tag(width=tw('RUN')).left().label('RUN', fontsize=8.5))
        U24 = ic(d, (10.4, 8.3), 'U24', 'budget ≈ NE555 · 600 000 ms · 15/batch', left=[(1, 'START')],
                 right=[(2, 'FAULT_RUN')], w=3.8, nmin=2)
        tag(d, U24.p1, 'CLK', right=False, lead=0.35)
        tag(d, U24.p2, 'FAULT_RUN', lead=0.35, **PR)

        # ── ZONE B · CONTROL STORE ─────────────────────────────────────
        U3 = ic(d, (32.2, 26.4), 'U3', 'GM CARD\ngoalmode-v1\n≈ Am2910\n+ 82S129',
                left=[(1, 'VERIFY_OK'), (2, 'COND'), (3, 'PROOF_OK'), (4, 'TRAP0'), (5, 'TRAP1'), (6, 'MAJ')],
                right=[(7, 'RUN'), (8, 'PHASE'), (9, 'ROUTE'), (10, 'HALT'), (11, 'SHIP'), (12, '§0 PAIRS')],
                w=5.0, style=BP, vin=True)
        prog = tpin(d, U3, 'top', 0.5, 13, 'PROG', **PR)
        d.add(elm.Tag(width=tw('§0 PIN-CARD', 8), **PR).at(prog).up().label('§0 PIN-CARD', fontsize=8))
        for p, nm in [(7, 'RUN'), (8, 'PHASE'), (9, 'ROUTE'), (10, 'HALT'), (11, 'SHIP'), (12, '§0 PAIRS')]:
            tag(d, getattr(U3, f'p{p}'), nm, lead=0.35)
        tag(d, U3.p2, 'BOARD_OK', right=False, lead=0.3)
        tag(d, U3.p3, 'PROOF_OK', right=False, lead=0.3, **DR)
        tag(d, U3.p4, 'FAULT_AM', right=False, lead=0.3, **DR)
        tag(d, U3.p5, 'FAULT_RUN', right=False, lead=0.3, **PR)
        U26 = ic(d, (24.0, 29.7), 'U26', None, left=[(1, 'CMD/EXPECT')], right=[(2, 'ALL_PASS')], w=4.2)
        txt(d, (24.0, 29.7 - U26.h / 2 - 0.32), '§0 cold verify · gsh run() ≈ 74LS688', 7.5)
        tag(d, U26.p1, '§0 PAIRS', right=False, lead=0.3)
        path(d, [U26.p2, (27.9, U26.p2[1]), (27.9, U3.p1[1]), U3.p1])
        U25 = ic(d, (22.8, 23.3), 'U25', None, left=[(1, 'JUROR1'), (2, 'JUROR2'), (3, 'JUROR3')],
                 right=[(4, 'MAJ')], w=3.0, style=BP)
        txt(d, (22.8, 23.3 - U25.h / 2 - 0.32), '§4 panel · gsh jobs() ≈ TMR voter', 7.5, BP['color'])
        for p in (1, 2, 3):
            tag(d, getattr(U25, f'p{p}'), f'§4 AGENT{p}', right=False, lead=0.3, **BP)
        path(d, [U25.p4, (27.3, U25.p4[1]), (27.3, U3.p6[1]), U3.p6], **BP)

        # ── ZONE C · DATAPATH (the board card) ─────────────────────────
        U4 = ic(d, (20.8, 16.6), 'U4', None, left=[(1, 'ENV')], right=[(2, 'vars'), (3, 'cards')],
                w=3.0, style=BP)
        txt(d, (20.8, 16.6 - U4.h / 2 - 0.32), 'card-gen · no kind ≈ PROM burner', 7.5, BP['color'])
        tag(d, U4.p1, 'ENV', right=False, lead=0.3)
        XK1 = ic(d, (28.4, 19.6), 'XK1', 'workflow-machine\nIC-NEST ≈ S-100\nIMG K1 · depth ≤ 3',
                 left=[(1, 'vars')], right=[(2, 'summary'), (3, 'verdict'), (4, 'depth')], w=5.4, vin=True)
        rail(d, tpin(d, XK1, 'top', 0.5, 5, '+RAILS'), '+RAILS')
        gnd(d, tpin(d, XK1, 'bottom', 0.5, 6, 'JRNL'))
        U7 = ic(d, (28.4, 13.6), 'U7', 'mpse-discharge\nMPSE-QFN\n≈ 74LS688',
                left=[(1, 'samples'), (2, 'cards')], right=[(3, 'report')], w=5.4, vin=True, vfs=7.2, nmin=3)
        rail(d, tpin(d, U7, 'top', 0.5, 4, 'MPSE_EN', **DR), 'mpse:calibrate', color=DR['color'])
        gnd(d, tpin(d, U7, 'bottom', 0.5, 5, 'JRNL'))
        XK2 = ic(d, (28.4, 7.0), 'XK2', 'workflow-machine\nIC-NEST ≈ S-100\nIMG K2 · depth ≤ 3',
                 left=[(1, 'vars')], right=[(2, 'summary'), (3, 'verdict'), (4, 'depth')], w=5.4, vin=True)
        rail(d, tpin(d, XK2, 'top', 0.5, 5, '+RAILS'), '+RAILS')
        gnd(d, tpin(d, XK2, 'bottom', 0.5, 6, 'JRNL'))
        # nets
        path(d, [U4.p2, (24.3, U4.p2[1]), (24.3, XK1.p1[1]), XK1.p1])                       # vars
        path(d, [U4.p3, (23.7, U4.p3[1]), (23.7, U7.p2[1]), U7.p2])                         # cards
        path(d, [XK1.p2, (32.8, XK1.p2[1]), (32.8, 16.5)])                                  # summary
        dot(d, (32.8, 16.5))
        path(d, [(32.8, 16.5), (24.8, 16.5), (24.8, U7.p1[1]), U7.p1], **BP)                # → samples
        txt(d, (28.8, 16.2), 'summary → samples · BP (cross-kernel feed)', 7, BP['color'])
        path(d, [(32.8, 16.5), (32.8, 10.6), (24.9, 10.6), (24.9, XK2.p1[1]), XK2.p1], **PR)  # → K2 vars
        txt(d, (28.6, 10.3), 'summary → vars · PR-1 varsKey', 7, PR['color'])
        for e, p in ((XK1, 3), (XK1, 4), (XK2, 2), (XK2, 4)):
            nc(d, getattr(e, f'p{p}'))
        U8 = ic(d, (38.2, 10.6), 'U8', 'gate · GATE-SOT23 ≈ 74LS11\nverdict eq "PASS"\n'
                'report.fail eq 0 · report.contradict eq 0', left=[(1, 'report'), (2, 'verdict')],
                right=[(3, 'gate.U8')], w=3.6, nmin=2, vfs=7.2)
        path(d, [U7.p3, (35.2, U7.p3[1]), (35.2, U8.p1[1]), U8.p1])
        path(d, [XK2.p3, (34.6, XK2.p3[1]), (34.6, U8.p2[1]), U8.p2])
        g = (U8.p3[0] + 1.3, U8.p3[1])
        path(d, [U8.p3, g])
        dot(d, g)
        d.add(elm.Line().at(g).down().length(0.4))
        d.add(elm.Ground())
        txt(d, (g[0] + 0.35, g[1] - 0.95), 'U9 journal-sink\nPAD-GND', 7.5, ha='left')

        # ── ZONE D · RAIL INTERLOCK · AETHER MACHINE BUS ───────────────
        U11 = ic(d, (45.4, 27.4), 'U11', 'Jev.Ticket ≈ 82S123 OTP\nlaws proven on J2 (7)',
                 left=[(1, 'TICKET'), (2, 'ACTION')], right=[(3, 'EN_SH'), (4, 'EN_FS'), (5, 'EN_HT')],
                 w=3.6, style=DR)
        tag(d, U11.p1, 'TKT', right=False, lead=0.3, **DR)
        tag(d, U11.p2, 'ACT', right=False, lead=0.3, **DR)
        for p, nm in [(3, 'EN_SH'), (4, 'EN_FS'), (5, 'EN_HT')]:
            tag(d, getattr(U11, f'p{p}'), nm, lead=0.25, fs=7.5, **DR)
        for i, (r, en) in enumerate([('+SHELL', 'EN_SH'), ('+FS', 'EN_FS'), ('+HTTP', 'EN_HT')]):
            y = 23.0 - 1.4 * i
            x0 = 43.2
            d.add(elm.Line().at((x0, y)).left().length(0.2))
            d.add(elm.Tag(width=tw(r)).left().label(r, fontsize=8.5))
            sw = d.add(elm.Switch(**DR).at((x0, y)).right().label(f'Q{i + 1} · {en}', loc='top', fontsize=7.5))
            d.add(elm.Line().at(sw.end).right().length(0.3))
            d.add(elm.Tag(width=tw(r + '_SW')).right().label(r + '_SW', fontsize=8.5))
        txt(d, (45.4, 18.3), '+RAILS = +LLM +TOOL +SUB +JRNL HASH +SESS BUS\n'
                             '+SHELL_SW +FS_SW +HTTP_SW\nchild ctx inherits parent ctx', 7.2)
        J5 = ic(d, (47.0, 12.8), 'J5', None, left=[(1, 'aether.layer'), (2, 'aether.gate'),
                                                (3, 'aether.graph.query'), (4, 'aether.report')], w=3.8, style=BP)
        for p in (1, 2, 3, 4):
            a = getattr(J5, f'p{p}')
            txt(d, (a[0] - 0.25, a[1]), '×', 10, BP['color'])
        txt(d, (46.6, 12.8 - J5.h / 2 - 0.6), 'AM adapter bus (§8.10) · 5th = U23\n'
                                              'Candidate·Finding·GraphSlice·Verdict·Doc', 7, BP['color'])
        U10 = ic(d, (42.6, 7.6), 'U10', 'verdict reader ≈ HP 5004A\nall nodes fired ∧ every\n'
                 'verdict row PASS ∧ verifyChain', left=[(1, 'rows')],
                 right=[(2, 'BOARD_OK')], w=3.6, style=PR, nmin=2)
        a = U10.p1
        path(d, [a, (a[0] - 0.4, a[1]), (a[0] - 0.4, a[1] - 0.35)], **PR)
        d.add(elm.Ground(color=PR['color']))
        tag(d, U10.p2, 'BOARD_OK', lead=0.25, fs=7.5, **PR)

        # ── ZONE E · FIXTURE · NOTES · PROGRAM · TITLE ─────────────────
        J2 = ic(d, (4.4, 3.6), 'J2', 'Bend check.sh · LAWS.bend operator\nPROOF.bend machine · real PASS\n'
                '∧ mutant REFUSED · no override', right=[(1, 'VERDICT')], w=3.2, nmin=2, vfs=6.8)
        tag(d, J2.p1, 'PROOF_OK', lead=0.3, **DR)
        nb = (11.0, 1.3, 25.4, 6.5)
        d.add(elm.Rect(corner1=(0, 0), corner2=(nb[2] - nb[0], nb[3] - nb[1])).at((nb[0], nb[1])))
        notes = [
            'NOTES · ERC  (anchors: JESL-Kernel-Edition-v1.0)',
            'GND = the journal: row.self = sha256(canon ‖ NUL ‖ prev), ts excluded  journal.ts:101',
            'ERC-1 undriven out key reads {ok:1} on the net — a failed part looks alive  executor.ts:215',
            'ERC-2 a gate with zero asserts PASSes  gate.ts:52',
            'ERC-3 deadline + stall end the run silently; no run verdict  executor.ts:145,156,232',
            'ERC-4 bus = 4-state Verdict; MPSE 5-state folds at the gate  executor.ts:6 · oracle-gate.ts:16',
            'ERC-5 one flat net namespace, last writer wins, no driver check  executor.ts:215 · schema.ts:39',
            'ERC-6 journal-sink records PASS for any input  journal-sink.ts:23',
            'ERC-7 IC-NEST input fixed to net "vars"  workflow-machine.ts:35 → PR-1 (mirror of :31)',
        ]
        for i, line in enumerate(notes):
            txt(d, (nb[0] + 0.25, nb[3] - 0.35 - i * 0.56), line, 7.4 if i else 8, ha='left')
        J4 = ic(d, (33.4, 3.4), 'J4', None, right=[(1, 'WorkflowDoc'), (2, 'PIN-CARD')], w=3.4, style=PR)
        txt(d, (33.4, 3.4 - J4.h / 2 - 0.32), 'ass compile v2 ≈ PROM programmer', 7.2, PR['color'])
        tag(d, J4.p1, 'IMG K1/K2', lead=0.25, fs=7.5, **PR)
        tag(d, J4.p2, '§0 PIN-CARD', lead=0.25, fs=7.5, **PR)
        tb = (38.6, 0.5, 49.5, 5.0)
        d.add(elm.Rect(corner1=(0, 0), corner2=(tb[2] - tb[0], tb[3] - tb[1])).at((tb[0], tb[1])))
        d.add(elm.Line().at((tb[0], 3.6)).to((tb[2], 3.6)))
        d.add(elm.Line().at((tb[0], 2.5)).to((tb[2], 2.5)))
        txt(d, (44.05, 4.3), 'AETHER-CB-REF · SHEET 1 · TOP LEVEL', 9.5)
        txt(d, (44.05, 3.05), 'rev B · 2026-11-04 · M1–M3 board era', 8.2)
        txt(d, (44.05, 1.5), 'solid B built · blue dash BP blueprinted\n'
                             'orange PR proposed · purple DR design ruling', 7.6)
    return out


if __name__ == "__main__":
    print(draw(sys.argv[1] if len(sys.argv) > 1 else "/tmp/aether_sheet1.png"))
