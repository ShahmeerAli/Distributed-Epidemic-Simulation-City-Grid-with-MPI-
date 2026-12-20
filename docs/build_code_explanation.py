"""Create a separate learning report; never rebuild the project report."""
from pathlib import Path
import ast
import hashlib
import json
import textwrap
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.section import WD_SECTION_START
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT

ROOT=Path(__file__).resolve().parents[1]
WORK=ROOT/'output/code_explanation_work'
OUT=ROOT/'output/report/CSC334_Code_Explanation_and_Concepts.docx'
WORK.mkdir(parents=True,exist_ok=True);OUT.parent.mkdir(parents=True,exist_ok=True)
original=ROOT/'output/report/CSC334_Project4_Detailed_Report.docx'
original_hash=hashlib.sha256(original.read_bytes()).hexdigest() if original.exists() else None
doc=Document()

def set_font(style,size):
    style.font.name='Times New Roman';style.font.size=Pt(size);style.font.color.rgb=RGBColor(0,0,0)
    fonts=style.element.get_or_add_rPr().get_or_add_rFonts()
    for key in ('ascii','hAnsi','eastAsia','cs'):fonts.set(qn('w:'+key),'Times New Roman')
    for key in ('asciiTheme','hAnsiTheme','eastAsiaTheme','cstheme'):fonts.attrib.pop(qn('w:'+key),None)
for style in doc.styles:
    if style.type in (1,2):set_font(style,12)
for name,size in [('Normal',12),('Title',18),('Subtitle',13),('Heading 1',15),('Heading 2',13),('Heading 3',12),('Header',9),('Footer',10)]:
    set_font(doc.styles[name],size)
normal=doc.styles['Normal'].paragraph_format
normal.line_spacing=1.1;normal.space_after=Pt(6);normal.widow_control=True
for name in ('Heading 1','Heading 2','Heading 3'):
    doc.styles[name].paragraph_format.keep_with_next=True
    doc.styles[name].paragraph_format.space_before=Pt(12)
    doc.styles[name].paragraph_format.space_after=Pt(6)
for name,size in [('Code Explanation',10),('Guide Table',10.5),('Source Locator',10),('Figure Caption',10)]:
    if name not in doc.styles:doc.styles.add_style(name,1)
    set_font(doc.styles[name],size)
doc.styles['Code Explanation'].paragraph_format.line_spacing=Pt(11.5)
doc.styles['Code Explanation'].paragraph_format.space_after=Pt(0)
doc.styles['Code Explanation'].paragraph_format.left_indent=Inches(.08)
doc.styles['Guide Table'].paragraph_format.line_spacing=1.0
doc.styles['Guide Table'].paragraph_format.space_after=Pt(3)
doc.styles['Source Locator'].paragraph_format.space_after=Pt(4)
doc.styles['Figure Caption'].paragraph_format.space_after=Pt(8)
for border in doc.styles['Title'].element.xpath('./w:pPr/w:pBdr/w:bottom'):border.set(qn('w:val'),'nil')
for s in doc.sections:
    s.page_width=Inches(8.5);s.page_height=Inches(11)
    s.top_margin=s.bottom_margin=s.left_margin=s.right_margin=Inches(1)
    s.header_distance=s.footer_distance=Inches(.45)

def p(text='',style=None):return doc.add_paragraph(text,style)
def h(text,level=1):return p(text,f'Heading {level}')
def boldlead(lead,text):
    par=p();par.add_run(lead+' ').bold=True;par.add_run(text);return par
def bullets(items):
    for text in items:p(text,'List Bullet')
def code(text,source=None):
    if source:p(source,'Source Locator')
    lines=textwrap.dedent(text).strip('\n').splitlines()
    for i,line in enumerate(lines):
        par=p(line or ' ','Code Explanation')
        if len(lines)<=10 and i<len(lines)-1:par.paragraph_format.keep_with_next=True
    p('').paragraph_format.space_after=Pt(2)
def excerpt(file,first,last):
    lines=(ROOT/file).read_text(encoding='utf-8').splitlines()
    code('\n'.join(lines[first-1:last]),f'Source: {file}, lines {first}-{last}.')
def func(file,name):
    src=(ROOT/file).read_text(encoding='utf-8');tree=ast.parse(src)
    node=next(n for n in ast.walk(tree) if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name==name)
    excerpt(file,node.lineno,node.end_lineno)
def table(headers,rows,widths=None):
    if widths is None:widths=[6.5/len(headers)]*len(headers)
    tab=doc.add_table(rows=1,cols=len(headers));tab.alignment=WD_TABLE_ALIGNMENT.CENTER;tab.autofit=False
    for c,w in zip(tab.columns,widths):c.width=Inches(w)
    for i,text in enumerate(headers):tab.rows[0].cells[i].text=str(text)
    for row in rows:
        cells=tab.add_row().cells
        for cell,text in zip(cells,row):cell.text=str(text)
    for i,row in enumerate(tab.rows):
        row._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'))
        if i==0:row._tr.get_or_add_trPr().append(OxmlElement('w:tblHeader'))
        for cell,w in zip(row.cells,widths):
            cell.width=Inches(w);cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.TOP
            prop=cell._tc.get_or_add_tcPr()
            borders=OxmlElement('w:tcBorders')
            for edge in ('top','left','bottom','right'):
                b=OxmlElement('w:'+edge);b.set(qn('w:val'),'single');b.set(qn('w:sz'),'4');b.set(qn('w:color'),'D9D9D9');borders.append(b)
            prop.append(borders)
            margin=OxmlElement('w:tcMar')
            for edge in ('top','bottom','left','right'):
                e=OxmlElement('w:'+edge);e.set(qn('w:w'),'65');e.set(qn('w:type'),'dxa');margin.append(e)
            prop.append(margin)
            if i==0:
                sh=OxmlElement('w:shd');sh.set(qn('w:fill'),'E9EDF1');prop.append(sh)
            for par in cell.paragraphs:
                par.style=doc.styles['Guide Table']
                if i==0:
                    par.paragraph_format.keep_with_next=True
                    for run in par.runs:run.bold=True
    p('').paragraph_format.space_after=Pt(2)
    return tab
