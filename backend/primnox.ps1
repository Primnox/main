# primnox: the terminal client for Primnox (backend\primnox2\cli.py).
# PowerShell prefers this over primnox.cmd, which matters for Ctrl+C: through
# a .cmd, cmd.exe asks "Terminate batch job (Y/N)?" after every interrupt.
# -I keeps the current directory and PYTHONPATH off sys.path.
$python = Join-Path $PSScriptRoot 'venv\Scripts\python.exe'
$boot = "import sys; sys.path.insert(0, r'$PSScriptRoot'); from primnox2.cli import main; sys.exit(main())"
if ($MyInvocation.ExpectingInput) {
    $input | & $python -I -c $boot @args
} else {
    & $python -I -c $boot @args
}
exit $LASTEXITCODE
