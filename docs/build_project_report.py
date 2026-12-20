"""Build the detailed Word report from the current code and saved evidence."""
from pathlib import Path
import ast
import json
import os
import sys
import textwrap
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.enum.section import WD_SECTION_START
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / 'output/report_work'
ASSETS = WORK / 'assets'
FINAL = ROOT / 'output/report' / os.environ.get('REPORT_NAME', 'CSC334_Project4_Detailed_Report.docx')
WORK.mkdir(parents=True, exist_ok=True)
FINAL.parent.mkdir(parents=True, exist_ok=True)
bench = json.loads((ROOT/'output/benchmarks/benchmark.json').read_text())
records = bench['records']
verification = json.loads((ROOT/'output/verification/verification.json').read_text())
demo = json.loads((ROOT/'output/demo/result.json').read_text())

doc = Document()
for section in doc.sections:
    section.page_width=Inches(8.5); section.page_height=Inches(11)
    section.top_margin=section.bottom_margin=Inches(1)
    section.left_margin=section.right_margin=Inches(1)
    section.header_distance=section.footer_distance=Inches(.45)

def font_style(style, size):
    style.font.name='Times New Roman'; style.font.size=Pt(size); style.font.color.rgb=RGBColor(0,0,0)
    fonts=style.element.get_or_add_rPr().get_or_add_rFonts()
    for attr in ('ascii','hAnsi','eastAsia','cs'): fonts.set(qn('w:'+attr),'Times New Roman')
    for attr in ('asciiTheme','hAnsiTheme','eastAsiaTheme','cstheme'):
        fonts.attrib.pop(qn('w:'+attr),None)

for style in doc.styles:
    if style.type in (1,2):
        font_style(style,12)
for name,size in [('Normal',12),('Title',18),('Subtitle',13),('Heading 1',15),('Heading 2',13),('Heading 3',12),('Caption',10),('Header',9),('Footer',10)]:
    font_style(doc.styles[name],size)
normal=doc.styles['Normal'].paragraph_format
normal.line_spacing=1.1;normal.space_after=Pt(6);normal.widow_control=True
for name in ('Heading 1','Heading 2','Heading 3'):
    pf=doc.styles[name].paragraph_format
    pf.keep_with_next=True;pf.space_before=Pt(12);pf.space_after=Pt(6)
for border in doc.styles['Title'].element.xpath('./w:pPr/w:pBdr/w:bottom'):
    border.set(qn('w:val'),'nil')
for name in ('Footnote Text','Report Code','Report Table','Report Caption'):
    if name not in doc.styles:
        doc.styles.add_style(name,1)
font_style(doc.styles['Footnote Text'],10)
font_style(doc.styles['Report Code'],9.5)
doc.styles['Report Code'].paragraph_format.line_spacing=Pt(11)
doc.styles['Report Code'].paragraph_format.space_after=Pt(0)
doc.styles['Report Code'].paragraph_format.left_indent=Inches(.1)
doc.styles['Report Code'].paragraph_format.widow_control=False
font_style(doc.styles['Report Table'],10.5)
doc.styles['Report Table'].paragraph_format.space_after=Pt(3)
doc.styles['Report Table'].paragraph_format.line_spacing=1.0
font_style(doc.styles['Report Caption'],10)
doc.styles['Report Caption'].paragraph_format.space_before=Pt(4)
doc.styles['Report Caption'].paragraph_format.space_after=Pt(8)

# Native multilevel heading numbering, keeping numbers out of heading text.
numbering=doc.part.numbering_part.element
abstract=OxmlElement('w:abstractNum');abstract.set(qn('w:abstractNumId'),'80')
multi=OxmlElement('w:multiLevelType');multi.set(qn('w:val'),'multilevel');abstract.append(multi)
for level in range(3):
    lvl=OxmlElement('w:lvl');lvl.set(qn('w:ilvl'),str(level))
    for tag,value in [('start','1'),('numFmt','decimal'),('pStyle',f'Heading{level+1}'),('lvlText','.'.join('%'+str(n+1) for n in range(level+1))),('lvlJc','left')]:
        el=OxmlElement('w:'+tag);el.set(qn('w:val'),value);lvl.append(el)
    pp=OxmlElement('w:pPr');indent=OxmlElement('w:ind');indent.set(qn('w:left'),'0');indent.set(qn('w:hanging'),'0');pp.append(indent);lvl.append(pp)
    abstract.append(lvl)
numbering.insert(list(numbering).index(numbering.find(qn('w:num'))),abstract)  # Schema order: abstractNum before num.
num=OxmlElement('w:num');num.set(qn('w:numId'),'80');aid=OxmlElement('w:abstractNumId');aid.set(qn('w:val'),'80');num.append(aid);numbering.append(num)

notes=[]
def p(text='', style=None):
    return doc.add_paragraph(text,style)
def h(text,level=1):
    par=p(text,f'Heading {level}');pr=par._p.get_or_add_pPr();np=OxmlElement('w:numPr')
    il=OxmlElement('w:ilvl');il.set(qn('w:val'),str(level-1));ni=OxmlElement('w:numId');ni.set(qn('w:val'),'80');np.extend([il,ni]);pr.append(np)
    return par
def note(par,text,link_text=None,link_url=None):
    marker=f'[[REPORT_NOTE_{len(notes)+1}]]';par.add_run(marker);notes.append((marker,text,link_text,link_url))
def bullets(items):
    for text in items: p(text,'List Bullet')
def code(text):
    lines=textwrap.dedent(text).strip('\n').splitlines()
    for line_number,line in enumerate(lines):
        par=p(line or ' ','Report Code')
        if len(lines)<=12 and line_number<len(lines)-1:
            par.paragraph_format.keep_with_next=True
        # Word displays tabs consistently without changing the literal source.
        par.paragraph_format.tab_stops.add_tab_stop(Inches(.25))
    p('').paragraph_format.space_after=Pt(2)
def snippet(filename,start,end=None):
    lines=(ROOT/filename).read_text(encoding='utf-8').splitlines()
    code('\n'.join(lines[start-1:end]))
def function(filename,name):
    source=(ROOT/filename).read_text(encoding='utf-8');tree=ast.parse(source)
    item=next(n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name==name)
    code('\n'.join(source.splitlines()[item.lineno-1:item.end_lineno]))
def table(headers,rows,widths=None):
    t=doc.add_table(rows=1,cols=len(headers));t.alignment=WD_TABLE_ALIGNMENT.CENTER;t.autofit=False
    if widths is None: widths=[6.5/len(headers)]*len(headers)
    for cell,width in zip(t.rows[0].cells,widths):cell.width=Inches(width)
    for col,text in enumerate(headers):t.rows[0].cells[col].text=str(text)
    for row in rows:
        cells=t.add_row().cells
        for c,width,text in zip(cells,widths,row):c.width=Inches(width);c.text=str(text)
    numeric=[all(str(row[c]).strip() and all(ch in '0123456789.,%- ' for ch in str(row[c])) for row in rows) for c in range(len(headers))]
    for ri,row in enumerate(t.rows):
        row._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'))
        if ri==0:
            repeat=OxmlElement('w:tblHeader');repeat.set(qn('w:val'),'true');row._tr.get_or_add_trPr().append(repeat)
        for ci,cell in enumerate(row.cells):
            cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.TOP
            tcpr=cell._tc.get_or_add_tcPr()
            margins=OxmlElement('w:tcMar')
            for edge in ('top','left','bottom','right'):
                e=OxmlElement('w:'+edge);e.set(qn('w:w'),'70');e.set(qn('w:type'),'dxa');margins.append(e)
            tcpr.append(margins)
            borders=OxmlElement('w:tcBorders')
            for edge in ('top','left','bottom','right'):
                e=OxmlElement('w:'+edge);e.set(qn('w:val'),'single');e.set(qn('w:sz'),'4');e.set(qn('w:color'),'D9D9D9');borders.append(e)
            tcpr.append(borders)
            if ri==0:
                sh=OxmlElement('w:shd');sh.set(qn('w:fill'),'E9EDF1');tcpr.append(sh)
            for par in cell.paragraphs:
                par.style=doc.styles['Report Table']
                if ri==0:
                    par.paragraph_format.keep_with_next=True
                    for run in par.runs:run.bold=True
                if numeric[ci]:
                    par.alignment=WD_ALIGN_PARAGRAPH.RIGHT
    p('').paragraph_format.space_after=Pt(2)
    return t
figures=0
def figure(name,caption,width=6.25):
    global figures
    figures+=1
    par=p();par.alignment=WD_ALIGN_PARAGRAPH.CENTER;par.paragraph_format.keep_with_next=True
    shape=par.add_run().add_picture(str(ASSETS/name),width=Inches(width))
    shape._inline.docPr.set('descr',caption)
    cap=p(f'Figure {figures}. {caption}','Report Caption')
    return cap