figure_count=0
def figure(filename,caption):
    global figure_count
    path=ROOT/'output/report_work/assets'/filename
    if not path.exists():return
    figure_count+=1
    par=p();par.alignment=WD_ALIGN_PARAGRAPH.CENTER;par.paragraph_format.keep_with_next=True
    shape=par.add_run().add_picture(str(path),width=Inches(6.15));shape._inline.docPr.set('descr',caption)
    p(f'Figure {figure_count}. {caption}','Figure Caption')
def link(label,url):
    par=p();rid=par.part.relate_to(url,RT.HYPERLINK,is_external=True)
    hyp=OxmlElement('w:hyperlink');hyp.set(qn('r:id'),rid)
    run=OxmlElement('w:r');prop=OxmlElement('w:rPr');fonts=OxmlElement('w:rFonts')
    fonts.set(qn('w:ascii'),'Times New Roman');fonts.set(qn('w:hAnsi'),'Times New Roman');prop.append(fonts)
    u=OxmlElement('w:u');u.set(qn('w:val'),'single');prop.append(u);run.append(prop)
    t=OxmlElement('w:t');t.text=label;run.append(t);hyp.append(run);par._p.append(hyp)

# Preserve the user's names-and-registration-only cover requirement.
s=doc.sections[0];v=OxmlElement('w:vAlign');v.set(qn('w:val'),'center');s._sectPr.append(v)
for name,reg in [('SHAHMEER ALI QURESHI','SP23-BCS-086'),('M.Tayyab Amir','SP23-BCS-066'),('Wamiq Ejaz','SP23-BCS-102')]:
    par=p();par.alignment=WD_ALIGN_PARAGRAPH.CENTER;par.paragraph_format.space_after=Pt(4)
    run=par.add_run(name);run.bold=True;run.font.size=Pt(16)
    par=p(reg);par.alignment=WD_ALIGN_PARAGRAPH.CENTER;par.paragraph_format.space_after=Pt(25)
s=doc.add_section(WD_SECTION_START.NEW_PAGE)
for element in s._sectPr.findall(qn('w:vAlign')):s._sectPr.remove(element)
s.header.is_linked_to_previous=False;s.footer.is_linked_to_previous=False
s.header.paragraphs[0].text='Code Explanation and Concept Rationale';s.header.paragraphs[0].style='Header'
footer=s.footer.paragraphs[0];footer.alignment=WD_ALIGN_PARAGRAPH.CENTER
f=OxmlElement('w:fldSimple');f.set(qn('w:instr'),'PAGE');footer._p.append(f)
num=OxmlElement('w:pgNumType');num.set(qn('w:start'),'1');s._sectPr.append(num)

p('File-wise Code Explanation','Title')
p('Epidemic simulation with MPI: concepts and reasons for using them','Subtitle')
p('A separate learning report for the existing codebase')
p('Read this guide in three stages. Part I follows the source files and explains the important functions and statements. Part II defines the concepts, including blocking, non-blocking, Reduce, Allreduce and Gatherv. Part III connects each design decision to the exact requirement it solves in this simulation.')
p('Code excerpts are taken from the current project files. Short expanded or schematic fragments are labelled explicitly. This document focuses on understanding and defending the implementation; benchmark-result tables, contribution planning and the formal project write-up belong to the separate project report.')
p('Contents','Title')
par=p();field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'TOC \\o "1-2" \\h \\z \\u');par._p.append(field)
doc.add_page_break()

h('Part I: Explain the code file by file')
p('The program updates a city grid using susceptible-infected-recovered rules. Each step reads one complete current state and calculates the next. MPI divides the rows, but it must preserve the same decisions and final answer as the serial version. The browser later replays saved states.')
table(['Recommended reading order','File','Question answered'],[
    [1,'model.py','What happens to a cell in one timestep?'],
    [2,'serial.py','How are those rules repeated over the entire city?'],
    [3,'mpi_sim.py','How do processes divide and communicate the work?'],
    [4,'support.py','How are settings, timings and output files handled?'],
    [5,'tests/test_model.py and verify.py','How do we check that the calculations are correct?'],
    [6,'benchmark.py','How do we run comparable performance experiments?'],
    [7,'visualize.py and viewer_template.html','How are real saved frames displayed interactively?'],
    [8,'run.ps1 and requirements files','How is the complete program launched consistently?']
],[1.0,2.0,3.5])

