# AutoCAD COM: DWG -> A3 PDF at 1:1, monochrome, with retries
$ErrorActionPreference = "Continue"
$root = "C:\Users\xing2\Desktop\STM32-MPU6050-System - 副本\图纸\output"
$outDir = Join-Path $root "print"
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
$acad = New-Object -ComObject AutoCAD.Application
$acad.Visible = $false

foreach ($i in 1..4) {
    $base = Join-Path $root ("DQ-0" + $i)
    $dwg = $base + ".dwg"
    $pdf = Join-Path $outDir ("DQ-0" + $i + ".pdf")
    $doc = $null
    for ($k = 0; $k -lt 40 -and $null -eq $doc; $k++) {
        try { $doc = $acad.Documents.Open($dwg) } catch { Start-Sleep -Milliseconds 600 }
    }
    if ($null -eq $doc) { Write-Output ("OPEN FAILED " + $dwg); continue }
    Start-Sleep -Milliseconds 400
    $ok = $false
    for ($k = 0; $k -lt 40 -and -not $ok; $k++) {
        try {
            $lay = $doc.ActiveLayout
            $lay.ConfigName = "DWG To PDF.pc3"
            $lay.CanonicalMediaName = "ISO_A3_(420.00_x_297.00_MM)"
            $lay.PlotType = 1
            $lay.CenterPlot = $true
            $lay.PlotWithPlotStyles = $true
            $lay.StyleSheet = "monochrome.ctb"
            $lay.SetCustomScale(1.0, 1.0)
            $doc.Plot.PlotToFile($pdf, "DWG To PDF.pc3")
            $ok = $true
        } catch { Start-Sleep -Milliseconds 700 }
    }
    if ($ok) { Write-Output ("PDF OK " + $pdf) } else { Write-Output ("PDF FAILED " + $dwg) }
    try { $doc.Close($false) } catch { }
    Start-Sleep -Milliseconds 600
}
try { $acad.Quit() } catch { }