def link(par,label,url):
    rid=par.part.relate_to(url,RT.HYPERLINK,is_external=True)
    hyp=OxmlElement('w:hyperlink');hyp.set(qn('r:id'),rid)
    run=OxmlElement('w:r');pr=OxmlElement('w:rPr')
    f=OxmlElement('w:rFonts');f.set(qn('w:ascii'),'Times New Roman');f.set(qn('w:hAnsi'),'Times New Roman');pr.append(f)
    u=OxmlElement('w:u');u.set(qn('w:val'),'single');pr.append(u);run.append(pr)
    tx=OxmlElement('w:t');tx.text=label;run.append(tx);hyp.append(run);par._p.append(hyp)

# Cover: names and registration numbers only, as specifically requested.
sect=doc.sections[0]
v=OxmlElement('w:vAlign');v.set(qn('w:val'),'center');sect._sectPr.append(v)
members=[('SHAHMEER ALI QURESHI','SP23-BCS-086'),('M.Tayyab Amir','SP23-BCS-066'),('Wamiq Ejaz','SP23-BCS-102')]
for idx,(name,reg) in enumerate(members):
    par=p();par.alignment=WD_ALIGN_PARAGRAPH.CENTER
    par.paragraph_format.space_after=Pt(4)
    r=par.add_run(name);r.bold=True;r.font.size=Pt(16)
    par=p(reg);par.alignment=WD_ALIGN_PARAGRAPH.CENTER;par.paragraph_format.space_after=Pt(28 if idx<2 else 0)

sect=doc.add_section(WD_SECTION_START.NEW_PAGE)
for el in sect._sectPr.findall(qn('w:vAlign')):sect._sectPr.remove(el)
v=OxmlElement('w:vAlign');v.set(qn('w:val'),'top');sect._sectPr.append(v)
sect.header.is_linked_to_previous=False;sect.footer.is_linked_to_previous=False
sect.header.paragraphs[0].text='CSC-334 Parallel and Distributed Computing'
sect.header.paragraphs[0].style=doc.styles['Header']
fp=sect.footer.paragraphs[0];fp.alignment=WD_ALIGN_PARAGRAPH.CENTER
fld=OxmlElement('w:fldSimple');fld.set(qn('w:instr'),'PAGE');fp._p.append(fld)
pg=OxmlElement('w:pgNumType');pg.set(qn('w:start'),'1');sect._sectPr.append(pg)

p('Distributed Epidemic Simulation','Title')
p('City Grid with MPI - Detailed Project and Code Report','Subtitle')
p('COMSATS University Islamabad\nDepartment of Computer Science\nCSC-334 Parallel and Distributed Computing (Lab)\nFinal Lab Project 4')
p('Abstract','Heading 2')
par=p('This project implements a synchronous susceptible-infected-recovered (SIR) simulation on a two-dimensional city grid. A true single-process NumPy implementation provides the reference result. Two mpi4py versions distribute horizontal row strips across MPI ranks: one exchanges halos using Sendrecv, while the other posts non-blocking receives and sends, computes independent interior rows, waits for completion, and then computes boundary rows. A stateless cell-based pseudo-random decision scheme preserves the scenario across rank counts. The implementation follows the supplied CSC-334 project handout and the MPI material in Labs 7-12.')
note(par,'COMSATS University Islamabad, Department of Computer Science, CSC334_PDC_Final_Lab_Projects.docx, Project 4 and general submission requirements, supplied course handout, n.d.')
p(f'The saved verification record contains {verification["passed_mpi_comparisons"]} successful MPI comparisons, independent model tests and an invalid-partition check. Performance evidence covers 38 MPI configurations with one warmup and five measured repetitions each. On the saved 512 x 512 experiment, blocking MPI achieved about 2.70 times the serial speed on eight ranks, with almost the same runtime on four ranks. Non-blocking communication did not consistently improve runtime. These results are local Windows/MS-MPI measurements; experiment-order variation limits claims about a universal optimum or cluster performance.')
p('The report explains the code file by file: each walkthrough identifies its important statements, the computing concepts they implement and why those concepts are used in this project. Laboratory mapping, design trade-offs and measured results follow the walkthroughs. Complete core source listings are included at the end. The proposed three-member work allocation appears on its own page and is separate from completed-work evidence.')
p('Contents','Title').paragraph_format.page_break_before=True
par=p();fld=OxmlElement('w:fldSimple');fld.set(qn('w:instr'),'TOC \\o "1-2" \\h \\z \\u');par._p.append(fld)
doc.add_page_break()

h('Project purpose and requirements')
p('The computing problem is to update a large city grid repeatedly while preserving the same answer when ownership is divided among processes. A cell update is mostly local: it reads the current state of the cell and its north, south, east and west neighbours. Process boundaries create the need to exchange neighbour data. The project is therefore a practical study of domain decomposition, communication safety, reproducibility and measured scaling.')
p('The public-health scenario motivates the workload; the implementation is an educational cellular model. One timestep is an abstract interval. No disease-specific calibration, clinical prediction or intervention recommendation is claimed.')
h('Objectives',2)
bullets(['Implement one explicit model and a serial reference that both MPI variants preserve.',
         'Handle uneven row partitions and outer boundaries without lost or duplicated city cells.',
         'Exchange halo rows safely using both blocking and non-blocking MPI patterns.',
         'Keep random decisions attached to global cells and timesteps, independent of rank count.',
         'Verify complete output arrays and histories before interpreting runtime.',
         'Measure strong and weak scaling, communication exposure and statistics overhead.',
         'Provide reproducible commands, saved evidence and a visual explanation of the decomposition.'])
h('Requirement coverage',2)
table(['Handout requirement','Implementation / evidence'],[
    ['Serial model with fixed rules and seed','model.py and serial.py; explicit Config; per-step statistics when stats_every=1.'],
    ['Distributed strips and safe halo exchange','partition_rows(), exchange_blocking(), MPI.PROC_NULL and padded local arrays.'],
    ['Global counts and final grid','Reduce/Allreduce for three counts; Gatherv for variable-sized row strips.'],
    ['Non-blocking alternative','Irecv/Isend, interior update, Waitall, boundary update.'],
    ['Rank-independent results','Global cell IDs and deterministic draws; real comparisons on 1, 2, 4 and 8 ranks.'],
    ['Strong/weak scaling and time breakdown','benchmark.py; raw runs, CSV/JSON and report figures.'],
    ['Design justification and demonstration','Design discussion, run guide, replay and viva section in this report.']
],[2.15,4.35])

h('Connection to the laboratory concepts')
par=p('The supplied lab manual is the primary teaching reference. The project uses the MPI sequence in Labs 7-12, including the buffer-based NumPy communication and variable-size collective extensions discussed alongside the core activities.')
note(par,'COMSATS University Islamabad, CSC334_PDC_Lab_Manual_v3 (3).pdf, Labs 7-12: MPI basics, Sendrecv, mpi4py, data-movement collectives, reductions and non-blocking communication, supplied course manual, n.d.')
table(['Lab','Concept','Use in this project'],[
    ['7','Rank, communicator and process identity','COMM_WORLD, Get_rank and Get_size determine local ownership.'],
    ['8','Array exchange, tags and Sendrecv','First/last owned rows are exchanged with adjacent ranks using UP and DOWN tags.'],
    ['9','Python MPI and buffer communication','NumPy arrays use uppercase MPI methods; small configuration/metadata objects use lowercase methods.'],
    ['10','Barrier, broadcast and gather','Configuration broadcast, initialization barrier and Gatherv for unequal strips.'],
    ['11','Reduce and Allreduce','SUM produces population totals; MAX selects the slowest-rank duration.'],
    ['12','Isend, Irecv and Waitall','Independent interior work is scheduled between initiation and completion.']
],[.45,2.0,4.05])
p('Each rank is a separate process with its own address space, even on one laptop. This is single-program, multiple-data execution: the same Python file runs in every process, but rank determines which rows it owns. Root rank 0 also calculates a strip. MPI initialization/finalization is managed by mpi4py in the normal import/exit path; the code does not manually duplicate MPI_Init.')