h('model.py: the simulation rules',2)
boldlead('Role.','This module defines the disease-state representation, initialization, per-cell update, deterministic draws and helper operations. It does not communicate through MPI or write results.')
h('Config and the state encoding',3)
p('Config is a frozen dataclass. It groups the dimensions, number of updates, seed, transmission probability, infectious duration and recording intervals. Freezing prevents ordinary reassignment after creation. validate() rejects nonsensical ranges before the simulation allocates arrays. dictionary() uses asdict() to produce saveable metadata.')
table(['Field','Default','Meaning'],[
    ['rows, cols','256, 256','Global city dimensions.'],['steps','80','Number of updates, not number of recorded states.'],
    ['seed','334','Input to the deterministic scenario.'],['beta','0.28','Transmission probability per infected neighbour per step.'],
    ['recovery_steps','8','Number of infectious updates.'],['initial_infected','0.002','Per-cell probability of initial infection (0.2%).'],
    ['stats_every','1','Population-recording interval.'],['snapshot_every','0','Zero disables snapshots; positive values select a capture interval.']
],[1.35,.85,4.3])
p('A uint16 grid stores 0 for susceptible, 1..D for infection ages and D+1 for recovered, where D=recovery_steps. With D=8, age 2 is still infected and 9 is recovered. Initial infection is a probability, not an exact quota. The display categories are a different representation: 0=S, 1=I and 2=R.')
h('partition_rows(): decide ownership',3)
func('model.py','partition_rows')
p('divmod(rows,size) returns the integer quotient and remainder. Each rank gets the quotient, and the first remainder ranks get one extra row. In arithmetic, True contributes one and False contributes zero. starts gives the first global row for each rank. The function rejects more ranks than rows, so every rank has at least one owned row.')
p('For 17 rows across four ranks, counts=[5,4,4,4] and starts=[0,5,9,13]. This helper changes ownership only; it does not change infection rules.')
h('cell_ids(), random_words() and initial_grid()',3)
func('model.py','cell_ids')
p('Global ID equals global_row*cols+column. It stays attached to a cell even when another rank becomes its owner. NumPy arange creates the consecutive IDs and reshape arranges them into rows. The uint32 range is why configuration limits the total cell count to fewer than 2^32.')
p('random_words(ids,step,seed,salt) mixes those inputs into deterministic 32-bit integers using XOR, bit shifts and multiplication with wraparound. The same inputs give the same output. It stores no per-rank generator state. The hexadecimal mixing constants are attributed in the source; for the viva, understand the deterministic input mapping rather than memorizing constants. This educational hash-based choice is not a statistically validated scientific generator.')
func('model.py','initial_grid')
p('initial_grid() obtains IDs for either the whole city or one global strip, uses an initialization-specific salt, and compares draws with initial_infected*2^32. The Boolean comparison becomes a uint16 array: False becomes susceptible code 0 and True becomes infected age 1. The initial city can therefore be generated locally without a root scatter.')
h('infection_thresholds(): prepare infection decisions',3)
func('model.py','infection_thresholds')
p('If a susceptible cell has n infected neighbours, infection probability is 1-(1-beta)^n. Avoiding all n independent opportunities has probability (1-beta)^n. The function precomputes thresholds for n=0,1,2,3,4. Thresholds are uint64 because certainty needs the value 2^32; draws remain in 0..2^32-1. A draw below the selected threshold means infection.')
h('update_rows(): calculate the next state',3)
func('model.py','update_rows')
table(['Code element','What it does'],[
    ['first >= stop','Returns immediately for an empty row interval.'],
    ['center = old[first:stop,1:-1]','Selects the current cells; stop is excluded and side padding is omitted.'],
    ['Four shifted neighbour slices','Aligns north/south/west/east input with each centre cell.'],
    ['(neighbor > 0) & (neighbor <= D)','Identifies infectious neighbours; & is element-wise Boolean AND.'],
    ['out[:] = center','Writes every previous value into the destination region, avoiding stale outputs.'],
    ['out[infected] += 1','Ages currently infected cells, including recovery from D to D+1.'],
    ['ids[first-1:stop-1]','Adjusts for the padded grid: the ID array has no halo row.'],
    ['Final susceptible/draw mask','Sets newly infected cells to age 1; only old susceptible cells qualify.']
],[2.7,3.8])
p('Every read comes from old and every state write goes to new. Thus the order of calculating cells cannot let a newly infected cell transmit immediately. new is reused on later steps because all owned outputs are overwritten. Halos and outer columns are not counted or written as owned people.')
h('One update you can trace by hand',3)
p('Use D=3 and beta=1, so any susceptible cell with an infected neighbour is infected with certainty. The detailed state transition is:')
table(['Current grid','Next grid'],[['0  0  0\n0  1  0\n0  0  3','0  1  0\n1  2  1\n0  1  4']],[3.25,3.25])
p('The centre ages from 1 to 2. The bottom-right infectious cell becomes recovered code 4, but it still contributes transmission during this update because old contains age 3. The top-left cell remains susceptible: its neighbours were susceptible in old. Counts change from S/I/R=7/2/0 to 3/5/1.')
h('Reporting helpers',3)
table(['Function','Explanation'],[
    ['population_counts()','Counts zero codes as S, codes 1..D as I and the remaining valid cells as R. Callers pass only owned city cells.'],
    ['categories()','Creates the compact display encoding 0/1/2 without changing the detailed simulation array.'],
    ['sample_due()','Returns true for step zero, the final step, or a positive-interval sample. For 9 steps and interval 4, records 0,4,8,9.']
],[1.8,4.7])

h('serial.py: run the complete reference simulation',2)
boldlead('Role.','Apply the shared model over the whole city in one Python process. It supplies the actual serial baseline used by verification and speed-up calculations.')
h('Initialization and loop control',3)
excerpt('serial.py',9,18)
p('old and new are separate uint16 arrays with two extra rows and columns. The actual city occupies old[1:-1,1:-1]; the outer padding stays zero. Initial state, IDs and probability thresholds are prepared before timing. The serial process owns all rows, so cell_ids starts at global row zero.')
code('''
# Equivalent outline of the loop, with timing details omitted.
for step in range(config.steps + 1):
    record_counts_if_due(old, step)
    record_snapshot_if_due(old, step)
    if step < config.steps:
        update_rows(old, new, ids, 1, config.rows + 1,
                    step, config, thresholds)
        old, new = new, old
''','Explanatory outline of serial.py; record_* names summarize the actual blocks.')
p('Three requested updates produce observable states 0,1,2,3. The loop visits four states but the conditional allows exactly three updates. Sampling occurs before calculating the following state, so the history row for step t describes old at time t. The array-reference swap makes the calculated next state current without a full grid copy.')
h('Timing, return values and main()',3)
p('perf_counter() measures the loop, requested samples and final compact copy. Initialization and later file output are outside this timer. The function returns (grid,history,frames,frame_steps,metadata). Phase timers track compute, statistics and snapshots. The serial final-copy cost is in total elapsed time even though final_gather is stored as zero.')
p('main() builds the CLI, creates a validated Config, discards warmup results and calls simulate() for each measured repetition. Each call allocates and initializes a fresh city with the same seed. aggregate_runs() summarizes timings and save_result() writes output. The __name__ guard calls main() only when launched as a script, allowing tests to import simulate() safely.')

