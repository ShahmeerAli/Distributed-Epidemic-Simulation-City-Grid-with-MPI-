param(
    [string]$DocxPath = 'D:\8th\PDC\Lab\Terminal\output\report\CSC334_Project4_Detailed_Report.docx',
    [string]$PdfPath = 'D:\8th\PDC\Lab\Terminal\output\report_work\report_final.pdf'
)
$ErrorActionPreference = 'Stop'
$reportApp = $null
$reportDocument = $null
try {
    $reportApp = New-Object -ComObject Word.Application
    $reportApp.Visible = $false
    $reportApp.DisplayAlerts = 0
    $reportApp.AutomationSecurity = 3
    $reportDocument = $reportApp.Documents.Open($DocxPath, $false, $false)
    $reportDocument.Repaginate()
    [void]$reportDocument.Fields.Update()
    foreach ($reportToc in $reportDocument.TablesOfContents) { $reportToc.Update() }
    $reportDocument.Repaginate()
    foreach ($reportToc in $reportDocument.TablesOfContents) { $reportToc.UpdatePageNumbers() }
    $reportDocument.Save()
    $reportDocument.ExportAsFixedFormat($PdfPath, 17)
    Write-Output ('Rendered pages: ' + $reportDocument.ComputeStatistics(2))
    Write-Output ('PDF: ' + $PdfPath)
} finally {
    if ($null -ne $reportDocument) { $reportDocument.Close(0) }
    if ($null -ne $reportApp) {
        $reportApp.Quit()
        [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($reportApp)
    }
}
