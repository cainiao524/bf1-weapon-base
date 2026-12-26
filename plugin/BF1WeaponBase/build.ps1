# 编译 BF1WeaponBase.dll。需要 .NET Framework 4.x 自带的编译器和一份 Frosty Mod Manager 1.0.6.3。
param([Parameter(Mandatory)][string]$Frosty,[string]$Out,[switch]$Tools)
$ErrorActionPreference='Stop'
if(-not $Out){$Out=Join-Path $PSScriptRoot 'bin'}
$fw=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319'; $csc=Join-Path $fw 'csc.exe'
foreach($f in $csc,(Join-Path $Frosty 'FrostyCore.dll'),(Join-Path $Frosty 'FrostySdk.dll')){if(-not(Test-Path -LiteralPath $f)){throw "找不到 $f"}}
New-Item -ItemType Directory -Path $Out -Force | Out-Null
$src=Join-Path $PSScriptRoot 'src'; $dll=Join-Path $Out 'BF1WeaponBase.dll'
$refs=@((Join-Path $Frosty 'FrostyCore.dll'),(Join-Path $Frosty 'FrostySdk.dll'),"$fw\WPF\PresentationFramework.dll","$fw\WPF\PresentationCore.dll","$fw\WPF\WindowsBase.dll","$fw\System.Xaml.dll") | ForEach-Object {"-r:$_"}
& $csc -nologo -optimize+ -utf8output -platform:x64 -target:library "-out:$dll" @refs "$src\Ant.cs" "$src\Ammo.cs" "$src\Ebx.cs" "$src\Plugin.cs"
if($LASTEXITCODE){throw '插件编译失败'}
if($Tools){ & $csc -nologo -optimize+ -utf8output -platform:x64 "-out:$(Join-Path $Out 'AntTool.exe')" "$src\Ant.cs" "$src\Ammo.cs" "$PSScriptRoot\tools\AntTool.cs"; if($LASTEXITCODE){throw '工具编译失败'} }
Get-FileHash -LiteralPath $dll -Algorithm SHA256 | Select-Object Hash,Path
