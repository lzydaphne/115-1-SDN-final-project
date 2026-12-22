"""Build the final written report (single column, A4) as DOCX and PDF.

    python3 docs/report/build_report.py          # writes docs/report/build/final_report.{docx,pdf}

Every number comes from docs/results.md / docs/figures/metrics_summary.csv; figures come
from analysis/report.py (docs/figures/) plus arch_figure.py. Needs python-docx, matplotlib,
Pillow and LibreOffice (soffice) on the host.
"""
import os
import re
import subprocess
import sys

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
FIG = os.path.join(REPO, "docs", "figures")
BUILD = os.path.join(HERE, "build")
OUT = os.path.join(BUILD, "final_report.docx")

SERIF, SANS, MONO = "Liberation Serif", "Liberation Sans", "Liberation Mono"
INK = RGBColor(0x16, 0x21, 0x3A)

doc = Document()
sec = doc.sections[0]
sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
sec.left_margin = sec.right_margin = Cm(2.0)
sec.top_margin, sec.bottom_margin = Cm(1.8), Cm(1.7)
TEXT_W = 21.0 - 4.0

normal = doc.styles["Normal"]
normal.font.name = SERIF
normal.element.rPr.rFonts.set(qn("w:eastAsia"), SERIF)
normal.font.size = Pt(10.5)
normal.paragraph_format.space_after = Pt(4)
normal.paragraph_format.line_spacing = 1.07


def set_font(run, name, size=None, bold=None, italic=None, color=None):
    run.font.name = name
    run._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), name)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic
    if color is not None:
        run.font.color.rgb = color


def parse(s):
    """**bold**, *italic*, `code`, and _{sub} / ^{sup}."""
    out = []
    for tok in re.split(r"(\*\*[^*]+\*\*|`[^`]+`|(?<![\w*])\*[^*\s][^*]*\*(?![\w*])|_\{[^}]+\}|\^\{[^}]+\})", s):
        if not tok:
            continue
        if tok.startswith("**"):
            out.append((tok[2:-2], "b"))
        elif tok.startswith("`"):
            out.append((tok[1:-1], "c"))
        elif tok.startswith("_{"):
            out.append((tok[2:-1], "sub"))
        elif tok.startswith("^{"):
            out.append((tok[2:-1], "sup"))
        elif tok.startswith("*") and tok.endswith("*") and len(tok) > 2:
            out.append((tok[1:-1], "i"))
        else:
            out.append((tok, ""))
    return out


def add_runs(p, s, size=None):
    for text, fmt in parse(s):
        r = p.add_run(text)
        if size:
            r.font.size = Pt(size)
        if fmt == "b":
            r.bold = True
        elif fmt == "i":
            r.italic = True
        elif fmt == "c":
            set_font(r, MONO, (size or 10.5) - 1.5)
        elif fmt == "sub":
            r.font.subscript = True
        elif fmt == "sup":
            r.font.superscript = True
    return p


def P(s, after=None, align=WD_ALIGN_PARAGRAPH.JUSTIFY, size=None, indent=None):
    p = add_runs(doc.add_paragraph(), s, size)
    p.alignment = align
    if after is not None:
        p.paragraph_format.space_after = Pt(after)
    if indent is not None:
        p.paragraph_format.left_indent = Cm(indent)
    return p


def bullets(items, size=None):
    for it in items:
        p = add_runs(doc.add_paragraph(style="List Bullet"), it, size)
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.space_after = Pt(1.5)
        p.paragraph_format.left_indent = Cm(0.55)
    doc.paragraphs[-1].paragraph_format.space_after = Pt(4)


def H(text, level=1):
    p = doc.add_paragraph()
    r = p.add_run(text)
    set_font(r, SANS, 12.5 if level == 1 else 10.8, bold=True, color=INK)
    p.paragraph_format.space_before = Pt(8 if level == 1 else 5)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.keep_with_next = True
    return p


def figure(path, caption, width_cm=TEXT_W):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(1)
    p.paragraph_format.keep_with_next = True
    p.add_run().add_picture(path, width=Cm(width_cm))
    c = doc.add_paragraph()
    c.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    c.paragraph_format.space_after = Pt(6)
    add_runs(c, caption, 9)


