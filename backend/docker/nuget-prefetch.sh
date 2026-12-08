#!/bin/sh
# Restores small dummy projects so NUGET_PACKAGES holds every reference/host pack `dotnet build` needs for
# decompiled projects. The worker has no internet at run time and uses this folder as a NuGet fallback folder.
set -eu
W=$(mktemp -d)
i=0
add() { # tf outputType rid extraProps
  i=$((i + 1))
  ridprop=""
  if [ -n "$3" ]; then ridprop="<RuntimeIdentifier>$3</RuntimeIdentifier><SelfContained>false</SelfContained>"; fi
  mkdir "$W/p$i"
  printf '<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><TargetFramework>%s</TargetFramework><OutputType>%s</OutputType><EnableWindowsTargeting>true</EnableWindowsTargeting>%s%s</PropertyGroup></Project>\n' \
    "$1" "$2" "$ridprop" "$4" > "$W/p$i/p.csproj"
  dotnet restore "$W/p$i/p.csproj"
}
DESKTOP="<UseWindowsForms>true</UseWindowsForms><UseWPF>true</UseWPF>"
add net8.0 Exe win-x64 ""
add net8.0 Exe win-x86 ""
add net8.0 Library "" ""
add net8.0-windows WinExe win-x64 "$DESKTOP"
add net8.0-windows WinExe win-x86 "$DESKTOP"
add net8.0-windows Library "" "$DESKTOP"
add net48 Exe "" ""
add net48 WinExe "" "<UseWindowsForms>true</UseWindowsForms>"
add netstandard2.0 Library "" ""
rm -rf "$W"