h('Simulation model and state representation')
h('State transitions and neighbourhood',2)
p('A susceptible cell can become infected, an infected cell ages until recovery, and a recovered cell remains recovered. The grid uses four-neighbour contact and fixed non-periodic boundaries. Cells outside the city contribute no infected neighbours. Newly infected cells begin transmitting on the following update because all decisions read the previous state.')
table(['Stored value','Interpretation','Next-state rule'],[
    ['0','Susceptible','Become 1 if the infection draw passes; otherwise remain 0.'],
    ['1 through D','Infected, carrying an age counter','Increment by one. Age D advances to recovered code D+1.'],
    ['D+1','Recovered','Remain D+1.']
],[1.1,2.0,3.4])
p('D is recovery_steps. With the default D=8, infected ages are 1 through 8 and recovered is 9. The detailed grid is uint16, so each cell uses two bytes. Display snapshots instead use uint8 categories 0=S, 1=I and 2=R; display value 2 must not be confused with simulation infection age 2.')
h('Infection probability and thresholds',2)
p('The model assumes that each infected neighbour provides an independent transmission opportunity with probability beta. A susceptible cell with n infected neighbours escapes all opportunities with probability (1-beta)^n. The infection probability is therefore:')
par=p('P(infection | n) = 1 - (1 - beta)^n');par.alignment=WD_ALIGN_PARAGRAPH.CENTER
table(['Infected neighbours n','Probability for beta=0.28'],[(n,f'{100*(1-(1-.28)**n):.4f}%') for n in range(5)],[3.25,3.25])
p('infection_thresholds() calculates the five thresholds once. Probabilities are multiplied by 2^32 and converted to uint64 so they can be compared with integer random draws. A probability of one requires threshold 2^32, which is larger than the maximum uint32 value. Integer cell states and count reductions permit exact same-environment serial/MPI comparisons; no floating-point reduction is used to decide the model trajectory.')
h('Configuration and reproducible choices',2)
table(['Setting','Default','Purpose'],[
    ['rows, cols','256, 256','Global city dimensions.'],['steps','80','Fixed number of state updates.'],
    ['seed','334','Repeat the same scenario.'],['beta','0.28','Per-infected-neighbour transmission opportunity.'],
    ['recovery_steps','8','Number of infectious updates.'],['initial_infected','0.002','Per-cell initialization probability (0.2%); not an exact quota.'],
    ['stats_every','1','Count populations at this interval, always including initial/final state.'],
    ['snapshot_every','0','Disable snapshots by default; positive values select capture interval.']
],[1.45,.85,4.2])
p('Config is a frozen dataclass. validate() checks dimensions, probability ranges, supported age/seed ranges and sampling intervals. Cell IDs use the global row-major coordinate id = global_row*C + column. Fewer than 2^32 cells are permitted so IDs fit uint32.')
par=p('random_words() is a stateless integer mixing function: the same global cell ID, timestep, seed and salt yield the same draw. A separate salt is used during initialization. This avoids rank-dependent random streams and allows each rank to generate its initial strip locally. Its mixing constants are attributed in the source to Chris Wellons\' lowbias32 work. This is a reproducibility mechanism for the educational model; statistical validation for a scientific stochastic study is outside the current evidence.')
note(par,'Chris Wellons, "hash-prospector," source of the lowbias32 mixing constants attributed in model.py, GitHub repository, n.d., https://github.com/skeeto/hash-prospector.','https://github.com/skeeto/hash-prospector','https://github.com/skeeto/hash-prospector')

h('Architecture and source files')
figure('architecture.png','Application modules and evidence flow. The arrows summarize dependencies, not MPI message routes.')
table(['File','Responsibility'],[
    ['model.py','Config, initialization, cell IDs, row partitions, state update, counts and display conversion.'],
    ['serial.py','True single-process reference loop and phase timing.'],
    ['mpi_sim.py','Ownership, halo exchange, collectives, overlap and maximum-rank runtime.'],
    ['support.py','Shared CLI, run aggregation, hardware metadata and saved results.'],
    ['verify.py','Real process launches and exact serial/MPI comparisons.'],
    ['tests/test_model.py','Independent scalar oracle and model edge cases.'],
    ['benchmark.py','Strong/weak scaling, statistics experiments and evidence export.'],
    ['visualize.py','Embed real saved frames and metadata into an offline HTML file.'],
    ['viewer_template.html','Canvas drawing, population curves and playback controls.'],
    ['run.ps1','Windows setup, demo, verification and benchmark tasks.']
],[1.75,4.75])
p('The model is shared to prevent serial and MPI rules drifting apart. That shared code also creates the risk of a shared defect, so verification includes a separately implemented scalar oracle. Timing and output support are shared to keep command-line settings and saved evidence consistent.')

h('Core source code').paragraph_format.page_break_before=True
p('The following listings reproduce the complete model, serial baseline and MPI implementation explained earlier. Word may wrap long logical source lines for printing; the accompanying .py files remain the executable source of truth. The supporting modules are part of the project directory.')
for filename in ('model.py','serial.py','mpi_sim.py'):
    h(filename,2)
    code((ROOT/filename).read_text(encoding='utf-8'))

h('Code walkthrough: model.py')
h('Initialization and helper functions',2)
p('cell_ids() constructs a uint32 row-major array for the requested global row interval. initial_grid() uses those IDs and the initialization salt to produce a uint16 S/I grid. partition_rows() calculates ownership without allocating a full city on each rank. population_counts() excludes halos when called by either simulation. categories() produces display-only values, and sample_due() always includes state zero and the final state.')
function('model.py','partition_rows')
p('For R rows and p ranks, q=R//p and rem=R%p. Rank r owns q+1 rows if r<rem and q otherwise. Its first global row is r*q+min(r,rem). The process count is restricted to 1<=p<=R, so empty strips are rejected.')
h('Vectorized update kernel',2)
function('model.py','update_rows')
p('The interval [first, stop) is half-open. center is a view of owned cells in old. Four shifted views align north, south, west and east values with each centre cell. Boolean masks count only codes 1..D as infectious. out[:] copies the previous state into the destination region, then existing infections advance by one. A second mask infects only cells that were susceptible in old. ids has no halo rows, so its row interval is offset by one.')
p('Reading only old and writing only new implements a synchronous update. A rank can calculate interior rows before boundary rows without changing semantics, provided both read the same old timestep. Every owned output cell is overwritten, so new does not need clearing between steps. Fixed boundary columns remain zero.')
table(['Concept in model.py','Why it is used here'],[
    ['Frozen dataclass and validation','Keep one explicit set of model settings throughout a run and reject invalid ranges before allocating arrays.'],
    ['Vectorization and Boolean masks','Apply the same four-neighbour rules to many cells without a Python loop per cell.'],
    ['Two buffers','Keep every update dependent on one complete previous state.'],
    ['Global cell IDs and stateless draws','Preserve initialization and infection choices when rank ownership changes.'],
    ['Integer ages and category conversion','Represent time-to-recovery exactly while keeping the replay compact.']
],[2.0,4.5])
h('One-timestep worked example',2)
p('For a 3 x 3 example with D=3 and beta=1, any susceptible cell with at least one infected neighbour becomes infected. The following state transition was checked through update_rows():')
table(['Current state','Next state'],[['0   0   0\n0   1   0\n0   0   3','0   1   0\n1   2   1\n0   1   4']],[3.25,3.25])
p('The centre ages from 1 to 2 and the bottom-right cell ages from 3 to recovered code 4. Four susceptible cells become infected. The top-left cell remains susceptible because newly infected neighbours cannot transmit until the next update. S/I/R changes from 7/2/0 to 3/5/1, preserving a population of nine.')

h('Code walkthrough: serial.py')
p('simulate(config) allocates two arrays of shape (R+2,C+2), fills the owned interior with initial_grid(), and precomputes IDs and thresholds before starting perf_counter(). It then visits states 0 through steps inclusive. There are steps+1 observable states but exactly steps updates.')
function('serial.py','simulate')
p('At each state, the program records population counts when due and optionally converts the city into a snapshot. If another update is needed, update_rows() calculates all city rows and old,new=new,old swaps references. The swap does not copy the grid. At the end, the owned interior is copied into a compact final array before the timer stops.')
p('The return tuple contains final grid, history, frames, frame steps and metadata. main() handles validated CLI arguments, discarded warmups and repeated measurements. No MPI import or MPI launcher is required for this baseline. This distinction matters: speed-up is measured against a genuine serial script, rather than defining one-rank MPI as the baseline.')
table(['Concept in serial.py','Why it is used here'],[
    ['steps+1 observations, steps updates','Record both the initial and final states without accidentally performing an extra update.'],
    ['Reference swapping','Reuse two allocated arrays instead of copying the full grid after every update.'],
    ['perf_counter and phase timers','Define one reproducible serial runtime and separate the main activities.'],
    ['Callable simulate(config) entry point','Allow tests to run the model directly without command-line parsing or file output.']
],[2.0,4.5])

h('MPI ownership and blocking communication')
h('Ranks, local arrays and halos',2)
p('mpi_sim.py obtains rank and size from COMM_WORLD, calculates counts and starts, and allocates only its strip plus two halo rows and two padded columns. The first rank has no above neighbour and the last has no below neighbour; MPI.PROC_NULL represents these missing neighbours. Receiving from PROC_NULL leaves the outer halo unchanged at zero.')
figure('decomposition.png','A 17 x 19 city split across four ranks, with rank 1\'s local halo layout shown separately.')
table(['Rank','Global rows','Owned rows','Local array shape'],[
    [0,'0-4',5,'7 x 21'],[1,'5-8',4,'6 x 21'],[2,'9-12',4,'6 x 21'],[3,'13-16',4,'6 x 21']
],[.6,1.9,1.4,2.6])
p('For rank 1, local rows 1..4 are global rows 5..8. Local row 0 is a copy of global row 4 and local row 5 is a copy of global row 9. Halo rows are read as neighbour input but excluded from population totals and final output. Since each rank owns the full width, only north/south interfaces require inter-rank exchange.')
h('Two Sendrecv calls',2)
function('mpi_sim.py','exchange_blocking')
p('The first call sends the first owned row upward with tag UP and receives the lower neighbour\'s first owned row into the bottom halo with the same tag. The second sends the last owned row downward with tag DOWN and receives the upper neighbour\'s last owned row into the top halo. Tags describe message travel direction, not which halo is receiving.')
table(['Rank 1 operation','Source / destination','Global row'],[
    ['Send first owned row UP','To rank 0',5],['Receive into bottom halo','From rank 2, tag UP',9],
    ['Send last owned row DOWN','To rank 2',8],['Receive into top halo','From rank 0, tag DOWN',4]
],[2.8,2.7,1.0])
p('Sendrecv avoids the circular send-first dependency that can occur if every rank executes a blocking Send before posting a matching Recv. Correct matching of communicator, source/destination, tag and compatible buffers is still required. The calls do not form a global barrier. Once both return, all owned rows can be updated safely, and the buffers are swapped.')
p('Padded columns travel with each row because old[row,:] is contiguous in row-major storage. Each transferred row therefore contains C+2 uint16 values. This intentionally exchanges two extra zero values to keep buffer handling simple.')