def shade(cell, hex_fill):
    tcpr = cell._element.get_or_add_tcPr()
    sh = OxmlElement("w:shd")
    sh.set(qn("w:val"), "clear")
    sh.set(qn("w:color"), "auto")
    sh.set(qn("w:fill"), hex_fill)
    tcpr.append(sh)


def table(rows, widths, caption=None, bold_rows=(), size=9, center=True):
    if caption:
        c = doc.add_paragraph()
        c.paragraph_format.space_after = Pt(2)
        c.paragraph_format.keep_with_next = True
        add_runs(c, caption, 9)
    t = doc.add_table(rows=len(rows), cols=len(rows[0]))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    for j, col in enumerate(t._tbl.tblGrid.findall(qn("w:gridCol"))):
        col.set(qn("w:w"), str(int(widths[j] * 567)))
    for i, row in enumerate(rows):
        for j, val in enumerate(row):
            cell = t.cell(i, j)
            cell.width = Cm(widths[j])
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if (center and j > 0) else WD_ALIGN_PARAGRAPH.LEFT
            add_runs(p, val, size)
            if i == 0 or i in bold_rows:
                for r in p.runs:
                    r.bold = True
            if i == 0:
                shade(cell, "E8EBF0")
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


# ---------------------------------------------------------------- title
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_after = Pt(3)
set_font(p.add_run("Congestion-Aware Load Balancing in P4 for Collective Communication"),
         SANS, 16, bold=True, color=INK)
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_after = Pt(1)
set_font(p.add_run("SDN Final Project, Fall 2026  ·  Team [__]: [names and student IDs]"), SANS, 10)
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_after = Pt(8)
set_font(p.add_run("Code and reproduction steps: github.com/lzydaphne/115-1-SDN-final-project"), MONO, 8.5)

P("**Abstract.** Collective communication in GPU training sends a few large flows that start together, "
  "so ECMP often hashes two of them onto the same uplink and the whole step waits for the slower link. "
  "We implement three uplink-selection strategies in one P4_{16} program on bmv2 (ECMP, flowlet "
  "switching, and a HULA-style congestion-aware scheme we call CA) together with control-plane and "
  "data-plane failover, and evaluate them in 300 runs on a 4 × 2 leaf-spine fabric. On a permutation "
  "workload, CA cuts the median iteration time by 30.5% relative to ECMP, to 1.06 × the collision-free "
  "time; it routes 0.35 of the traffic over a link slowed to half speed (ECMP: 0.47); and with a 100 ms "
  "probe timeout it recovers from a link failure in a median of 121 ms, against 185 ms for "
  "controller-driven failover. We also describe four properties of bmv2 that had to be handled before "
  "the comparison was fair.", after=6)

# ---------------------------------------------------------------- 1
H("1  Problem and goal")
P("Data-parallel and mixture-of-experts training exchange gradients and activations with collectives "
  "such as ring AllReduce and all-to-all. On the network these look unlike web traffic: a handful of "
  "long elephant flows per host, all starting at the same moment, with little entropy in their 5-tuples. "
  "ECMP [1] picks an uplink by hashing the 5-tuple, so with two uplinks two flows from the same leaf land "
  "on the same uplink half of the time. That uplink carries twice its share while the other idles, and "
  "because a collective step ends only when its slowest flow ends, one collision delays everyone.")
P("Flowlet switching [2] re-hashes a flow whenever it pauses for longer than a timeout, which breaks up "
  "long-lived collisions but ignores congestion. CONGA [3] and HULA [4] instead feed path congestion back "
  "to the switch that chooses the path. HULA does this entirely in a programmable data plane: switches "
  "send probes that record the most utilized link along each path, and each switch sends new flowlets "
  "along the least utilized path. Our goal was to build this idea in P4 [5] on a software switch, compare "
  "it fairly with ECMP and flowlet switching on collective-style traffic, and test whether it also gives "
  "faster failure recovery than a controller.")

