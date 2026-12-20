$out = 'D:\WSA\Project1\android-lab\wsa-feature.txt'
$vmp = Get-WindowsOptionalFeature -Online -FeatureName VirtualMachinePlatform
$hyperv = Get-WindowsOptionalFeature -Online -FeatureName Microsoft-Hyper-V-All -ErrorAction SilentlyContinue
$os = Get-CimInstance Win32_OperatingSystem
"VMP=$($vmp.State)" | Out-File $out
"HYPERV=$($(if ($hyperv) { $hyperv.State } else { 'N/A' }))" | Out-File $out -Append
"OS=$($os.Caption) Build=$($os.BuildNumber)" | Out-File $out -Append