h('Non-blocking communication and overlap')
par=p('The alternative initiates the same data transfers using request objects, computes independent rows, and explicitly completes communication before consuming halo values. Non-blocking initiation creates an opportunity for overlap; it does not establish that useful asynchronous progress occurs on every MPI implementation and machine.')
note(par,'MPI Forum, MPI: A Message-Passing Interface Standard, version 4.1, sec. 4.7, "Nonblocking Communication," https://www.mpi-forum.org/docs/mpi-4.1/mpi41-report/node71.htm.','Nonblocking Communication','https://www.mpi-forum.org/docs/mpi-4.1/mpi41-report/node71.htm')
function('mpi_sim.py','exchange_start')
figure('overlap.png','Blocking order and the intended non-blocking overlap. This is a conceptual schedule, not measured transfer durations.')
p('The two Irecv calls are posted before the two Isend calls. The returned list is retained until MPI.Request.Waitall(requests). While requests are pending, update_rows(old,new,ids,2,count,...) updates local rows 2 through count-1. These rows read only locally owned rows; they do not access unfinished receive halos.')
snippet('mpi_sim.py',84,98)
p('The interior can read an active send buffer but must not modify it. It must neither read nor modify an active receive buffer before completion. Writing into new while communication uses old satisfies this discipline. Waitall completes all receives and sends before boundary updates and buffer reuse. A completed send establishes that its buffer is reusable, not that the receiver has processed the message in its application.')
p('After completion, the first boundary row is updated, followed by the last only when count>1. With two owned rows there is no interior work. With one row, the single boundary is calculated once. Non-blocking may lose performance because the split updates create additional Python/NumPy call overhead and because communication progress may be limited.')

h('Collectives, final assembly and timing')
h('Reduce and Allreduce',2)
par=p('Each rank forms a three-element int64 vector for its owned S/I/R counts. Reduce with SUM produces one global vector on root; Allreduce produces that vector on every rank. The current fixed-step program only requires root to report statistics, so Reduce is sufficient. The Allreduce mode supports a measured alternative and would be useful if all ranks needed a shared global stopping decision.')
note(par,'mpi4py developers, "Tutorial," MPI for Python 4.1.2 documentation, buffer communication and vector collectives, https://mpi4py.github.io/mpi4py/stable/html/tutorial.html.','Tutorial','https://mpi4py.github.io/mpi4py/stable/html/tutorial.html')
snippet('mpi_sim.py',55,66)
p('Every rank executes collectives in matching order. Only the history append and file output are root-only. Sampling interval k affects reporting cost and resolution, not the state transition. Initial and final statistics are always included.')
h('Gatherv for unequal strips',2)
p('A conventional equal-count Gather is insufficient when R is not divisible by p. element_counts[r]=counts[r]*C and displacements[r]=starts[r]*C describe how each rank\'s packed city cells occupy the final row-major array. For 17 x 19 on four ranks, counts are [95,76,76,76] and displacements are [0,95,171,247]. These are datatype-element offsets, not byte offsets.')
code('''
comm.Gatherv(
    np.ascontiguousarray(old[1:-1, 1:-1]),
    gather_buffer,
    root=0
)
''')
p('The owned interior excludes halos and padded columns. Its view is generally strided because of the extra columns, so ascontiguousarray packs it when required. Root allocates final and supplies [final,element_counts,displacements,MPI.UNSIGNED_SHORT]; other ranks pass None for the receive description. Root also contributes its strip. The gather is used for optional snapshots and once after the final state.')
h('Timing scope and repeated measurements',2)
code('''
comm.Barrier()
begin = MPI.Wtime()
# Updates, halo calls, statistics and optional snapshots.
comm.Gatherv(...)
local_elapsed = MPI.Wtime() - begin
elapsed = comm.reduce(local_elapsed, op=MPI.MAX, root=0)
''')
p('Every rank measures its own elapsed duration. MAX selects the slowest participant; averaging would hide a straggler. No cross-host comparison of absolute timestamps is needed. Timing includes the update loop, halo exposure, count reductions, final packing/gather and any requested snapshot capture. It excludes initialization, process startup/imports, configuration broadcast, file writing and later timing-metadata collection. Serial uses a corresponding scope, including its final grid copy. Benchmarks disable snapshots.')
p('For repetition j, T_j=max_r(T_r,j). The reported runtime is median(T_1,...,T_5) after one discarded warmup. Phase breakdowns use the slowest rank in each repetition, then independent phase medians. They are not sums of maxima taken from unrelated ranks, and the phase medians need not add exactly to the median wall time. Non-blocking halo_post_wait measures only exposed posting/wait calls, not full in-flight transfer duration.')
table(['MPI concept','Why selected for this project'],[
    ['COMM_WORLD, rank and size','Identify the participating processes and assign each a different part of the same global city.'],
    ['bcast','Give every rank the same authoritative configuration without distributing a full initial grid.'],
    ['Blocking Sendrecv','Provide an understandable, safely matched reference halo exchange before adding overlap complexity.'],
    ['Irecv and Isend','Initiate messages while allowing the rank to continue with independent interior work.'],
    ['Waitall','Establish completion before reading halos, changing send buffers or reusing arrays.'],
    ['Reduce with SUM','Compute three global totals while delivering them only to the report owner.'],
    ['Allreduce with SUM','Make the same totals available everywhere when a shared decision is required; measured as an optional alternative.'],
    ['Gatherv','Assemble unequal row strips without padding the global city or discarding extra rows.'],
    ['Barrier and Wtime','Start after initialization and measure local wall-clock durations.'],
    ['reduce with MAX','Report the slowest participant rather than hiding it inside an average.']
],[1.85,4.65])

h('Shared CLI, metadata and output files')
h('support.py and argument processing',2)
p('parser() registers integer and float model options using defaults taken from Config. Underscores in field names become hyphens on the command line; argparse maps them back to underscore attributes. The output is a Path; repeat and warmup control execution. MPI mode adds blocking/nonblocking, reduce/allreduce and the trace flag. config_from_args() checks repetition settings, selects only dataclass fields and calls Config.validate().')
function('support.py','config_from_args')
p('aggregate_runs() retains each measured metadata dictionary in runs and reports median elapsed_seconds and separate phase medians. Grid/history/frame data come from the last measured run; they are not averaged. Top-level MPI per_rank_timings and slowest_rank remain from that final repetition; the complete raw repetition records are retained for detailed analysis.')
function('support.py','aggregate_runs')
h('Saved evidence and checksums',2)
table(['Output','Contents and use'],[
    ['final_grid.npy','Detailed uint16 ages/states; exact final-grid verification.'],
    ['history.csv','step,susceptible,infected,recovered at sampled states.'],
    ['snapshots.npz','Optional stacked uint8 category frames and their step numbers.'],
    ['result.json','Configuration, full checksum, final counts, hardware and timing evidence.'],
    ['viewer.html','Generated offline replay, created separately after simulation.']
],[1.5,5.0])
p('save_result() writes after timing. It creates directories, saves numeric arrays without pickled objects, writes CSV headers and compresses snapshots when present. If a new run disables snapshots, an older snapshots.npz in the same output directory is removed so it cannot be mistaken for current evidence. Only root calls the writer in MPI mode.')
p('The checksum is SHA-256 over grid.astype("<u2").tobytes(), giving a stable byte encoding for the final values. It is a convenient fingerprint for display, while verification compares the actual arrays. hardware_info() records CPU, physical/logical core counts, memory, OS and runtime versions. Missing detected fields remain null rather than being invented.')
table(['Concept in support.py','Why it is used here'],[
    ['One argparse definition','Keep model option names and defaults consistent between the serial and MPI programs.'],
    ['Median with retained raw runs','Summarize repeated measurements without losing the evidence behind the summary.'],
    ['NumPy/CSV/JSON output formats','Preserve exact arrays, readable population tables and structured metadata for later tools.'],
    ['Checksum and hardware record','Identify output values quickly and put timing observations in the correct machine context.']
],[2.0,4.5])