h('mpi_sim.py: distribute the same simulation',2)
boldlead('Role.','Replace whole-city ownership with one local row strip per process, exchange needed borders, combine statistics and assemble the final grid. The cell rules still come from model.py.')
h('Program entry and process identity',3)
p('mpiexec -n 4 starts four Python processes running the same script. from mpi4py import MPI provides the MPI interface. COMM_WORLD is their communicator, Get_rank() gives an index 0..3 and Get_size() gives 4. Each process has its own Python variables and arrays. Rank 0 computes its own strip as well as owning reports.')
p('main() parses the options, rejects invalid partitions and broadcasts the configuration from root with comm.bcast(). It executes the same warmup/repetition counts on every rank. Non-root simulate() calls return None after participating; only root aggregates returned output and writes files. Unexpected exceptions print a traceback and call Abort to avoid leaving peers blocked indefinitely.')
h('Local ownership, storage and neighbours',3)
excerpt('mpi_sim.py',30,44)
table(['Rank','Global rows','Owned count','Above / below'],[
    [0,'0-4',5,'PROC_NULL / 1'],[1,'5-8',4,'0 / 2'],[2,'9-12',4,'1 / 3'],[3,'13-16',4,'2 / PROC_NULL']
],[.55,1.5,1.0,3.45])
p('For the running 17x19 example, rank 1 allocates a 6x21 local array: four owned rows, two halos, 19 city columns and two padded columns. Local row 1 is global row 5; local row 4 is global row 8. Local rows 0 and 5 hold copies of global rows 4 and 9. Only these top/bottom interfaces cross ranks because each strip spans the full width.')
figure('decomposition.png','Global row ownership and the local halo layout for rank 1 in the 17x19 example.')
p('above and below use MPI.PROC_NULL at the outer city edges. Associated communication is a no-op; an outer receive buffer remains unchanged at zero. initial_grid(config,start_row,count) and cell_ids() generate only this rank\'s portion. No complete initial city is scattered from root.')
h('Blocking path: exchange_blocking()',3)
func('mpi_sim.py','exchange_blocking')
p('UP and DOWN are tags 11 and 12, naming travel direction. The first call sends the first owned row above and receives the lower neighbour\'s first row into the bottom halo. The second sends the last owned row below and receives the upper neighbour\'s last row into the top halo. Rank 1 therefore sends global row 5 to rank 0 and receives row 9 from rank 2, then sends row 8 to rank 2 and receives row 4 from rank 0.')
p('Sendrecv pairs a send and receive without requiring every rank to finish a separate blocking send before posting its receive. Correct matching still matters. On return, its receive data is ready and its send buffer can be reused. It is not a barrier for every rank. Full padded rows are sent because old[row,:] is contiguous; the two extra column values remain zero.')
p('After both calls finish, update_rows(...,1,count+1,...) calculates every owned row, then old and new are swapped. New current halos may be stale after a swap; the next exchange refreshes them before another update.')
h('Non-blocking path: start, calculate, wait, finish',3)
func('mpi_sim.py','exchange_start')
excerpt('mpi_sim.py',84,98)
p('Irecv and Isend return request objects. They initiate operations without requiring the entire transfer to complete before useful computation continues. The two receives target halo rows; the two sends read the first/last owned rows. Interior rows 2 through count-1 depend only on owned data, so they are calculated before Waitall. Boundary rows are calculated after Waitall has established completion.')
p('Communication uses old; computation writes new. Interior calculations can read active send buffers, but cannot modify them. Pending receive buffers must not be read or modified. Waitall completes all four requests before the boundary calculation and reuse. With two owned rows the interior interval is empty; with one row the count>1 guard prevents a duplicate boundary update.')
figure('overlap.png','Intended computation/communication overlap. Durations in this drawing are schematic.')
h('Population statistics and the final grid',3)
excerpt('mpi_sim.py',55,65)
p('Each local vector contains three counts from the owned interior. Reduce with SUM returns their element-wise totals on root; Allreduce returns the totals everywhere. Every rank executes the collective, but only root appends history. The current fixed-step run does not need all ranks to know totals; Allreduce is an optional experiment.')
code('''
# Root receive description, prepared before the loop.
element_counts = [n * config.cols for n in counts]
displacements = [n * config.cols for n in starts]
gather_buffer = [final, element_counts, displacements,
                 MPI.UNSIGNED_SHORT] if rank == 0 else None

# Every rank contributes only actual owned city cells.
comm.Gatherv(np.ascontiguousarray(old[1:-1, 1:-1]),
             gather_buffer, root=0)
''','Expressions from mpi_sim.py, grouped to show final assembly.')
p('For 17x19, element counts are [95,76,76,76] and displacements are [0,95,171,247]. The offsets count elements of the selected datatype, not bytes. np.ascontiguousarray packs a generally strided interior view after padded columns are excluded. Root allocates the full final array; all ranks, including root, contribute. Optional snapshots use the same gathering pattern.')
h('MPI timing and the return path',3)
code('''
comm.Barrier()
begin = MPI.Wtime()
# ... update loop, reporting and final Gatherv ...
local_elapsed = MPI.Wtime() - begin
elapsed = comm.reduce(local_elapsed, op=MPI.MAX, root=0)
''','Timing outline from mpi_sim.py.')
p('Barrier precedes timing so initialization is outside the measured loop. Every rank subtracts its own timestamps. MAX selects the slowest elapsed duration. Final packing/gather is included; subsequent timing-metadata gathering and file output are excluded. The code gathers every rank\'s phase record and selects the slowest rank\'s phases for that repetition. halo_post_wait records exposed posting/wait time; it is not total in-flight communication duration.')

h('support.py: settings, repeated runs and saved evidence',2)
boldlead('Role.','Supply one common interface for serial and MPI without implementing disease transitions or the simulation loop.')
h('parser() and config_from_args()',3)
p('parser() constructs an argparse parser; the caller invokes parse_args(). Integer and float options take defaults from Config. A model field such as recovery_steps appears as --recovery-steps and becomes args.recovery_steps in Python. output is a Path, repeat controls measured repetitions and warmup controls discarded preliminary runs. MPI mode adds validated mode/reduction choices and a Boolean --trace flag.')
func('support.py','config_from_args')
p('The dictionary comprehension takes only fields declared in Config; ** passes them as named constructor arguments. Execution options such as output and repeat stay in args. Type/choice checking belongs to argparse; meaningful model ranges belong to Config.validate().')
h('aggregate_runs()',3)
func('support.py','aggregate_runs')
p('result is the last measured run\'s five-item return tuple. result[-1] refers to its mutable metadata dictionary. runs retains every measured record; elapsed_seconds becomes the median. Phase medians are computed separately. For timings [0.10,0.11,0.12,0.13,0.40], the median is 0.12. Grids and histories are not averaged: the last measured output is saved. Top-level per_rank_timings/slowest_rank remain from that last repetition; raw runs retain the full sequence.')
h('hardware_info() and save_result()',3)
table(['Function or output','What happens'],[
    ['hardware_info()','Records CPU, physical/logical core counts, RAM, OS, Python and NumPy. Windows uses registry/native APIs; Linux uses system information. Unavailable fields may be null.'],
    ['final_grid.npy','Saves the detailed numeric grid with shape and dtype.'],
    ['history.csv','Saves headers and [step,S,I,R] rows.'],
    ['snapshots.npz','Optionally stacks category frames and stores their step numbers in one compressed file.'],
    ['Stale snapshot removal','Removes an older snapshots.npz when the new run captured no frames.'],
    ['result.json','Adds configuration, final counts, checksum and hardware to the timing metadata.']
],[1.65,4.85])
p('The checksum uses a canonical little-endian uint16 byte representation of the final grid. It is a quick output fingerprint, while verification compares actual arrays. save_result() executes after simulation timing; MPI invokes it only on root. The terminal displays a shorter summary, including just a checksum prefix.')