# ---------------------------------------------------------------- 2
H("2  System design")
figure(os.path.join(BUILD, "arch.png"),
       "**Figure 1.** (a) The testbed. Every switch runs the same P4 program; the controller sets each "
       "switch's role and mode, injects probes, and runs control-plane failover. A probe originated by "
       "leaf4 travels up both of leaf4's uplinks and is replicated by the spines to the other leaves "
       "(one path shown). (b) How a leaf chooses an uplink in CA mode.")
H("2.1  Testbed", 2)
P("The network runs in Mininet inside Docker: four leaves and two spines, two hosts per leaf "
  "(Figure 1a). All switches are bmv2 `simple_switch_grpc` instances running one v1model program, "
  "`lb.p4`; a Python P4Runtime controller installs the routing tables and selects the mode (ECMP, Flowlet "
  "or CA) at run time. Host links are unlimited and every fabric link is limited with bmv2's "
  "`set_queue_rate` to 500 packets/s with a 64-packet queue, so congestion builds inside bmv2 where it can "
  "be measured. We calibrated this rate with ECMP: from 1000 to 200 packets/s the iteration time scaled "
  "roughly with 1/rate (1.45, 3.01, 5.24, 8.75 s), which means the simulated links, not the switch CPU, "
  "were the bottleneck.")
H("2.2  Three ways to choose an uplink", 2)
bullets([
    "**ECMP.** A CRC-16 hash of the 5-tuple selects one of 16 buckets, and a table maps buckets to "
    "uplinks. A flow always takes the same path. The controller can rewrite the bucket table, which is "
    "how control-plane failover works.",
    "**Flowlet.** Each leaf remembers, per flow-hash slot, when the flow last sent a packet and which "
    "uplink it used. After a gap longer than the flowlet timeout (200 ms) the flow is hashed again with a "
    "new salt. This isolates what re-hashing alone buys, without any congestion signal.",
    "**CA (HULA-lite).** Every egress port keeps a discounting rate estimator (DRE): a byte counter that "
    "decays with time constant τ = 131 ms. Every 50 ms the controller injects a probe into each leaf; the "
    "leaf sends it up all uplinks and the spines replicate it to the other leaves. At each hop the probe "
    "keeps the maximum load of the ports that data heading back to the origin would use, scaled by a "
    "per-link weight that encodes capacity (a half-speed link counts double). The receiving leaf stores "
    "this path cost and a timestamp for each (origin leaf, uplink) pair. When a new flowlet starts, the "
    "leaf compares the uplinks whose probes are fresh, using max(path cost, local uplink DRE), and takes "
    "the cheapest; ties are broken by the flow hash so that equal paths are shared. It then charges "
    "48 KB to the chosen uplink's DRE (a *reservation*). Packets of an existing flowlet check only "
    "whether their pinned path is still fresh (Figure 1b).",
])
P("CA differs from HULA in a few deliberate ways. Probes come from the controller through PacketOut "
  "because bmv2 has no packet generator; timers are in milliseconds rather than microseconds; each leaf "
  "keeps the cost of every uplink instead of only the best one, because there are just two and failover "
  "needs each one; the local uplink load is consulted at decision time; and only leaves make decisions, "
  "since the fabric has two tiers.")
H("2.3  Failover", 2)
P("**Control-plane failover** is the baseline: the controller reads port counters every 50 ms, and when a "
  "fabric link stops carrying packets it rewrites the ECMP buckets of every leaf to avoid that link. "
  "**Data-plane failover** comes with CA: a path that has not delivered a probe within the *path timeout* "
  "is unusable, a flowlet pinned to it moves to another uplink on its next packet, and if every path is "
  "stale the leaf falls back to the ECMP table. Links are failed with `tc netem` at 100% loss, because "
  "bringing an interface down while traffic flows hangs bmv2.")
H("2.4  Making bmv2 a fair testbed", 2)
P("Four properties of the emulator, found during calibration, distorted the comparison against CA "
  "until each was handled:")