h('Correctness and robustness evaluation')
h('Independent oracle and MPI comparisons',2)
p('tests/test_model.py implements a separate scalar model with ordinary Python loops and explicit coordinate bounds. It compares final age grids and histories against the vectorized serial implementation on 1 x 1, 1 x 9, 8 x 1 and 7 x 11 shapes, with beta values 0, 0.28 and 1. Additional tests check partition coverage, initialization independence, zero/full infection and integer overflow semantics. This reduces the risk that a common vectorized-kernel bug passes simply because serial and MPI share the same function.')
function('verify.py','compare')
p('verify.py launches one serial reference for each scenario, then both MPI modes at 1/2/4/8 ranks with exactly the same model options. It compares every final cell, the population-history CSV text and snapshot step/frame arrays when enabled. It does not accept equal totals as proof of spatial equality. The process wrapper captures errors and reports timeouts. Common numerical-library thread environment variables are set to one for child runs.')
table(['Concept in verify.py and tests/test_model.py','Why it is used here'],[
    ['Independent scalar oracle','Catch indexing/vectorization defects that a shared serial/MPI update function could hide.'],
    ['Real subprocess and mpiexec launches','Exercise the actual distributed code, rather than a mocked communication path.'],
    ['Exact complete-array comparisons','Detect displaced cells and incorrect infection ages that aggregate counts could miss.'],
    ['Edge cases and expected failure','Check boundaries, tiny partitions, zero-work paths and clear rejection of unsupported input.']
],[2.2,4.3])
h('Edge-case matrix and recorded outcome',2)
table(['Case','Parameters / condition','Defect targeted'],[
    ['Uneven','17 x 19; 25 updates; snapshots every 3','Ownership offsets, row packing, halos, mandatory final snapshot.'],
    ['Tiny strips','8 x 11 on up to 8 ranks','No interior rows; single row updated once; two-row case.'],
    ['One column','19 x 1; beta=1','Horizontal padding and slicing; certain transmission where eligible.'],
    ['No transmission','beta=0','No new infections while existing infections recover.'],
    ['No initial infection','Initial fraction 0; stats interval 4; 9 steps','No spontaneous infection; record states 0,4,8,9.'],
    ['All infected','Initial fraction 1; D=1','Recovery after one update and stable recovered state.'],
    ['Zero updates','steps=0; snapshots on','Return initial state; valid initial/final recording and gather.'],
    ['Allreduce','Uneven case, non-blocking, 8 ranks','Alternative collective preserves output.'],
    ['Invalid partition','2 ranks, 1 row','Nonzero exit with an explanatory configuration error.']
],[1.1,2.4,3.0])
par=p(f'The saved default report records {verification["passed_mpi_comparisons"]} successful MPI comparisons: seven cases times four rank counts times two modes gives 56, plus one Allreduce run. It also records successful model tests and rejection of the invalid partition. These are additional to the 38 benchmark-configuration comparisons. The tests provide evidence for the covered cases; they are not a mathematical proof for all possible inputs.')
note(par,'Project verification evidence, output/verification/verification.json and tests/test_model.py, current saved workspace records. The JSON report records 57 MPI comparisons, independent_model_tests=true and invalid_partition_rejected=true.')

h('Benchmark design and environment')
h('Controlled settings and retained evidence',2)
hw=bench['hardware']
table(['Property','Saved environment'],[
    ['CPU',hw['cpu']],['Physical / logical cores',f'{hw["physical_cores"]} / {hw["logical_cpus"]}'],
    ['RAM',f'{hw["ram_bytes"]:,} bytes (approximately {hw["ram_bytes"]/2**30:.2f} GiB)'],
    ['Operating system',hw['os']],['Python / NumPy',f'{hw["python"]} / {hw["numpy"]}'],
    ['MPI / binding','Microsoft MPI 10.0.12498.5 / mpi4py 4.1.2'],
    ['Measured workload','60 updates; seed 334; snapshots disabled; default statistics interval 5.'],
    ['Repetitions','One discarded warmup followed by five measured runs per configuration.']
],[1.65,4.85])
p('benchmark.py uses launch() and compare() from verify.py. run() builds either a serial command or an mpiexec command, passes repeat=5 and warmup=1, and reads result.json after completion. baseline() caches each measured serial reference by rows, columns and statistics interval. measure() checks equality before calculating speed-up and appending a record. Incremental JSON retains completed results if a later experiment fails.')
h('Strong scaling',2)
p('Strong scaling fixes the global grid and number of updates while increasing rank count. The default square sizes are 256, 512 and 1024, each tested with both modes on 1/2/4/8 ranks. This produces 24 configurations. At fixed R,C, local cell work shrinks approximately as RC/p, while an interior rank still exchanges two fixed-width rows per update.')
code('''
for n in args.sizes:
    for ranks in args.ranks:
        for mode in ('blocking', 'nonblocking'):
            measure('strong', n, n, ranks, mode, args.stats_every)
''')
h('Weak scaling and metric definitions',2)
p('Weak scaling fixes local geometry at 128 rows by 512 columns and grows global height with p. Global grids are 128 x 512, 256 x 512, 512 x 512 and 1024 x 512 for 1/2/4/8 ranks. Each rank owns 65,536 cells; the taller global job should ideally take the same time. There are eight weak configurations because both modes are tested.')
for text in ['Strong speed-up: S(p) = T_serial(N) / T_MPI(p,N)',
             'Strong efficiency: E(p) = S(p) / p',
             'Weak efficiency: E_weak(p) = T_MPI(1,N0) / T_MPI(p,p*N0)']:
    pp=p(text);pp.alignment=WD_ALIGN_PARAGRAPH.CENTER;pp.paragraph_format.keep_with_next=True
p('Efficiency expresses speed-up relative to an ideal scaling target; it is not measured CPU utilization. One-rank MPI speed-up need not be one because its reference is the true serial program. The CSV also retains same-size serial speed-up for weak jobs, but weak_efficiency is the appropriate field for the weak-scaling question. Each mode uses its own one-rank weak reference.')
h('Statistics-collection experiments',2)
p('Six additional configurations use the largest square grid and rank count in non-blocking mode, varying k=1/5/20 and Reduce/Allreduce. With 60 updates, these intervals produce 61, 13 and 4 population samples including the initial state. They test reporting resolution against collective/counting cost. This brings the total to 24+8+6=38 MPI configurations, plus the serial baseline groups.')
h('Important benchmark.py functions and reasons',2)
table(['Function / concept','Code behaviour','Why it is used here'],[
    ['run()','Build one serial or mpiexec command, request repeated runs, read result.json.','Use the same simulation settings and timing scope for comparable jobs.'],
    ['baseline()','Cache a serial measurement group by rows, columns and sampling interval.','Avoid redundant reference groups, while retaining an explicit same-work baseline.'],
    ['measure()','Run compare() before computing ratios and appending the record.','Prevent incorrect MPI outputs from being treated as successful speed-ups.'],
    ['Strong scaling','Fixed city, increasing rank count.','Measure how much faster the same scenario becomes.'],
    ['Weak scaling','Fixed cells per rank, growing global city.','Measure capacity growth under approximately constant local computation.'],
    ['Raw files, CSV/JSON and charts','Store every completed group and create readable summaries.','Allow reported ratios and conclusions to be traced to actual measurements.']
],[1.35,2.45,2.7])