h('tests/test_model.py: check the shared rules independently',2)
boldlead('Role.','Catch a model bug that both serial and MPI could share, because both use update_rows().')
p('scalar_word() explicitly performs the same intended 32-bit mixing with Python integers and masks. oracle() builds a nested-list grid, updates one cell at a time using explicit bounds, and counts states with ordinary loops. It does not call the vectorized update function. Comparing it with serial simulate() checks a separate implementation of the intended rules.')
table(['Test method','What it establishes for the tested cases'],[
    ['test_vectorized_against_scalar_oracle','Final detailed arrays and histories match on 1x1, 1x9, 8x1 and 7x11, with beta=0,0.28,1.'],
    ['test_initialization_independent_of_partition','Joining locally generated strips gives the same initial grid as full-grid generation.'],
    ['test_partition_coverage_and_rejection','17 rows on 8 ranks has the expected starts/counts; more ranks than rows is rejected.'],
    ['test_zero_and_full_infection','No initial cases remain susceptible; fully infected cells recover; sampled population is conserved.'],
    ['test_hash_overflow_matches_python_modular_arithmetic','Selected extreme IDs, seed and timestep match the scalar modular-arithmetic reference.']
],[2.6,3.9])
p('This verifies implementation behaviour for selected cases, not the validity of the simplified epidemic assumptions as a real-world forecast or the statistical quality of the generator.')

h('verify.py: compare actual serial and MPI executions',2)
boldlead('Role.','Launch real jobs with identical model settings, then reject any candidate whose saved answers differ.')
h('launch() and compare()',3)
p('launch() uses subprocess.run with the project directory, captured output and a timeout. sys.executable keeps child Python programs in the same environment. A nonzero exit normally raises an error; expect_success=False permits the deliberately invalid test. Environment variables request one thread from common numerical libraries so ranks do not silently add an extra layer of library workers.')
func('verify.py','compare')
p('The first assertion compares every final cell and infection age, not merely counts or checksums. CSV text comparison checks matching sampled steps and S/I/R values. Snapshot comparison checks both selected times and every display category in captured frames. Different locations can have identical totals, so count-only verification would be weaker.')
h('main(): scenario matrix and expected failure',3)
p('main() first launches the independent unit tests, then runs seven serial scenarios. For each reference it launches blocking and non-blocking MPI on 1,2,4,8 ranks. One extra non-blocking Allreduce comparison makes 57 default MPI comparisons. An additional invalid test uses two ranks for one row and requires a nonzero exit plus an explanatory error. Only a fully successful run writes its success report.')
table(['Edge case','Reason for including it'],[
    ['17x19 uneven city','Find decomposition offsets, packing, halo and snapshot mistakes.'],
    ['8 rows on up to 8 ranks','Exercise one-row and two-row ownership with no interior overlap work.'],
    ['One-column city, beta=1','Stress horizontal bounds and certain neighbour transmission.'],
    ['beta=0','Check that no susceptible cells become infected while existing cases can recover.'],
    ['No initial infections; sparse history','Check absence of spontaneous infection and inclusion of the final irregular sample.'],
    ['All initially infected; D=1','Check the shortest infectious duration and stable recovered state.'],
    ['Zero updates','Check initial-state collection without an accidental update.']
],[2.05,4.45])

h('benchmark.py: automate comparable experiments',2)
boldlead('Role.','Orchestrate correctly matched serial/MPI measurements, compute ratios and preserve evidence. It reads internal simulation timings rather than timing Python process startup.')
h('run(), baseline() and measure()',3)
p('run() builds the serial or mpiexec command using common dimensions, steps, seed, sampling interval, one warmup and at least five measured repeats. It gives each experiment a distinct directory and reads result.json. baseline() caches a serial measurement group keyed by rows, columns and interval. measure() calls compare() before calculating speedup and efficiency, then stores timings, phases, checksum and raw-result paths.')
code('''
speedup = serial['elapsed_seconds'] / result['elapsed_seconds']
efficiency = speedup / ranks
''','Equivalent expressions from benchmark.py measure().')
h('Strong-scaling loop',3)
code('''
for n in args.sizes:
    for ranks in args.ranks:
        for mode in ('blocking', 'nonblocking'):
            measure('strong', n, n, ranks, mode, args.stats_every)
''','Source: benchmark.py strong-scaling experiment loop.')
p('The global square city is fixed within each series. Default sizes are 256,512,1024, ranks are 1,2,4,8, and both communication modes run: 24 configurations. The number of updates remains fixed, so local work shrinks as ranks are added.')
h('Weak-scaling loop and statistics experiment',3)
code('''
for ranks in args.ranks:
    for mode in ('blocking', 'nonblocking'):
        measure('weak', args.weak_rows * ranks, args.weak_cols,
                ranks, mode, args.stats_every)
''','Source expressions from benchmark.py, line-wrapped for reading.')
p('Default weak geometry is 128 owned rows by 512 columns per rank, giving global grids 128x512,256x512,512x512,1024x512. Each mode compares its scaled run with its own one-rank MPI base runtime. Six more experiments vary statistics intervals 1/5/20 and Reduce/Allreduce on the largest grid/rank count. This totals 38 MPI configurations plus serial reference groups.')
p('plots() filters records into strong speed-up/efficiency curves, weak runtime curves and phase bars. main() writes CSV, JSON and readable results. Fixed group order and cached serial references can be affected by changing machine conditions; a ratio is an observation, not proof of a universal optimum. This guide explains the method; the separate project report contains measured result tables.')

