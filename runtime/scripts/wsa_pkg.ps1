$p = Get-AppxPackage -Name 'MicrosoftCorporationII.WindowsSubsystemForAndroid'
"Name=$($p.Name)"
"FullName=$($p.PackageFullName)"
"Family=$($p.PackageFamilyName)"
"Location=$($p.InstallLocation)"
Get-ChildItem $p.InstallLocation -Filter '*.exe' | Select-Object Name