h('Measured results and interpretation')
par=p('All tables and performance figures below are generated from the existing benchmark JSON rather than predicted timings. Raw repetition records and baseline paths are retained under output/benchmarks/runs. A saved-evidence audit checked distinct MPI run directories, five-run medians, checksums and speed-up calculations. No new benchmark was substituted while writing this report.')
note(par,'Project benchmark evidence, output/benchmarks/benchmark.json, benchmark.csv, RESULTS.md and runs/*/result.json, current saved workspace records. Measurements are single-host and retain per-run/per-rank evidence.')
h('Complete strong-scaling table',2)
strong=[r for r in records if r['experiment']=='strong']
table(['Grid','Mode','Ranks','Median s','Speed-up','Efficiency'],[
    [f'{r["rows"]} x {r["cols"]}',r['mode'],r['ranks'],f'{r["seconds"]:.6f}',f'{r["speedup"]:.3f}',f'{100*r["efficiency"]:.1f}%'] for r in strong
],[1.15,1.15,.7,1.1,1.1,1.1])
figure('strong_speedup.png','Strong speed-up uses the same-size true serial baseline. Solid lines are blocking; dashed lines are non-blocking.',5.0)
figure('strong_efficiency.png','Strong efficiency generally falls as rank count rises. Apparent values above 100% require careful interpretation.',5.0)
p('For 512 x 512, serial time was 0.275105 s. Blocking MPI took 0.102396 s on four ranks (2.687x, 67.2%) and 0.101888 s on eight (2.700x, 33.8%). Doubling the process count improved the median by only about 0.5%. Four ranks is therefore a reasonable initial resource choice for that measured case, rather than treating the largest p as automatically best.')
p('Non-blocking is not consistently superior. At 1024 x 1024 on four ranks it measured 0.683668 s against blocking at 0.706717 s; at eight ranks it measured 0.697820 s against blocking at 0.686077 s. These small differences require repeatability checks before claiming a stable ordering. Request/call overhead, split NumPy operations, exposed waits and MPI progress all affect the result.')
p('Some ratios exceed ideal linear speed-up: for example, the 512 x 512 two-rank blocking result is 2.143x. Improved cache locality is one possible contributor; changed CPU frequency, placement and measurement conditions are others. The timing data alone do not establish causation. Values above one at p=1 likewise reflect measured baseline/implementation differences and variability, not extra parallel hardware.')
h('Weak-scaling results',2)
weak=[r for r in records if r['experiment']=='weak']
table(['Global grid','Mode','Ranks','Median s','Weak efficiency'],[
    [f'{r["rows"]} x {r["cols"]}',r['mode'],r['ranks'],f'{r["seconds"]:.6f}',f'{100*r["weak_efficiency"]:.1f}%'] for r in weak
],[1.4,1.25,.65,1.15,2.05])
figure('weak_scaling.png','Weak scaling holds cells per rank and halo width constant. A flat runtime line and 100% weak efficiency are the ideal targets.')
p('Blocking runtime rose from 0.145175 s at one rank to 0.221905 s at eight ranks, giving 65.4% weak efficiency. Non-blocking rose from 0.157793 s to 0.200853 s, giving 78.6%. The growing final root gather, collective coordination and contention for shared host resources remain even though local cell count is fixed. The data show that proportional compute resources did not fully preserve runtime on this machine.')
h('Statistics intervals and phase evidence',2)
statistics=[r for r in records if r['experiment']=='statistics']
table(['k','Collective','Median s','Saved samples'],[
    [r['stats_every'],r['reduction'],f'{r["seconds"]:.6f}',61 if r['stats_every']==1 else 13 if r['stats_every']==5 else 4] for r in statistics
],[.65,1.7,1.65,2.5])
p('The recorded Reduce times were about 0.503 s at k=1, 0.481 s at k=5 and 0.484 s at k=20. Less frequent collection did not produce a strictly monotonic improvement. Allreduce was slower than Reduce in these particular measurements, but this is not a universal ordering guarantee. k=5 offers a useful starting balance of sampled resolution and observed overhead; final selection should be repeated on the demonstration machine.')
figure('phase_breakdown.png','Largest strong-scaling case on eight ranks. Each phase is a separate median from the slowest rank in each repetition; bar totals need not equal the median wall time.')
h('Experimental limitations and defensible claims',2)
p('Configuration groups run in a fixed order and serial baselines are cached. CPU affinity and frequency are not fixed. A matching 512 x 512, four-rank blocking job measured 0.102396 s in the strong group and 0.164081 s in the later weak group. A matching 1024 x 1024 eight-rank non-blocking k=5 Reduce job also differs across groups. This is direct evidence that execution conditions changed enough to affect comparisons. Laptop thermals, background activity and process placement are plausible influences, not diagnosed causes.')
p('Five-run medians do not remove systematic variation between groups. A stronger follow-up should interleave serial/MPI reference groups, vary configuration order, retain dispersion, and repeat under comparable power/temperature conditions. Current results support measured local observations and explain the need for those controls; they do not establish a universal optimal mode/rank count. All jobs used one host, so these curves do not establish inter-node scaling. The required MPICH/Open MPI lab environment should be measured separately from the Windows/MS-MPI development environment.')

h('Communication cost and design trade-offs')
p('For p>1, each of the p-1 internal interfaces carries one padded uint16 row in each direction per update. Total directed halo payload is therefore 2*(p-1)*(C+2)*2 bytes per step, excluding protocol overhead. An interior rank sends at most two rows and receives at most two. At p=1 there is no actual inter-rank halo payload, although the generic calls still use PROC_NULL.')
p('Local update work is O(RC/p) per step, and the two padded state buffers require approximately 4*(local_rows+2)*(C+2) bytes. IDs and NumPy masks/temporary arrays add memory. Root additionally holds the final grid; optional snapshots use O(number_of_frames*RC) category bytes before file compression. Increasing p at fixed global size lowers local work without shrinking the strip width, so communication and coordination become more prominent.')
table(['Decision','Benefit','Accepted cost / alternative'],[
    ['Horizontal strips','Simple contiguous rows and two neighbours.','Blocks may reduce surface/volume ratio at high p but require more neighbour and column handling.'],
    ['Double buffering','Deterministic synchronous semantics.','Two state arrays rather than in-place storage.'],
    ['Local deterministic initialization','No root initial-city scatter.','Pseudo-random rule must be explained and independently checked.'],
    ['Root Reduce for statistics','Only report owner receives totals.','Allreduce is needed for a future shared stopping decision.'],
    ['Gatherv at root','Straightforward required final output.','Root memory/collection becomes a scalability limit.'],
    ['Non-blocking option','Opportunity to compute during exchange.','More operations and buffer-lifetime reasoning; measured benefit is workload dependent.']
],[1.5,2.15,2.85])

h('Visualization and demonstration')
h('Snapshot-to-browser pipeline',2)
p('Simulation snapshots contain the fully gathered city, converted to category bytes 0/1/2. visualize.py reads snapshots.npz, history.csv and result.json, packs frame bytes as Base64 text, and embeds them in viewer_template.html. The generated viewer.html contains the data, CSS and JavaScript and can replay offline in a normal browser. It replays actual saved output; it does not run MPI or recompute infections.')
function('visualize.py','main')
p('The browser decodes Base64 to Uint8Array. For frame f and flattened cell n, bytes[f*cells+n] selects its category. Canvas pixels receive one of three RGB colours plus alpha=255. Population counters are computed from the displayed frame, while a separate canvas plots the CSV history and marks the selected timestep. The slider stores a frame index; data.steps[frame] gives the actual simulation timestep. Missing intermediate snapshots are not reconstructed.')
h('viewer_template.html: drawing and interaction',2)
code('''
// Expanded excerpt from the template for readability.
const bytes = Uint8Array.from(atob(data.frames), c => c.charCodeAt(0));
const cells = data.rows * data.cols;
const value = bytes[frame * cells + n];
const color = colors[value];
image.data.set([...color, 255], n * 4);
ctx.putImageData(image, 0, 0);
''')
p('HTML provides canvas elements, counters, the slider, buttons and run-details fields. CSS controls responsive layout and pixelated cell display. JavaScript draw() maps the selected frame to pixels, curve() plots the saved history, play() advances a frame at each interval, and stop() cancels the timer. Restart selects frame zero. Rank boundaries are drawn on top of the image, without modifying the frame bytes. The code fragment above combines the actual decoding and drawing expressions; it is an explanatory excerpt rather than a standalone program.')
table(['Concept in the visualization files','Why it is used here'],[
    ['Base64 embedded inside JSON','Carry numeric frame bytes inside a standalone HTML file that can be opened offline.'],
    ['Canvas and category colours','Draw many cells directly without creating an HTML element for each cell.'],
    ['Frame index plus saved timestep array','Allow sparse capture while displaying the correct simulation time.'],
    ['Browser timer and input callbacks','Provide playback, pause, speed selection and direct frame inspection after the computation ends.'],
    ['Saved history versus frame-derived counts','Plot the recorded epidemic curve and keep the current counters consistent with the selected frame.']
],[2.05,4.45])
p('Play/Pause uses a browser interval timer; Restart returns to frame zero. Playback speed changes viewing pace, not simulation parameters. Rank boundaries are white overlays from row_starts[1:] and do not alter stored frame values. The template includes responsive layout and run details. The replay generator ran and JavaScript syntax was checked; interactive browser behaviour still requires the normal local-browser check because the in-app browser rejected file URLs.')
figure('snapshots.png','Actual saved category snapshots from the demo. Blue-grey is susceptible, coral is infected and green is recovered. These are data plots, not browser screenshots.')
h('Five-minute presentation sequence',2)
table(['Time','Demonstration point'],[
    ['0:00-0:45','Explain S/I/R, synchronous time and row decomposition.'],
    ['0:45-1:45','Play the saved MPI city and toggle rank boundaries; identify a halo dependency.'],
    ['1:45-2:30','Show the saved verification report and matching outputs; distinguish checksum display from actual array comparison.'],
    ['2:30-3:45','Show scaling and explain the four-to-eight-rank plateau and non-blocking trade-off.'],
    ['3:45-5:00','Point to Sendrecv versus Irecv/Isend/Waitall and justify timing scope, sampling and reproducibility.']
],[1.1,5.4])