h('visualize.py: build the replay file',2)
boldlead('Role.','Convert existing snapshots and metadata into a standalone HTML replay after the simulation has finished.')
p('The positional directory argument selects a run folder. main() loads result.json, the frames/steps arrays from snapshots.npz and the CSV history. It records rows/columns, frame bytes, internal rank starts and run metadata in one payload. Base64 converts binary category bytes into text that can be embedded in JSON.')
code('''
payload = {
    'rows': int(frames.shape[1]),
    'cols': int(frames.shape[2]),
    'steps': steps,
    'frames': base64.b64encode(frames.tobytes()).decode('ascii'),
    'boundaries': metadata.get('row_starts', [0])[1:],
    'meta': metadata,
    'history': history
}
''','Explanatory expansion of visualize.py payload; history denotes the CSV rows read there.')
p('row_starts[1:] removes the initial outer boundary at zero. Path(__file__).with_name() locates the template beside the Python file. JSON replaces its /*SIMULATION_DATA*/null marker; less-than characters are escaped so embedded text cannot accidentally close the script. The generated viewer.html contains its own data and code. Capturing snapshots requires a positive snapshot interval before this script is run.')

h('viewer_template.html: draw and control saved frames',2)
boldlead('Role.','Provide the browser layout and playback interface. It displays saved categories; it does not recalculate infections or run MPI.')
table(['Layer','Code responsibility'],[
    ['HTML','Defines grid/curve canvases, Play, Restart, slider, speed selector, boundary toggle, counters and run details.'],
    ['CSS','Sets layout, responsive sizing, colours and crisp pixelated cell rendering.'],
    ['JavaScript','Decodes data, draws a selected frame, plots history and responds to user input.']
],[1.0,5.5])
code('''
const bytes = Uint8Array.from(atob(data.frames), c => c.charCodeAt(0));
const cells = data.rows * data.cols;
const value = bytes[frame * cells + n];
const color = colors[value];
image.data.set([...color, 255], n * 4);
''','Expanded decoding and pixel expressions from viewer_template.html.')
p('All frames are flattened consecutively. frame*cells+n selects cell n of a saved frame. colors[0/1/2] supplies susceptible/infected/recovered RGB values. A canvas pixel requires RGBA, so it uses four bytes and alpha=255. draw() fills ImageData, displays it and counts the categories in that frame. Boundary lines are an overlay, leaving the underlying frame unchanged.')
p('curve() plots the complete saved CSV history and places a vertical cursor at data.steps[frame]. The slider stores a frame index, not a timestep: with captures every two steps, index 3 represents timestep 6. play() uses setInterval to advance saved frames, stop() clears it, and Restart returns to frame zero. Speed changes viewing pace, not the model. Missing intermediate frames are not invented.')

h('run.ps1 and dependency files: launch consistently',2)
boldlead('Role.','Give the user a short set of checked commands for setup, simulation/replay, correctness and performance.')
excerpt('run.ps1',1,9)
p('ValidateSet restricts Task to setup,demo,verify,benchmark. $PSScriptRoot locates the project independently of the terminal\'s previous directory. The script explicitly selects .venv/Scripts/python.exe. Invoke-Checked launches a program with argument-list expansion and throws when its exit code is nonzero.')
p('setup creates a virtual environment if absent and installs requirements. demo launches four non-blocking ranks, saves frames and runs visualize.py. verify and benchmark delegate to their respective Python programs. requirements.txt contains supported package ranges, while requirements-lock.txt records the exact environment packages. README.md and docs files explain usage; they are not simulation entry points.')
code(r'''
cd D:\8th\PDC\Lab\Terminal
powershell -NoProfile -ExecutionPolicy Bypass -File .\run.ps1 demo
Invoke-Item .\output\demo\viewer.html
''','Convenience workflow to connect the launcher, MPI simulation and replay generator.')

h('Part II: Explain the computing concepts')
p('These definitions separate the general meaning of each concept from the code that uses it. Part III then explains why the project chooses each one.')

h('Processes, ranks, communicators and SPMD',2)
p('A process has its own address space. MPI ranks are process identifiers within a communicator, not identifiers of CPU cores. COMM_WORLD groups the launched participants; Get_size() returns that group\'s size. SPMD means one program operating on different data: every process runs mpi_sim.py, but rank determines ownership. Running four ranks does not itself create four physical machines. On one host, processes still communicate explicitly rather than sharing Python arrays.')

h('Domain decomposition, halos and double buffering',2)
p('Domain decomposition assigns disjoint pieces of the problem to workers. Horizontal strips make owned cells contiguous by row. A halo or ghost row is a local copy of neighbour-owned data used to calculate cells adjacent to the split. It is not additional owned population. Double buffering separates current input from next-state output, enforcing synchronous updates even if ranks or row blocks are calculated in different orders.')

h('Blocking communication and Sendrecv',2)
p('A blocking call may prevent the caller continuing until its required local completion conditions are satisfied. This does not mean all ranks execute sequentially. A completed receive makes its data usable; a completed send makes its buffer reusable. A send completing does not establish that the receiving application has processed the message. Sendrecv expresses a send and receive together, avoiding the particular circular ordering problem where all ranks wait inside separate sends before posting receives. Correct peers, tags, communicator and compatible data are still essential.')
p('Small-message buffering can make a bad send-first pattern appear to work. Correctness should not depend on that buffering. Sendrecv in this project exchanges two row directions through two matched calls; it is not an all-rank barrier.')

h('Non-blocking communication, requests and Waitall',2)
p('Isend and Irecv initiate communication and return requests. Completion may happen before or after subsequent application work; initiation alone does not establish readiness. Waitall waits for every listed request to complete. Between initiation and completion, the application must preserve the buffers: do not modify a send buffer, and do not read or modify a receive buffer. Reading an active send buffer is permitted.')
table(['Step','Communication state','Safe calculation'],[
    ['Post receives/sends','Halo data may be incomplete; outgoing rows may still be in use.','Compute only owned interior cells into a different output array.'],
    ['Waitall returns','Incoming halos are ready and outgoing buffers are reusable.','Compute owned boundary cells.'],
    ['Swap buffers','All required values for the next state have been calculated.','Proceed to the next timestep and refresh halos again.']
],[1.15,2.65,2.7])
p('Overlap is possible only when independent work exists and the implementation/system can make communication progress during it. It is not guaranteed by the I prefix. Very small strips leave no interior work; extra calls can outweigh any saved wait. Our exposed post/wait phase is therefore not a measurement of the entire transfer lifetime.')

h('Collective participation, Barrier and broadcast',2)
p('A collective describes an operation involving the communicator\'s participants. Ranks must call matching collectives in a compatible order. Putting Reduce inside a branch executed only by root would omit required participants. A collective need not provide the full synchronization semantics of Barrier. Barrier explicitly waits until every rank has entered it. Broadcast distributes the root\'s value to every participant; in this code, lowercase bcast transfers the small Python Config object.')

