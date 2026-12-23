@echo off
rem Builds Q910Voice.exe with the C# compiler that ships with Windows
"%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /optimize+ /win32manifest:"%~dp0app.manifest" /out:"%~dp0..\Q910Voice.exe" "%~dp0Q910Voice.cs"