bullets([
    "**Capacity is counted in packets.** `set_queue_rate` limits packets per second regardless of size, so "
    "a 64-byte ACK uses as much capacity as a 1500-byte data packet. The DRE therefore charges 1500 B per "
    "packet. Probes were moved to a second priority queue: in the data queue they cost a lone flow 18% "
    "of its throughput (completion time 1.74 → 2.06 s), a penalty only CA would pay. On a real link the "
    "same probes would use about 0.54% of the capacity.",
    "**Each switch processes packets on one thread.** Evaluating every uplink on every packet capped a "
    "port at about 300 packets/s when the machine was busy. Running the full comparison only when a "
    "flowlet starts reduced CA's flow completion time from about 2.4 s to 1.4–1.6 s.",
    "**Flows that start together cannot see each other.** A new flow's first packet is a SYN, so both "
    "uplinks look idle to every flow that starts at once and they all pick the same one. The reservation "
    "makes a choice visible to flowlets that start a few milliseconds later.",
    "**A small TCP window hides collisions.** With socket buffers capped at 64 packets a lone flow reached "
    "only 300–400 packets/s, so it could not fill a link and collisions cost little. Experiments use "
    "uncapped buffers. The flowlet timeout (200 ms) is set above the worst queueing delay, "
    "64 / 500 = 128 ms, so that changing path does not reorder packets.",
])

# ---------------------------------------------------------------- 3
H("3  Evaluation")
H("3.1  Method", 2)
P("**Workloads.** In *perm2* every host sends 0.625 MB to the host in the same position on the next leaf, "
  "so each leaf has two flows to the same destination leaf. This is a ring whose neighbouring ranks "
  "sit on different leaves, the case where ECMP collisions matter. In *all-to-all* every host sends "
  "2.5 MB split evenly over the other seven. Each run has four iterations with 0.5 s of think time, and "
  "the first iteration is treated as warm-up. A seed fixes the source ports, so all modes see the same "
  "5-tuples. **Metrics.** Iteration time is the time for every flow of an iteration to finish; "
  "T_{ideal} = 2.17 s is the median perm2 iteration in which ECMP happened to avoid every collision. "
  "We also report Jain's fairness index over uplink bytes and TCP retransmissions. "
  "**Execution.** The experiments ran on a shared 32-thread machine whose load average had a median of "
  "28 during the runs. Because CPU load moves CA's results, the batch runner runs all modes back to back "
  "for each seed, and we report medians with interquartile ranges. In total there were 300 runs.")

H("3.2  E1: how often and how badly ECMP collides", 2)
figure(os.path.join(FIG, "e1_collisions.png"),
       "**Figure 2.** E1, ECMP on perm2, 30 seeds. Left: the number of leaves per iteration whose two flows "
       "share an uplink follows Binomial(4, ½). Right: any collision raises the iteration time well above "
       "T_{ideal}.", width_cm=14.2)
P("Across all 480 leaf-iterations, 0.51 of the leaves had both flows hashed onto one uplink, as chance "
  "predicts (Figure 2). Iterations with at least one collision took a median of 3.33 s, 1.52 × "
  "T_{ideal}. The penalty is below 2× because capacity is counted in packets: even without a collision "
  "each uplink also carries the ACKs of a flow from another leaf, so a collision raises its load by "
  "about (2 + 0.5) / (1 + 0.5) ≈ 1.7×, and the flows of an iteration do not all overlap.")

H("3.3  E2: what flowlets and congestion awareness each add", 2)
figure(os.path.join(FIG, "e2_iter_time.png"),
       "**Figure 3.** E2 iteration times with the same seeds for every mode. Left: perm2 (30 seeds) "
       "normalised by T_{ideal}. Right: all-to-all (10 seeds) normalised by the ECMP median.",
       width_cm=14.2)
table([
    ["perm2, 30 seeds", "Iteration time", "÷ T_{ideal}", "vs. ECMP", "Jain index", "Retransmits ÷ ECMP"],
    ["ECMP", "3.33 s", "1.53", "—", "0.89", "1"],
    ["Flowlet", "3.25 s", "1.50", "−2%", "0.91", "0.89"],
    ["CA", "2.31 s", "1.06", "−30.5%", "0.98", "0.28"],
], [3.0, 2.6, 2.0, 2.2, 2.2, 3.4], caption="**Table 1.** E2 medians on perm2.", bold_rows=(3,))
P("On perm2, CA lowered the median iteration time by 30.5% to 1.06 × T_{ideal}: almost as if no "
  "flow ever collided (Table 1, Figure 3). Uplink load became nearly even (Jain 0.98) and "
  "retransmissions fell to 0.28 × ECMP, because flows no longer queued behind each other. Flowlet "
  "switching alone gained only 2% at a 200 ms timeout. With a 50 ms timeout it gained more "
  "(3.47 → 2.60 s on seeds 1–10), because small TCP stalls then count as flowlet boundaries and every "
  "re-hash is another chance to escape a collision, but that timeout is below the worst queueing delay "
  "and risks reordering. On all-to-all each leaf already has 12 concurrent flows, which ECMP spreads well "
  "(Jain 0.98), so the gains were smaller: Flowlet −17% and CA −13%. In the 40 CA runs without failures "
  "the data-plane failover never fired falsely.")