h('Reduce: combine values on one root',2)
p('Reduce takes a contribution from every rank and applies an operation element by element, returning the combined result to one root. With SUM and local vectors [70,20,5], [50,20,6], [60,10,6] and [40,30,6], root receives [220,80,23]. Other ranks do not receive a valid total. SUM, MAX and MIN are different reduction operations; the appropriate one depends on the question.')
code('''
comm.Reduce(local,
            total if rank == 0 else None,
            op=MPI.SUM, root=0)
''','Population-reduction expression from mpi_sim.py, reformatted.')
p('A reduction is mathematical combination. It does not preserve every rank\'s separate vector for later inspection. This is why it is suitable for totals but cannot assemble a detailed city grid.')

h('Allreduce: combine values and return the total everywhere',2)
p('Allreduce applies the same reduction but supplies the result to every participating rank. With the same four vectors, all ranks receive [220,80,23]. There is no root argument. Conceptually it provides a reduction plus distribution, although MPI may implement a more efficient combined algorithm. It is useful when all workers need the global value to make the same decision.')
code('comm.Allreduce(local, total, op=MPI.SUM)','Population Allreduce from mpi_sim.py.')
p('For this fixed-step program, only root reports populations, so Allreduce is optional. A globally agreed early stop when infected=0 would be a reason for every rank to know the total. Allreduce and Reduce can preserve identical model results; the distinction is who receives information and what communication work is needed.')

h('Gather, Gatherv and contiguous buffers',2)
p('Gather collects separate pieces rather than adding them. Its usual equal-count form expects the same number of elements from each rank. Gatherv permits different counts and destination displacements. It is needed for strips containing different numbers of rows. The root receive description uses offsets measured in datatype elements. Non-root ranks still call the operation but do not supply the full destination array.')
table(['Rank','Owned rows','Cells sent (19 columns)','Root element offset'],[
    [0,5,95,0],[1,4,76,95],[2,4,76,171],[3,4,76,247]
],[.6,1.2,2.4,2.3])
p('An array view can have gaps in memory. The interior old[1:-1,1:-1] generally skips padded columns between rows. Packing it with ascontiguousarray makes the payload continuous. This allows a straightforward uint16 transfer while excluding duplicated halos. The resulting complete grid has 17*19=323 values.')

h('Object communication versus NumPy buffer communication',2)
p('mpi4py lowercase operations such as bcast, gather and reduce conveniently communicate Python objects, with serialization overhead. Uppercase Sendrecv, Irecv, Isend, Reduce, Allreduce and Gatherv work with numeric buffers. In our code, NumPy provides buffer storage and basic datatypes can be inferred; Gatherv explicitly names the receive datatype. The choice follows the data: small Config/dictionary metadata versus repeated numerical rows and count arrays.')

h('Wall time, maximum-rank time and repeated-run medians',2)
p('Wall time is elapsed clock duration, including waiting, rather than just CPU instruction time. Each rank measures its own duration with Wtime. The maximum is the useful job-level measure because a slow participant limits completion. With durations [0.10,0.11,0.15,0.12], report 0.15 seconds for that repetition, not their average. MAX here is a second use of reduction, distinct from SUM for population counts.')
p('Across repeated fresh scenarios, the reported value is median(maximum-rank duration for each repetition). Warmup outputs are discarded. Initialization/imports and disk output are excluded in both implementations; updates, sampled counts, requested snapshots and final collection/copy are included. Separate phase medians need not sum to the median runtime. A median limits the influence of isolated outliers but does not remove fixed-order, frequency or temperature bias.')

h('Strong scaling, weak scaling, speed-up and efficiency',2)
p('Strong scaling asks how quickly the same fixed problem can be solved as p increases. S=T_serial(N)/T_MPI(p,N), and E=S/p. For a hypothetical serial time of 1.0 second and four-rank time of 0.4 seconds, S=2.5 and E=62.5%. Efficiency is a ratio against ideal scaling, not a CPU-utilization reading. The true serial reference differs from MPI with one rank.')
p('Weak scaling grows N proportionally to p while keeping cells per rank approximately constant. Here, width and owned-row count are fixed, while global height grows. Its target is flat runtime, and E_weak=T_MPI(1,N0)/T_MPI(p,p*N0). A growing final root gather and collective overhead can reduce weak efficiency even with constant local cell work. These formulas answer different questions, so the CSV stores weak_efficiency separately.')

h('Reproducibility, assertions and output representations',2)
p('Reproducibility means the same configured scenario is attached to the same global cells across decompositions. A per-rank random stream changes which draws a cell sees when rank count changes. A cell/time-based draw avoids that ownership dependency. Exact assertions compare final integer values and sampled output, while a separate scalar oracle tests the shared vectorized rules.')
p('NumPy files preserve numeric shape and dtype, CSV provides readable rows, and JSON stores structured settings/timings. Base64 encodes frame bytes as text for offline HTML; it is not compression. Raw detailed ages and compact display categories serve different consumers. A checksum provides a quick fingerprint, while actual array equality is the verification criterion.')

h('Part III: Why these concepts are used here')
p('The choices below follow from the city-grid workload and its correctness requirements. These reasons should be connected to specific code locations in the viva, rather than recited as isolated MPI definitions.')

