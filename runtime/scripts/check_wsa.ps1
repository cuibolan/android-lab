Get-AppxPackage |
    Where-Object { $_.Name -match 'Android|SubsystemForAndroid|Magisk' } |
    Select-Object Name, Version, Architecture |
    Format-Table -AutoSize |
    Out-String