H("3.4  E3: steering around a slow link", 2)
figure(os.path.join(FIG, "e3_degraded_share.png"),
       "**Figure 4.** E3, all-to-all, 10 seeds per setting. Share of the bytes entering leaf4 that crossed "
       "the slowed spine2–leaf4 link. The dashed line is the capacity-proportional ideal.", width_cm=14.2)
P("We slowed one remote link, spine2–leaf4, to 50% and then 25% of its rate. ECMP kept sending about "
  "half of leaf4's traffic over it (0.47) whatever its speed, so the slow link stayed full while the "
  "other path had room. CA sent 0.35 of the traffic over the half-speed link, close to the "
  "capacity-proportional 0.33, and 0.22 at 25% (ideal 0.20); its iteration time was 0.57 × and "
  "0.38 × ECMP's (Figure 4). We expected CA without the capacity weight to do worse than ECMP, since a "
  "slow link looks less utilized in bytes. It did not: it still sent 0.36 and 0.27 of the traffic over "
  "the slow link, with iteration times of 0.62 × and 0.60 × ECMP's. A likely reason, which we did not "
  "verify, is that the slow link's queue stays non-empty and keeps its DRE high, while the faster "
  "link's DRE falls whenever it has idle gaps.")

H("3.5  E4: recovering from a link failure", 2)
figure(os.path.join(FIG, "e4_interruption.png"),
       "**Figure 5.** E4, 10 runs per setting. Longest gap seen by each UDP stream that crossed the failed "
       "link, for a local (leaf1–spine1) and a remote (leaf3–spine1) failure at t = 5 s. Dashed line: the "
       "140 ms target for the median.", width_cm=15.2)
P("Eight UDP streams sent sequence-numbered packets at 50 packets/s (20 ms resolution) while one fabric "
  "link failed at t = 5 s. With ECMP and controller failover the affected streams were interrupted for a "
  "median of 185 ms; the controller needed a median of 166 ms from failure to updated tables, because it "
  "polls counters every 50 ms. Data-plane failover is bounded by the path timeout: 220 ms with the "
  "default 200 ms timeout, 121 ms (max 156 ms) with 100 ms, and 116 ms with 60 ms (Figure 5). Local and "
  "remote failures recovered alike, because a leaf notices missing probes no matter where the path "
  "breaks. A shorter timeout is not free, though. Over 10 failure-free perm2 runs per setting, a "
  "100 ms timeout caused one false failover in one run, while 60 ms caused them in all 10 runs "
  "(a median of 85 repins per run), since a probe that waits behind a full queue looks like a dead "
  "path. A timeout of two probe periods, 100 ms, was the best trade-off.")

H("3.6  Summary against our targets", 2)
table([
    ["Target", "Result", "Met?"],
    ["A1 connectivity in every mode", "0% loss in all three modes", "yes"],
    ["A2 ECMP collisions reproduced", "rate 0.51 (target 0.35–0.65); slowdown 1.52× (target ≥ 1.7×)", "partly"],
    ["A3 CA iteration time (perm2)", "1.06 × T_{ideal}, −30.5% vs. ECMP, Jain 0.98", "yes"],
    ["A4 no harmful reordering", "retransmits 0.89× (Flowlet) and 0.28× (CA) of ECMP", "yes"],
    ["A5 avoid a half-speed link", "share 0.35 (≤ 0.40), iteration time 0.57 × ECMP", "yes"],
    ["A6 failover ≤ 140 ms median", "121 / 120 ms local / remote with a 100 ms timeout", "yes, at 100 ms"],
    ["A7 probe overhead ≤ 1%", "about 64 probes/s × 64 B = 0.54% of a link (estimated)", "yes"],
    ["A8 reproducible", "one command reruns all 300 runs; each run logs its config and commit", "yes"],
], [5.2, 9.6, 2.2], size=8.5, center=False)