h('Map the requirement to the implementation choice',2)
table(['Requirement in this simulation','Chosen concept and location','Why this is a suitable choice'],[
    ['Keep one set of rules across implementations','Shared model.py and Config','Avoid serial/MPI rule drift; a scalar oracle checks the shared rule implementation.'],
    ['Calculate a next state simultaneously','old/new buffers in both simulate() functions','Every cell reads the same old timestep; update order cannot accelerate transmission.'],
    ['Split work with an awkward row count','partition_rows()','Distribute remainder rows instead of losing them or imposing divisibility.'],
    ['Read a neighbour across a rank split','Two halo rows in mpi_sim.py','Transfer only the required adjacent rows rather than the entire city every step.'],
    ['Create a simple safe communication reference','exchange_blocking() with Sendrecv','Avoid send-first deadlock dependencies while keeping the update order easy to trace.'],
    ['Try to hide transfer delay','Irecv/Isend plus interior update','The interior has no incoming-halo dependency, giving useful work before completion.'],
    ['Know when buffers and halos are safe','Waitall','Establish completion before boundary reads and buffer reuse.'],
    ['Keep identical rules on all ranks','bcast(Config)','Broadcast small configuration; generate the deterministic initial grid locally.'],
    ['Report S/I/R on root','Reduce(SUM)','Three totals are sufficient; collecting every local vector or returning totals everywhere is unnecessary.'],
    ['Explore a future shared stop decision','Optional Allreduce(SUM)','Every rank can inspect the same global infected count before a coordinated exit.'],
    ['Save the complete unequal-strip city','Gatherv with counts/displacements','Preserve every cell at its correct global position and exclude halos.'],
    ['Measure the parallel bottleneck','Barrier, Wtime and reduce(MAX)','Exclude initialization and retain the slowest participant rather than averaging away imbalance.'],
    ['Make results defensible','Independent oracle, full arrays and repeated medians','Check correctness separately from performance and retain the evidence behind the timing summary.'],
    ['Show the decomposition clearly','Saved snapshots and browser canvas','Explain real output without including browser playback in the timed simulation.']
],[1.7,2.0,2.8])

h('Trace one boundary cell from start to finish',2)
p('Choose global row 5, column c in the 17x19, four-rank example. Rank 1 owns it at local row 1. Its north input is global row 4, owned by rank 0. Rank 0 sends its last row DOWN; rank 1 receives it into local halo row 0. The other neighbour values are already within rank 1\'s owned strip or fixed side padding.')
p('In blocking mode, rank 1 waits for the two Sendrecv exchanges, then computes all owned cells. In non-blocking mode it first computes rows 2 and 3 into new, completes the requests with Waitall, then calculates local row 1 using the received north value. The same global ID, seed, timestep and old neighbours produce the same infection decision in both modes. Reduce later counts the resulting owned state; Gatherv places that cell at its row-major global position.')

h('What would go wrong if we changed the design carelessly?',2)
table(['Change','Expected consequence'],[
    ['Update old in place','Later cells can see earlier new values, changing synchronous semantics.'],
    ['Seed an independent generator by rank','Changing p changes the scenario rather than just its ownership.'],
    ['Skip a halo direction','Cells adjacent to one rank boundary use missing or stale neighbour data.'],
    ['Calculate boundary cells before receives complete','The code may read incomplete halos and become timing dependent.'],
    ['Modify a pending Isend buffer','MPI may transmit values being changed by the application.'],
    ['Put Reduce inside if rank==0','Other ranks do not participate in the required collective.'],
    ['Use equal-count Gather on unequal strips','The receive layout no longer matches the rank payload sizes.'],
    ['Count halos as owned population','Shared border copies duplicate people in global totals.'],
    ['Treat replay speed as simulation speed','Browser interval settings are confused with measured MPI computation.'],
    ['Use median phase sum as exact wall time','Separate summaries and omitted loop overhead are mistaken for one actual timeline.']
],[2.35,4.15])

h('Design alternatives and how to justify the current choice',2)
p('Strips trade a simple two-neighbour layout for a surface/volume limit at high rank counts. Two-dimensional blocks are a possible future alternative, but require more neighbours and column handling. Reduce fits root-only reporting; Allreduce would fit shared global decisions. The blocking version is easier to reason about, while non-blocking earns its complexity only when a measured overlap benefit is repeatable. Global cells and deterministic rules make local initialization preferable to distributing an entire initial city from root.')
p('Root gathering is adequate for the assignment and replay, but it becomes a memory/communication limit for very large grids. Frequent statistics give a finer curve at additional counting/collective cost. Snapshot capture is enabled for demonstration and disabled for the default benchmarks. A one-host run validates local process communication; it does not establish cluster performance. These are practical trade-offs to explain, not claims that one MPI operation is always superior.')

h('Short viva explanations',2)
for lead,text in [
    ('Blocking:','We exchange both halo directions with Sendrecv before updating all owned rows.'),
    ('Non-blocking:','We post Irecv/Isend, compute only independent interior rows, wait for all requests, then update boundaries.'),
    ('Reduce:','We sum three local counts and deliver the global totals only to root, where the report is written.'),
    ('Allreduce:','It returns the same totals to every rank; it is optional here and useful for a future global stopping decision.'),
    ('Gatherv:','It assembles variable-sized owned strips at their correct offsets, preserving the complete city without halos.'),
    ('Correctness:','We test the shared rules with a scalar oracle and compare actual serial/MPI grids, histories and snapshots.'),
    ('Timing:','We take each repetition\'s slowest-rank elapsed duration, then the median across measured repetitions with a matched serial scope.')]:
    boldlead(lead,text)

h('Source and reading notes',2)
p('Primary source: the project\'s current model.py, serial.py, mpi_sim.py, support.py, verify.py, tests/test_model.py, benchmark.py, visualize.py, viewer_template.html and run.ps1. Line locators refer to the code read when this guide was built; later source edits may move them. Laboratory connection: CSC334_PDC_Lab_Manual_v3 (3).pdf, Labs 7-12. Existing detailed explanations and measurements remain in the separate project report.')
link('mpi4py tutorial: object/buffer APIs and vector collectives','https://mpi4py.github.io/mpi4py/stable/html/tutorial.html')
link('MPI standard: non-blocking communication and overlap semantics','https://www.mpi-forum.org/docs/mpi-4.1/mpi41-report/node71.htm')
link('Chris Wellons, hash-prospector: mixing constants attributed in model.py','https://github.com/skeeto/hash-prospector')

doc.core_properties.title='File-wise Code Explanation: MPI Epidemic Simulation'
doc.core_properties.subject='Separate code walkthrough, computing concepts and reasons for their use'
doc.core_properties.author='SHAHMEER ALI QURESHI; M.Tayyab Amir; Wamiq Ejaz'
doc.save(OUT)
assert original_hash is None or hashlib.sha256(original.read_bytes()).hexdigest()==original_hash
(WORK/'project_report_preservation.json').write_text(json.dumps({'path':str(original),'sha256_before':original_hash,'sha256_after':hashlib.sha256(original.read_bytes()).hexdigest() if original.exists() else None},indent=2),encoding='utf-8')
print('Created separate guide:',OUT)
print('Original project report unchanged:',True)
print('Approximate paragraph words:',sum(len(par.text.split()) for par in doc.paragraphs))
