# Developer build only. Requires Windows x64, Go, dotnet SDK, .NET Framework csc, internet.
# End users of the resulting ZIP do NOT compile or fetch the SDK.
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$version = (Get-Content -LiteralPath (Join-Path $root 'VERSION') -Raw).Trim()
foreach($v in @('launcher\VERSION',"app\$version\VERSION")){if((Get-Content -LiteralPath (Join-Path $root $v) -Raw).Trim() -ne $version){throw 'Version files disagree'}}
$sdkVersion = '1.0.2903.40'
$pythonHash = '9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38'
$stage = Join-Path $root 'dist\SteamStrictTracker'
if(Test-Path -LiteralPath $stage){throw "Remove or rename the previous build output first: $stage"}
New-Item -ItemType Directory -Path $stage | Out-Null
$app = Join-Path $stage "app\$version"
New-Item -ItemType Directory -Path $app -Force | Out-Null
Get-ChildItem -LiteralPath (Join-Path $root "app\$version") -File | Where-Object {$_.Name -notlike 'test_*.py'} | Copy-Item -Destination $app
$work = Join-Path $env:TEMP ('sst-build-'+[guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $work | Out-Null
try {
 $pythonZip = Join-Path $work 'python.zip'
 Invoke-WebRequest -UseBasicParsing -Uri 'https://www.python.org/ftp/python/3.13.17/python-3.13.17-embed-amd64.zip' -OutFile $pythonZip
 if((Get-FileHash -Algorithm SHA256 -LiteralPath $pythonZip).Hash.ToLowerInvariant() -ne $pythonHash){throw 'Python archive SHA-256 mismatch'}
 $runtime = Join-Path $stage 'runtime'
 Expand-Archive -LiteralPath $pythonZip -DestinationPath $runtime
 Set-Content -LiteralPath (Join-Path $runtime 'runtime.sha256') -Value $pythonHash -Encoding ascii
 $pkg = Join-Path $work "microsoft.web.webview2.$sdkVersion.nupkg"
 Invoke-WebRequest -UseBasicParsing -Uri "https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/$sdkVersion/microsoft.web.webview2.$sdkVersion.nupkg" -OutFile $pkg
 & dotnet nuget verify $pkg --all
 if($LASTEXITCODE -ne 0){throw 'NuGet signature verification failed'}
 Copy-Item -LiteralPath $pkg -Destination (Join-Path $work 'sdk.zip')
 $sdk = Join-Path $work 'sdk'
 Expand-Archive -LiteralPath (Join-Path $work 'sdk.zip') -DestinationPath $sdk
 foreach($f in @('lib\net462\Microsoft.Web.WebView2.Core.dll','lib\net462\Microsoft.Web.WebView2.WinForms.dll','runtimes\win-x64\native\WebView2Loader.dll')){Copy-Item -LiteralPath (Join-Path $sdk $f) -Destination $app}
 $legal=Join-Path $app 'third-party-notices';New-Item -ItemType Directory -Path $legal | Out-Null
 Get-ChildItem -LiteralPath $sdk -File | Where-Object {$_.Name -match '(?i)license|notice|\.nuspec$'} | Copy-Item -Destination $legal
 $csc=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
 & $csc /nologo /target:winexe /platform:x64 /optimize+ /codepage:65001 /define:WEBVIEW "/out:$app\DesktopHost.exe" "/win32icon:$app\sst.ico" /reference:System.dll /reference:System.Core.dll /reference:System.Drawing.dll /reference:System.Windows.Forms.dll /reference:System.Web.Extensions.dll "/reference:$app\Microsoft.Web.WebView2.Core.dll" "/reference:$app\Microsoft.Web.WebView2.WinForms.dll" "$app\DesktopHost.cs"
 if($LASTEXITCODE -ne 0){throw 'Desktop host compilation failed'}
 $env:GOOS='windows';$env:GOARCH='amd64';$env:CGO_ENABLED='0';$env:GO111MODULE='off'
 Push-Location (Join-Path $root 'launcher')
 try { & go build -trimpath -ldflags '-H windowsgui -s -w' -o (Join-Path $stage 'SteamStrictTracker.exe') .;if($LASTEXITCODE -ne 0){throw 'Go build failed'} } finally {Pop-Location}
 Get-ChildItem -LiteralPath $root -File | Where-Object {$_.Extension -eq '.bat' -or $_.Name -in @('README.md','README.en.md','TEST_REPORT.md','CHANGELOG.md','CHANGELOG.en.md','VERSION','LICENSE','THIRD_PARTY_NOTICES.md','PRIVACY.md','SECURITY.md')} | Copy-Item -Destination $stage
 $goRoot=(& go env GOROOT).Trim()
 foreach($n in @('LICENSE','PATENTS')){if(Test-Path (Join-Path $goRoot $n)){Copy-Item -LiteralPath (Join-Path $goRoot $n) -Destination (Join-Path $stage ("GO-"+$n+".txt"))}}
 Copy-Item -LiteralPath (Join-Path $root 'docs') -Destination $stage -Recurse
 if(!(Test-Path (Join-Path $runtime 'LICENSE.txt'))){throw 'Missing Python license notice'}
 if(!(Get-ChildItem -LiteralPath $legal -File | Where-Object {$_.Name -match '(?i)license'})){throw 'Missing WebView2 package license notice'}
 Set-Content -LiteralPath (Join-Path $stage 'BUILD_INFO.txt') -Value "Native WebView2 host + Python packaged. Requires existing Microsoft WebView2 Runtime for embedded window. No SDK download or compilation at launch. Windows runtime UI still requires smoke test." -Encoding utf8
 $zip=Join-Path $root "dist\Steam_Strict_Tracker_v$($version)_Full_Offline.zip"
 Compress-Archive -Path $stage -DestinationPath $zip -Force
 (Get-FileHash -Algorithm SHA256 -LiteralPath $zip).Hash | Set-Content -LiteralPath "$zip.sha256" -Encoding ascii
 Write-Host "Built: $zip"
} finally {Remove-Item -LiteralPath $work -Recurse -Force}
