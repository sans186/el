Write-Host "Running all tests..." -ForegroundColor Cyan
python -m unittest discover tests
if ($LASTEXITCODE -eq 0) {
    Write-Host "All tests passed!" -ForegroundColor Green
} else {
    Write-Host "Some tests failed." -ForegroundColor Red
}
