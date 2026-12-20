param([ValidateSet('setup','demo','verify','benchmark')][string]$Task = 'demo')
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$projectPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
function Invoke-Checked {
    param([string]$Program, [string[]]$ProgramArguments)
    & $Program @ProgramArguments
    if ($LASTEXITCODE -ne 0) { throw "$Program failed with exit code $LASTEXITCODE" }
}
if ($Task -eq 'setup') {
    if (-not (Test-Path -LiteralPath $projectPython)) {
        Invoke-Checked -Program 'python' -ProgramArguments @('-m','venv','.venv')
    }
    Invoke-Checked -Program $projectPython -ProgramArguments @('-m','pip','install','-r','requirements.txt')
    Invoke-Checked -Program $projectPython -ProgramArguments @('-c','from mpi4py import MPI; print(MPI.Get_library_version())')
    exit 0
}
if (-not (Test-Path -LiteralPath $projectPython)) { throw 'Run .\run.ps1 setup first.' }
switch ($Task) {
    'demo' {
        Invoke-Checked -Program 'mpiexec' -ProgramArguments @('-n','4',$projectPython,'mpi_sim.py','--rows','128','--cols','160','--steps','100','--stats-every','1','--snapshot-every','2','--mode','nonblocking','--trace','--output','output/demo')
        Invoke-Checked -Program $projectPython -ProgramArguments @('visualize.py','output/demo')
        Write-Host "Open the replay: $PSScriptRoot\output\demo\viewer.html"
    }
    'verify' { Invoke-Checked -Program $projectPython -ProgramArguments @('verify.py') }
    'benchmark' { Invoke-Checked -Program $projectPython -ProgramArguments @('benchmark.py') }
}