# ---------------------------------------------------------------- 4
H("4  Limitations and lessons")
P("**Limitations.** The switches are software on a shared, heavily loaded machine, and CPU load moves "
  "CA's results more than the other modes': perm2 iterations took about 1.5 s when the machine was "
  "quiet and about 2.9 s when it was busy. Running the modes back to back per seed keeps the "
  "comparison fair but does not remove the noise. The fabric is tiny (8 hosts, 500 packets/s links), "
  "so the results show that the mechanisms work, not data-centre magnitudes. T_{ideal} rests on only "
  "four collision-free iterations. Probe overhead is computed rather than measured, since probes use "
  "their own queue. Iteration time also absorbs the drift that builds up as hosts start later "
  "iterations at different times.")
P("**Lessons.** The emulator's unit of capacity shaped the design: once capacity was counted in "
  "packets, the load estimate and probe accounting had to count packets too. Choosing paths on current "
  "load alone fails exactly when collective flows start together, and a small reservation fixes it. "
  "Data-plane failover beats the controller only when the probe timeout is short, which trades "
  "recovery time against false alarms.")

# ---------------------------------------------------------------- 5
H("5  Conclusion")
P("A HULA-style congestion-aware scheme fits in one P4 program on bmv2 and fixes the problem that "
  "motivated it: on collective-style traffic it removed almost all of ECMP's collision penalty "
  "(−30.5% iteration time, 1.06 × the collision-free time), moved traffic off a slow link in proportion "
  "to capacity, and recovered from failures faster than a controller once the probe timeout was tuned. "
  "A live demo (`make demo`) runs perm2 continuously while switching between ECMP and CA and failing a "
  "link, and shows these effects as they happen.")

H("References")
refs = [
    "[1] C. Hopps, “Analysis of an Equal-Cost Multi-Path Algorithm,” RFC 2992, IETF, 2000.",
    "[2] S. Kandula, D. Katabi, S. Sinha, A. Berger, “Dynamic load balancing without packet reordering,” "
    "ACM SIGCOMM CCR 37(2), 2007.",
    "[3] M. Alizadeh et al., “CONGA: Distributed congestion-aware load balancing for datacenters,” "
    "ACM SIGCOMM, 2014.",
    "[4] N. Katta, M. Hira, C. Kim, A. Sivaraman, J. Rexford, “HULA: Scalable load balancing using "
    "programmable data planes,” ACM SOSR, 2016.",
    "[5] P. Bosshart et al., “P4: Programming protocol-independent packet processors,” ACM SIGCOMM CCR "
    "44(3), 2014.",
]
for r in refs:
    P(r, after=1, size=9, align=WD_ALIGN_PARAGRAPH.LEFT)

H("Team contributions")
table([
    ["Member", "Contribution"],
    ["[name] (WilliamLi0623)", "Project plan; P4Runtime runtime tools, control-plane failover, register monitor, "
     "capacity weights, live dashboard"],
    ["[name] (yL-213)", "P4 flowlet switching and per-port DRE"],
    ["[name] (Punicorn18)", "Link-rate calibration measurements"],
    ["[name] (David0219)", "Interface contracts for the DRE, failover and register logs"],
    ["[name] (lzydaphne)", "Project skeleton and workload generator; CA selection, reservation and data-plane "
     "failover; experiments E1–E4, analysis, demo and report"],
], [4.2, 12.8], size=8.5, center=False)

os.makedirs(BUILD, exist_ok=True)
doc.save(OUT)
print(OUT)
if "--no-pdf" not in sys.argv:
    subprocess.run(["soffice", "--headless", "--convert-to", "pdf", "--outdir", BUILD, OUT],
                   check=True, stdout=subprocess.DEVNULL)
    print(OUT.replace(".docx", ".pdf"))
