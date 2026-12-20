#ifndef AppVersion
#define AppVersion "3.2.1"
#endif
[Setup]
AppId=Evidence-oscarkrugerms
AppName=Evidence
AppVersion={#AppVersion}
AppPublisher=Oscar Kruger
AppPublisherURL=https://github.com/oscarkrugerms/evidence
DefaultDirName={localappdata}\PDFTools\Evidence
DisableDirPage=yes
UsePreviousAppDir=no
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=Evidence-{#AppVersion}-win64-setup
Compression=lzma2
SolidCompression=yes
UninstallDisplayName=Evidence
SetupLogging=yes
SetupIconFile=..\build\payload\Evidence.ico
CloseApplications=no
[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"
[Files]
Source: "..\build\evidence-payload.zip"; Flags: dontcopy
[Tasks]
Name: desktopicon; Description: "Criar atalho na area de trabalho"; Flags: unchecked
[Icons]
Name: "{userprograms}\Evidence"; Filename: "{app}\runtime\pythonw.exe"; Parameters: "-Es ""{app}\start_gui.py"""; IconFilename: "{app}\Evidence.ico"; WorkingDir: "{app}"; AppUserModelID: "OscarKruger.Evidence"
Name: "{userdesktop}\Evidence"; Filename: "{app}\runtime\pythonw.exe"; Parameters: "-Es ""{app}\start_gui.py"""; IconFilename: "{app}\Evidence.ico"; WorkingDir: "{app}"; Tasks: desktopicon; AppUserModelID: "OscarKruger.Evidence"
Name: "{userprograms}\Evidence - Verificador"; Filename: "{app}\runtime\pythonw.exe"; Parameters: "-Es ""{app}\start_gui.py"" --verificador"; IconFilename: "{app}\Evidence.ico"; WorkingDir: "{app}"
[Code]
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  ExitCode: Integer;
  ZipName, PayloadDir, Params: String;
begin
  Result := '';
  try
    ExtractTemporaryFile('evidence-payload.zip');
    ZipName := ExpandConstant('{tmp}\evidence-payload.zip');
    PayloadDir := ExpandConstant('{tmp}\payload');
    if not ForceDirectories(PayloadDir) then begin
      Result := 'Falha ao criar pasta temporaria.'; exit;
    end;
    Params := '-xf "' + ZipName + '" -C "' + PayloadDir + '"';
    if not Exec(ExpandConstant('{sys}\tar.exe'), Params, '', SW_HIDE, ewWaitUntilTerminated, ExitCode) then begin
      Result := 'Falha ao iniciar a extracao.'; exit;
    end;
    if ExitCode <> 0 then begin
      Result := 'Falha ao extrair o pacote.'; exit;
    end;
    if not Exec(PayloadDir + '\runtime\python.exe', '"' + PayloadDir + '\install_evidence.py" --portable-runtime', PayloadDir, SW_SHOW, ewWaitUntilTerminated, ExitCode) then begin
      Result := 'Falha ao iniciar o instalador.'; exit;
    end;
    if ExitCode <> 0 then Result := 'Instalacao interrompida (codigo ' + IntToStr(ExitCode) + '). Consulte %LOCALAPPDATA%\PDFTools\Evidence\instalacao-diagnostico.log.';
  except
    Result := GetExceptionMessage;
  end;
end;

function InitializeUninstall(): Boolean;
var ExitCode: Integer;
begin
  Result := True;
  if FileExists(ExpandConstant('{app}\Remove-Evidence.ps1')) then begin
    Result := Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
      '-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "' + ExpandConstant('{app}\Remove-Evidence.ps1') + '"',
      ExpandConstant('{app}'), SW_HIDE, ewWaitUntilTerminated, ExitCode);
    Result := Result and (ExitCode = 0);
    if not Result then MsgBox('Feche o Evidence antes de desinstalar. Os dados foram preservados.', mbError, MB_OK);
  end;
end;
