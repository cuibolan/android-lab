$names = 'Microsoft.UI.Xaml.2.8', 'Microsoft.VCLibs.140.00.UWPDesktop', 'Microsoft.VCLibs.140.00'
foreach ($n in $names) {
    $p = Get-AppxPackage -Name $n
    if ($p) { "{0} = {1}" -f $n, ($p.Version -join '.') }
    else { "$n = NOT-INSTALLED" }
}
