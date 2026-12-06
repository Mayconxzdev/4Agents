; Portal SGI Professional — instalador Windows sem custo de licenciamento do compilador.
; NSIS usa licença zlib/libpng (uso comercial permitido).
; Dados da usuária: %USERPROFILE%\.portal_sgi — preservados por padrão.
Unicode True

!include "MUI2.nsh"

!ifndef SGI_VERSION
  !define SGI_VERSION "2.1.0"
!endif
!define APP_TITLE "Portal SGI Professional"
!define APP_EXE "PortalSGI.exe"
!define APP_KEY "Software\PortalSGI"
!define UNINSTALL_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\PortalSGI"
!ifndef SGI_OUTPUT_DIR
  !define SGI_OUTPUT_DIR "..\ENTREGA"
!endif

Name "${APP_TITLE} ${SGI_VERSION}"
OutFile "${SGI_OUTPUT_DIR}\Portal_SGI_Setup_${SGI_VERSION}_Windows_x64.exe"
InstallDir "$LOCALAPPDATA\Programs\PortalSGI"
InstallDirRegKey HKCU "${APP_KEY}" "InstallDir"
RequestExecutionLevel user
SetCompressor /SOLID lzma
ShowInstDetails show
ShowUninstDetails show

VIProductVersion "${SGI_VERSION}.0"
VIAddVersionKey "ProductName" "${APP_TITLE}"
VIAddVersionKey "FileDescription" "Instalador do Portal SGI Professional"
VIAddVersionKey "CompanyName" "Portal SGI"
VIAddVersionKey "FileVersion" "${SGI_VERSION}.0"
VIAddVersionKey "LegalCopyright" "Copyright dos autores. Consulte licenças de terceiros."

!define MUI_ABORTWARNING
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "PortugueseBR"

Section "Portal SGI Professional" SEC_MAIN
  SetOutPath "$INSTDIR"
  ; O payload vem do build PyInstaller mais recente, e não do instalador 2.0.0.
  File /r "..\.release\PortalSGI\*"
  File "..\LEIA-ME.txt"
  CreateDirectory "$SMPROGRAMS\Portal SGI Professional"
  CreateShortCut "$SMPROGRAMS\Portal SGI Professional\Portal SGI Professional.lnk" "$INSTDIR\${APP_EXE}"
  CreateShortCut "$SMPROGRAMS\Portal SGI Professional\Desinstalar.lnk" "$INSTDIR\Uninstall.exe"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "${APP_KEY}" "InstallDir" "$INSTDIR"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayName" "${APP_TITLE}"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayVersion" "${SGI_VERSION}"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "Publisher" "Portal SGI"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "UninstallString" '$\"$INSTDIR\Uninstall.exe$\"'
  WriteRegStr HKCU "${UNINSTALL_KEY}" "QuietUninstallString" '$\"$INSTDIR\Uninstall.exe$\" /S'
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayIcon" "$INSTDIR\${APP_EXE}"
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoRepair" 1
SectionEnd

Section /o "Atalho na área de trabalho" SEC_DESKTOP
  CreateShortCut "$DESKTOP\Portal SGI Professional.lnk" "$INSTDIR\${APP_EXE}"
SectionEnd

Section "Uninstall"
  Delete "$DESKTOP\Portal SGI Professional.lnk"
  Delete "$SMPROGRAMS\Portal SGI Professional\Portal SGI Professional.lnk"
  Delete "$SMPROGRAMS\Portal SGI Professional\Desinstalar.lnk"
  RMDir "$SMPROGRAMS\Portal SGI Professional"
  DeleteRegKey HKCU "${UNINSTALL_KEY}"
  DeleteRegKey HKCU "${APP_KEY}"
  ; Lista gerada dos arquivos distribuídos, não qualquer arquivo da pasta.
  !include "generated_uninstall_payload.nsh"
  Delete "$INSTDIR\LEIA-ME.txt"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  ; Não usar RMDir /r: pastas e arquivos extras pertencem ao usuário.
  ; NUNCA apagar $PROFILE\.portal_sgi na desinstalação automática.
  ; Backups, documentos e históricos continuam com a profissional.
SectionEnd
