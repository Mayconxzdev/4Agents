; Instalador Windows para o Portal SGI — conta comum, sem admin, preserva dados na desinstalação
#define MyAppName "Portal SGI"
#ifndef MyAppVersion
  #define MyAppVersion "2.0.0"
#endif
#define MyAppPublisher "Portal SGI"
#define MyAppExeName "PortalSGI.exe"

[Setup]
AppId={{8E9A7B2C-4F1D-4A3E-9C6B-2D5E8F1A4B7C}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
VersionInfoVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\PortalSGI
DefaultGroupName={#MyAppName}
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DisableProgramGroupPage=yes
CloseApplications=yes
RestartApplications=no
OutputDir=..\ENTREGA
OutputBaseFilename=Portal_SGI_Setup_{#MyAppVersion}_Windows_x64
Compression=lzma2/normal
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\.release\PortalSGI\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\LEIA-ME.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\docs\MODELO_PLANO_DIDATICO_SGI.txt"; DestDir: "{app}\Modelos"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#MyAppName}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autoprograms}\{#MyAppName}\Desinstalar {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[Code]
function HasRemoveDataParam(): Boolean;
var
  I: Integer;
begin
  Result := False;
  for I := 1 to ParamCount do
  begin
    if CompareText(ParamStr(I), '/REMOVEDATA') = 0 then
    begin
      Result := True;
      Exit;
    end;
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir: String;
  Answer: Integer;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    DataDir := ExpandConstant('{%USERPROFILE}\.portal_sgi');
    if DirExists(DataDir) then
    begin
      if UninstallSilent then
      begin
        if HasRemoveDataParam() then
          DelTree(DataDir, True, True, True);
      end
      else
      begin
        Answer := MsgBox(
          'Deseja REMOVER também seus dados, empresas cadastradas, documentos e backups salvos em:' + #13#10 +
          DataDir + #13#10 + #13#10 +
          'Escolha NÃO para manter seus dados preservados para uso ou reinstalação futura.',
          mbConfirmation, MB_YESNO or MB_DEFBUTTON2
        );
        if Answer = IDYES then
          DelTree(DataDir, True, True, True);
      end;
    end;
  end;
end;
