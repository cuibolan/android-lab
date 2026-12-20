$dir = 'D:\WSA\WSA_2407.40000.4.0_x64'
$log = 'D:\WSA\Project1\android-lab\wsa-install.log'
Set-Location $dir
& "$dir\Install.ps1" *> $log
"EXIT=$LASTEXITCODE" | Out-File "$dir\..\wsa-install.exit.txt"
