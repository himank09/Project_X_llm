@echo off
setlocal EnableExtensions
pushd "%~dp0"

if /I "%~1"=="clean" (
    del /Q xlm.exe xlm_avx2.exe xlm_st.exe xlm_asan.exe clang_rt.asan_dynamic*.dll *.obj *.pdb *.ilk 2>nul
    popd
    exit /b 0
)

rem Initialize MSVC/Windows SDK x64 environment if INCLUDE is not already set.
rem Flattened with goto labels (no parse-time %VAR% expansion inside parens).
if defined INCLUDE goto :have_vs
set "VSWHERE=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe"
if not exist "%VSWHERE%" goto :have_vs
for /f "usebackq delims=" %%I in (`"%VSWHERE%" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do (
    if exist "%%I\VC\Auxiliary\Build\vcvars64.bat" call "%%I\VC\Auxiliary\Build\vcvars64.bat" >nul
)
:have_vs

rem Locate 64-bit clang-cl (respect CLANG_CL override, then PATH, then LLVM/VS x64 paths).
if defined CLANG_CL goto :have_clang
where clang-cl >nul 2>nul
if not errorlevel 1 (
    set "CLANG_CL=clang-cl"
    goto :have_clang
)
if exist "%ProgramFiles%\LLVM\bin\clang-cl.exe" (
    set "CLANG_CL=%ProgramFiles%\LLVM\bin\clang-cl.exe"
    goto :have_clang
)
if not defined VSINSTALLDIR goto :have_clang
if exist "%VSINSTALLDIR%\VC\Tools\Llvm\x64\bin\clang-cl.exe" (
    set "CLANG_CL=%VSINSTALLDIR%\VC\Tools\Llvm\x64\bin\clang-cl.exe"
)
:have_clang

if not defined CLANG_CL (
    echo error: clang-cl not found. Install LLVM or Visual Studio C++ Clang tools, or set CLANG_CL. 1>&2
    popd
    exit /b 1
)

set "COMMON_FLAGS=/nologo -m64 /std:c11 /W4 /WX /MT /D_CRT_SECURE_NO_WARNINGS"

set "WIN_LIBS=kernel32.lib ws2_32.lib bcrypt.lib shell32.lib advapi32.lib"

echo Building xlm.exe (portable scalar)...
"%CLANG_CL%" %COMMON_FLAGS% /O2 /DXLM_NO_SIMD /Fe:xlm.exe xlm.c serve.c /link %WIN_LIBS%
if errorlevel 1 goto :fail

echo Building xlm_avx2.exe (x86-64 AVX2+FMA)...
"%CLANG_CL%" %COMMON_FLAGS% /O2 /arch:AVX2 /clang:-mfma /Fe:xlm_avx2.exe xlm.c serve.c /link %WIN_LIBS%
if errorlevel 1 goto :fail

echo Building xlm_st.exe (single-threaded portable scalar)...
"%CLANG_CL%" %COMMON_FLAGS% /O2 /DXLM_NO_SIMD /DXLM_NO_THREADS /Fe:xlm_st.exe xlm.c serve.c /link %WIN_LIBS%
if errorlevel 1 goto :fail

echo Building xlm_asan.exe (AddressSanitizer)...
"%CLANG_CL%" %COMMON_FLAGS% /O1 /Zi /clang:-fno-omit-frame-pointer -fsanitize=address /Fe:xlm_asan.exe xlm.c serve.c /link %WIN_LIBS%
if errorlevel 1 goto :fail

rem Copy the ASan dynamic runtime DLL next to xlm_asan.exe so it runs without PATH tweaks.
set "CLANG_RESDIR="
for /f "usebackq delims=" %%R in (`"%CLANG_CL%" /clang:-print-resource-dir`) do set "CLANG_RESDIR=%%R"
set "ASAN_DLL_COPIED="
if not defined CLANG_RESDIR goto :check_vc_asan_dll
for %%D in ("%CLANG_RESDIR%\lib\windows\clang_rt.asan_dynamic-x86_64.dll" "%CLANG_RESDIR%\lib\x86_64-pc-windows-msvc\clang_rt.asan_dynamic.dll" "%CLANG_RESDIR%\lib\windows\clang_rt.asan_dynamic.dll") do (
    if exist "%%~fD" (
        copy /Y "%%~fD" "." >nul
        if not errorlevel 1 set "ASAN_DLL_COPIED=1"
    )
)
:check_vc_asan_dll
if defined ASAN_DLL_COPIED goto :after_asan_dll
if not defined VCToolsInstallDir goto :after_asan_dll
for %%D in ("%VCToolsInstallDir%bin\Hostx64\x64\clang_rt.asan_dynamic-x86_64.dll" "%VCToolsInstallDir%bin\Hostx64\x64\clang_rt.asan_dynamic.dll") do (
    if exist "%%~fD" (
        copy /Y "%%~fD" "." >nul
        if not errorlevel 1 set "ASAN_DLL_COPIED=1"
    )
)
:after_asan_dll
if not defined ASAN_DLL_COPIED (
    echo warning: clang_rt.asan_dynamic DLL not copied; ensure it is on PATH if xlm_asan.exe requires it. 1>&2
)

del /Q xlm.obj serve.obj xlm_avx2.obj xlm_st.obj xlm_asan.obj 2>nul
echo Build succeeded: xlm.exe, xlm_avx2.exe, xlm_st.exe, xlm_asan.exe
popd
exit /b 0

:fail
echo Build failed. 1>&2
popd
exit /b 1
