# AutoCAD COM: DXF -> DWG with retry (AutoCAD rejects calls while busy)
$ErrorActionPreference = "Continue"
$root = "C:\Users\xing2\Desktop\STM32-MPU6050-System - 副本\图纸\output"
$acad = New-Object -ComObject AutoCAD.Application
$acad.Visible = $false

foreach ($i in 1..4) {
    $base = Join-Path $root ("DQ-0" + $i)
    $dxf = $base + ".dxf"
    $dwg = $base + ".dwg"
    $doc = $null
    for ($k = 0; $k -lt 40 -and $null -eq $doc; $k++) {
        try { $doc = $acad.Documents.Open($dxf) }
        catch { Start-Sleep -Milliseconds 600 }
    }
    if ($null -eq $doc) { Write-Output ("OPEN FAILED " + $base); continue }
    Start-Sleep -Milliseconds 400
    $ok = $false
    for ($k = 0; $k -lt 40 -and -not $ok; $k++) {
        try { $doc.SaveAs($dwg); $ok = $true }
        catch { Start-Sleep -Milliseconds 600 }
    }
    if ($ok) { Write-Output ("DWG OK " + $base) } else { Write-Output ("SAVE FAILED " + $base) }
    try { $doc.Close($false) } catch { }
    Start-Sleep -Milliseconds 600
}
try { $acad.Quit() } catch { }