h('Installation and complete execution guide')
h('Current Windows machine',2)
p('run.ps1 is the convenience entry point. Its Task parameter is restricted to setup, demo, verify and benchmark. It changes to the script directory, selects the project-local interpreter and uses Invoke-Checked to stop when a child command returns a nonzero exit code. setup creates the virtual environment when missing and installs requirements; demo launches MPI then the replay generator; verify and benchmark delegate to the corresponding Python files.')
table(['Concept in run.ps1','Why it is used here'],[
    ['Validated task selection','Provide a small, predictable set of commands for the complete workflow.'],
    ['Project-local Python path','Avoid accidentally using a different Python installation with missing dependencies.'],
    ['Checked exit codes','Stop a workflow when an earlier simulation, verification or generation command fails.'],
    ['Sequential task orchestration','Keep computation, replay generation and evidence collection in an understandable order.']
],[2.0,4.5])
p('Open PowerShell and enter the project directory. The existing .venv and Microsoft MPI were used for the saved runs. The following tasks are executed sequentially; performance experiments should not compete with another compute-heavy test job.')
code(r'''
cd D:\8th\PDC\Lab\Terminal
powershell -NoProfile -ExecutionPolicy Bypass -File .\run.ps1 verify
powershell -NoProfile -ExecutionPolicy Bypass -File .\run.ps1 demo
Invoke-Item .\output\demo\viewer.html
powershell -NoProfile -ExecutionPolicy Bypass -File .\run.ps1 benchmark
Invoke-Item .\output\benchmarks\scaling.png
Get-Content .\output\benchmarks\RESULTS.md
''')
p('The demo task launches four non-blocking ranks on a 128 x 160 grid for 100 updates, records statistics every step, saves frames every two updates and builds viewer.html. Open that generated file, not viewer_template.html. The visualization is a post-run replay; it does not imply browser interaction is inside the MPI calculation. ExecutionPolicy Bypass applies to the launched PowerShell process, not a permanent machine setting.')
h('Individual algorithm commands',2)
code(r'''
.\.venv\Scripts\python.exe serial.py --rows 257 --cols 321 --steps 60 --output output/serial
mpiexec -n 4 .\.venv\Scripts\python.exe mpi_sim.py --rows 257 --cols 321 --steps 60 --mode blocking --trace --output output/blocking
mpiexec -n 4 .\.venv\Scripts\python.exe mpi_sim.py --rows 257 --cols 321 --steps 60 --mode nonblocking --trace --output output/nonblocking
.\.venv\Scripts\python.exe visualize.py output/demo
''')
p('The first three commands use the same model parameters and should produce the same final grid/counts/checksum. They do not capture snapshots by default. verify.py performs automated comparisons; a console checksum alone is only a quick check. To record another replay, add a positive --snapshot-every value to the simulation and pass that output directory to visualize.py.')
h('New Windows installation and lab Linux environment',2)
p('On another Windows machine, install Python and Microsoft MPI, copy the project, then run the setup task. requirements.txt supplies supported dependency ranges; requirements-lock.txt records the exact development Python packages.')
code(r'powershell -NoProfile -ExecutionPolicy Bypass -File .\run.ps1 setup')
p('The course handout specifies MPICH or Open MPI and recommends Linux/WSL2. The following is the documented Linux setup route; current saved measurements are Windows/MS-MPI evidence, so Linux verification and timing must be rerun rather than assumed.')
code('''
sudo apt-get update
sudo apt-get install -y python3-venv openmpi-bin libopenmpi-dev
python3 -m venv .venv-linux
source .venv-linux/bin/activate
python -m pip install -r requirements.txt
python verify.py
python benchmark.py
''')
p('If Open MPI requires an explicitly declared oversubscribed local launch, the Python harness accepts --mpi-args=--oversubscribe. Declare such a condition in the report. Multi-node execution additionally requires compatible MPI and accessible Python/project files on every host; it is not established by these single-host results.')
h('Output interpretation and common execution issues',2)
table(['Observation','Action / explanation'],[
    ['mpiexec not found','Ensure the MPI runtime is installed and its bin directory is available in the terminal PATH.'],
    ['NumPy or mpi4py import fails','Use .venv/Scripts/python.exe on Windows or activate the intended Linux environment.'],
    ['Too many ranks','Use no more ranks than global rows; inspect --trace ownership.'],
    ['No snapshots.npz','Run with --snapshot-every greater than zero before invoking visualize.py.'],
    ['Wrong browser file','Open output/<run>/viewer.html; viewer_template.html is only the unfilled template.'],
    ['MPI is slower on a small grid','Fixed communication and extra call costs may dominate; validate first, then inspect larger problems and phases.'],
    ['Different rank-count results','Inspect halo matches, global IDs, boundary cells and Gatherv displacements; run verify.py.']
],[1.55,4.95])

h('Limitations, improvements and conclusions')
p('The current model is deliberately simple: nearest-neighbour contact, uniform parameters, permanent recovered state and no calibrated epidemiological timescale. It demonstrates parallel/distributed computing rather than predicting a real epidemic. The integer mixing function supports reproducibility but is not validated here for demanding scientific random sampling.')
p('Implementation limits include one-row minimum ownership, a root final grid, optional root snapshot accumulation, strip rather than block decomposition, and single-host evidence. The captured HTML replay has not been interactively browser-verified in this environment. The default workload and toolkit run correctly in the saved Windows tests; Linux/cluster correctness and performance remain separate validation tasks.')
p('Useful next work is to improve experimental controls before adding features: interleave baselines, vary configuration order, report dispersion and repeat on the lab toolchain. Subsequent engineering options include two-dimensional blocks, measured MPI progress strategies, less frequent root collection and a globally agreed early-stop condition using Allreduce. Each change must preserve the reference model or clearly establish a revised baseline.')
p('The completed implementation demonstrates reproducible domain decomposition, safe blocking and non-blocking halo exchange, collective statistics, unequal-size assembly and evidence-based performance analysis. The largest recorded strong-scaling speed-up is approximately 2.70x, but the more important design finding is the plateau and the absence of a consistent non-blocking win. Correctness and clear timing qualifications are necessary to defend those observations.')

# Own page for proposed work, explicitly separated from completed contribution claims.
h('Proposed three-member work allocation').paragraph_format.page_break_before=True
p('This is the responsibility allocation selected for the group. It is a work plan, not an assertion that the listed work has already been completed independently by each member. Actual contributions should be recorded with dates and evidence before the group signs its submission.')
table(['Member and registration','Proposed responsibility','Expected explanation / evidence'],[
    ['SHAHMEER ALI QURESHI\nSP23-BCS-086','SIR rules, Config, initialization, model.py and the serial baseline.','Explain one timestep, integer state ages, reproducible draws, vectorized masks and serial timing. Review model/oracle evidence.'],
    ['M.Tayyab Amir\nSP23-BCS-066','MPI decomposition, blocking/non-blocking communication, collectives and final assembly.','Explain halo tags, memory ownership, Waitall, one-row handling, Reduce/Allreduce and Gatherv. Review rank traces.'],
    ['Wamiq Ejaz\nSP23-BCS-102','Verification, benchmark orchestration, result analysis and visualization.','Explain the test matrix, scaling metrics, experiment limits, output files, replay generation and presentation evidence.']
],[1.8,2.15,2.55])
p('Joint responsibilities: all three members review the complete code, agree model and interface choices, reproduce the tests, interpret the measurements, maintain the private repository, prepare the design note and practise the demonstration. Every member must be able to explain both the serial and MPI paths.')
p('Suggested integration checkpoints: (1) freeze the model and output schema; (2) reproduce serial/blocking equality; (3) validate non-blocking and awkward dimensions; (4) review raw benchmarks and limitations; (5) rehearse the complete run and viva.')

h('Viva preparation and debugging checklist').paragraph_format.page_break_before=True
qa=[
('Why use MPI for this problem?','The city can be decomposed into strips with separate memory ownership; messages supply only neighbour borders needed by the local stencil.'),
('Why are two state buffers necessary?','All updates must read time t and write time t+1. In-place writes could change another cell\'s input during the same timestep.'),
('How is an uneven grid divided?','Use q=R//p and rem=R%p; the first rem ranks get one extra row. Starts account for those earlier extras.'),
('What is a halo?','A local copy of a neighbour-owned border row. It is input for boundary updates, not owned population or output.'),
('Why Sendrecv rather than all ranks sending first?','The paired operation avoids the circular blocking send-first dependency when messages are correctly matched.'),
('What does PROC_NULL do?','It represents a missing outer neighbour; associated transfers are no-ops and receive buffers remain unchanged.'),
('Which non-blocking buffers are restricted?','Do not modify pending send buffers; do not access pending receive buffers until completion. Interior updates read safe old rows and write new.'),
('Why can non-blocking lose?','Useful progress may be limited, and request management plus separate interior/edge kernel calls add overhead.'),
('How is randomness rank independent?','Draws depend on global cell ID, timestep and seed, rather than how many draws a particular rank has consumed.'),
('When is Allreduce needed?','When every rank needs the global result, for example to agree that the global infected count is zero before stopping.'),
('Why Gatherv?','Unequal row ownership gives unequal element counts. Displacements place each rank\'s packed cells into the correct root position.'),
('How is correctness stronger than matching counts?','Full final age arrays are compared, together with histories and saved frames; equal totals can hide displaced infections.'),
('How is runtime aggregated?','Take each repetition\'s maximum rank elapsed time, then the median across measured repetitions. Warmups are discarded.'),
('What do strong and weak scaling ask?','Strong fixes global work and adds ranks; weak fixes local work and grows global work with ranks.'),
('Is efficiency CPU utilization?','No. Strong efficiency is observed speed-up divided by rank count; weak efficiency compares scaled-problem runtime with a one-rank base run.'),
('Can phase medians be added as an exact runtime?','No. Separate medians can come from different repetitions, and other loop overhead exists.'),
('Why are local timings not cluster claims?','A single laptop has different memory sharing, communication and resource contention from multiple hosts.'),
('What is the visualization showing?','A replay of real saved category grids. JavaScript draws frames; it does not execute MPI or change infection decisions.')]
for question,answer in qa:
    pp=p();rr=pp.add_run(question+' ');rr.bold=True;pp.add_run(answer)
h('Source-level debugging order',2)
bullets(['Trace a tiny scalar example and compare it with update_rows().',
         'Run one-rank MPI to isolate update/collection behaviour from neighbour transfers.',
         'Run 17 x 19 on four ranks with --trace and inspect cells on each split.',
         'Check UP/DOWN matching, PROC_NULL boundaries and global IDs.',
         'Compare the complete saved arrays before interpreting a checksum or speed-up.',
         'For non-blocking, identify the exact Waitall boundary and confirm single-row strips are not updated twice.'])

h('References and evidence index')
refs=[('Course project handout','CSC334_PDC_Final_Lab_Projects.docx, Project 4 and general submission rules. Local supplied source.',None),
      ('Course lab manual','CSC334_PDC_Lab_Manual_v3 (3).pdf, Labs 7-12. Local supplied source.',None),
      ('MPI for Python tutorial','Buffer/object API and vector collective reference.','https://mpi4py.github.io/mpi4py/stable/html/tutorial.html'),
      ('MPI standard, non-blocking communication','Version 4.1, section 4.7.','https://www.mpi-forum.org/docs/mpi-4.1/mpi41-report/node71.htm'),
      ('Chris Wellons, hash-prospector','Attribution for integer mixing constants used in random_words().','https://github.com/skeeto/hash-prospector'),
      ('Correctness evidence','output/verification/verification.json; tests/test_model.py; verify.py.',None),
      ('Performance evidence','output/benchmarks/benchmark.json, benchmark.csv, RESULTS.md and runs/*/result.json.',None),
      ('Replay evidence','output/demo/result.json, history.csv, snapshots.npz and generated viewer.html.',None),
      ('Environment and source','requirements.txt, requirements-lock.txt, README.md and current source files.',None)]
for title,description,url in refs:
    pp=p()
    if url:link(pp,title,url)
    else:pp.add_run(title).bold=True
    pp.add_run('. '+description)
p('Source attribution: the report describes the current generated implementation and saved workspace evidence. Adapted ideas and code should remain attributed in the source, and the group should follow its instructor\'s policy for acknowledging external or AI assistance. A private repository, actual member commit history and signed contribution log must reflect work actually performed; no such signatures or history are asserted here.')

# Organize the technical body file by file before the concepts/results discussion.
body=doc._element.body
elements=list(body)
final_sect=elements[-1]
chunks={};preface=[];current_name=None
for element in elements[:-1]:
    is_h1=False
    if element.tag==qn('w:p'):
        st=element.find('./'+qn('w:pPr')+'/'+qn('w:pStyle'))
        is_h1=st is not None and st.get(qn('w:val'))=='Heading1'
    if is_h1:
        current_name=''.join(element.itertext())
        # python-docx text nodes appear once in OOXML, unlike high-level itertext wrappers.
        current_name=''.join(element.xpath('.//w:t/text()'))
        chunks[current_name]=[]
    if current_name is None:preface.append(element)
    else:chunks[current_name].append(element)

def demote(elements):
    for element in elements:
        if element.tag!=qn('w:p'):continue
        st=element.find('./'+qn('w:pPr')+'/'+qn('w:pStyle'))
        if st is None or st.get(qn('w:val')) not in ('Heading1','Heading2'):continue
        old=int(st.get(qn('w:val'))[-1]);st.set(qn('w:val'),'Heading'+str(old+1))
        level=element.find('./'+qn('w:pPr')+'/'+qn('w:numPr')+'/'+qn('w:ilvl'))
        if level is not None:level.set(qn('w:val'),str(old))

def rename(elements,title):
    texts=elements[0].xpath('.//w:t')
    texts[0].text=title
    for tx in texts[1:]:tx.text=''

order=[
    'Project purpose and requirements',
    'Architecture and source files',
    'Simulation model and state representation',
    'Code walkthrough: model.py',
    'Code walkthrough: serial.py',
    'MPI ownership and blocking communication',
    'Non-blocking communication and overlap',
    'Collectives, final assembly and timing',
    'Shared CLI, metadata and output files',
    'Correctness and robustness evaluation',
    'Benchmark design and environment',
    'Visualization and demonstration',
    'Installation and complete execution guide',
    'Connection to the laboratory concepts',
    'Communication cost and design trade-offs',
    'Measured results and interpretation',
    'Limitations, improvements and conclusions',
    'Proposed three-member work allocation',
    'Viva preparation and debugging checklist',
    'References and evidence index',
    'Core source code'
]
rename(chunks['Simulation model and state representation'],'Code walkthrough: model.py')
rename(chunks['Code walkthrough: model.py'],'Update implementation and worked timestep')
demote(chunks['Code walkthrough: model.py'])
rename(chunks['MPI ownership and blocking communication'],'Code walkthrough: mpi_sim.py')
demote(chunks['Non-blocking communication and overlap'])
demote(chunks['Collectives, final assembly and timing'])
rename(chunks['Shared CLI, metadata and output files'],'Code walkthrough: support.py')
rename(chunks['Correctness and robustness evaluation'],'Code walkthrough: verify.py and model tests')
rename(chunks['Benchmark design and environment'],'Code walkthrough: benchmark.py')
rename(chunks['Visualization and demonstration'],'Code walkthrough: visualize.py and viewer_template.html')
rename(chunks['Installation and complete execution guide'],'Code walkthrough: run.ps1 and execution guide')
for element in list(body):body.remove(element)
for element in preface:body.append(element)
for name in order:
    if name not in chunks:
        raise ValueError(f'Missing section {name!r}; available sections: {list(chunks)}')
    for element in chunks[name]:body.append(element)
body.append(final_sect)
figure_index=0
import re
for paragraph in doc.paragraphs:
    if paragraph.style.name=='Report Caption' and paragraph.text.startswith('Figure '):
        figure_index+=1
        paragraph.text=re.sub(r'^Figure \d+\.',f'Figure {figure_index}.',paragraph.text)
all_text=''.join(body.xpath('.//w:t/text()'))
notes.sort(key=lambda item:all_text.index(item[0]))

# Native footnotes inserted via the supplied OOXML helper.
base=WORK/'report_base.docx'
doc.core_properties.title='Distributed Epidemic Simulation: City Grid with MPI'
doc.core_properties.subject='CSC-334 Project 4 detailed technical report'
doc.core_properties.author='SHAHMEER ALI QURESHI; M.Tayyab Amir; Wamiq Ejaz'
doc.core_properties.keywords='MPI, SIR, halo exchange, strong scaling, weak scaling, CSC-334'
doc.save(base)
skill=Path(r'C:/Users/Shadow/.codex/plugins/cache/openai-primary-runtime/documents/26.1218.11356/skills/documents')
sys.path.insert(0,str(skill/'scripts'))
from insert_note import insert_note
current=base
for i,(marker,text,label,url) in enumerate(notes):
    following=WORK/f'report_notes_{i+1}.docx'
    insert_note(str(current),str(following),'footnote',marker,text,link_text=label,link_url=url)
    current=following
# Reopen only to ensure note text styles inherit Times New Roman; keep footnote parts intact.
FINAL.write_bytes(current.read_bytes())
# Word fills the contents list and page numbers; without Word, open the file and press Ctrl+A, F9.
import subprocess
word_script = r'''
$w=New-Object -ComObject Word.Application; $w.Visible=$false; $w.DisplayAlerts=0
try { $d=$w.Documents.Open($env:REPORT_DOCX); $d.Fields.Update()|Out-Null
      foreach($t in $d.TablesOfContents){$t.Update()}
      "Word pages: $($d.ComputeStatistics(2))"; $d.Save()
      if($env:REPORT_PDF){$d.ExportAsFixedFormat($env:REPORT_PDF,17)}; $d.Close(0) } finally { $w.Quit() }
'''
import os
done=subprocess.run(['powershell','-NoProfile','-Command',word_script],env={**os.environ,'REPORT_DOCX':str(FINAL)},capture_output=True,text=True)
print(done.stdout.strip() or 'Contents not updated automatically: '+done.stderr.strip()[:300])
print('Built:',FINAL)
print('Native source footnotes:',len(notes))
print('Source words (approx):',sum(len(par.text.split()) for par in doc.paragraphs))
