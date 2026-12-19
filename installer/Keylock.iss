; Build with official Inno Setup 7.1.0 x64. No vault data is included.
#ifndef PayloadDir
  #error Define PayloadDir to the verified release staging folder
#endif
#ifndef ReleaseDir
  #define ReleaseDir SourcePath
#endif

[Setup]
AppId={{D62A71C2-8A94-4C27-9862-15D9892CA304}
AppName={cm:ProductName}
AppVersion=1.0.0
AppVerName={cm:ProductName} 1.0.0
AppPublisher=QRchik
VersionInfoVersion=1.0.0.0
VersionInfoDescription=КуАрчик / QRchik Setup
VersionInfoProductName=QRchik
DefaultDirName={localappdata}\Programs\QRchik
DefaultGroupName={cm:ProductName}
UsePreviousGroup=no
PrivilegesRequired=lowest
SetupArchitecture=x64
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
WizardStyle=modern
SetupIconFile={#PayloadDir}\source\assets\keylock.ico
UninstallDisplayIcon={app}\QRchik.ico
OutputDir={#ReleaseDir}
OutputBaseFilename=QRchik-1.0.0-Setup-x64
Compression=lzma2
SolidCompression=yes
LZMANumBlockThreads=2
CloseApplications=yes
RestartApplications=no
AllowNoIcons=yes
UsePreviousLanguage=yes
DisableWelcomePage=no
DisableProgramGroupPage=yes
Uninstallable=yes
; The test build has identical payload and uninstall behavior without OS integration.
#ifdef IsolatedTest
CreateUninstallRegKey=no
UninstallFilesDir={app}
#endif

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
russian.ProductName=КуАрчик
english.ProductName=QRchik

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#PayloadDir}\source\assets\keylock.ico"; DestDir: "{app}"; DestName: "QRchik.ico"; Flags: ignoreversion
Source: "{#PayloadDir}\Keylock.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#PayloadDir}\_internal\*"; DestDir: "{app}\_internal"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#PayloadDir}\installed.marker"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#PayloadDir}\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#PayloadDir}\source\*"; DestDir: "{app}\source"; Flags: ignoreversion recursesubdirs createallsubdirs

; Keep the executable and installation paths stable. Use a distinct shell identity and icon path.
[InstallDelete]
#ifndef IsolatedTest
Type: files; Name: "{userprograms}\Keylock\Keylock.lnk"; Check: OldShortcut('{userprograms}\Keylock\Keylock.lnk')
Type: dirifempty; Name: "{userprograms}\Keylock"; Check: IsKeylockUpdate
Type: files; Name: "{userdesktop}\Keylock.lnk"; Tasks: desktopicon; Check: OldShortcut('{userdesktop}\Keylock.lnk')
#endif

[Icons]
#ifndef IsolatedTest
Name: "{group}\{cm:ProductName}"; Filename: "{app}\Keylock.exe"; WorkingDir: "{app}"; IconFilename: "{app}\QRchik.ico"; AppUserModelID: "QRchik.Desktop"
Name: "{autodesktop}\{cm:ProductName}"; Filename: "{app}\Keylock.exe"; WorkingDir: "{app}"; Tasks: desktopicon; IconFilename: "{app}\QRchik.ico"; AppUserModelID: "QRchik.Desktop"
#endif

[Run]
Filename: "{app}\Keylock.exe"; Description: "{cm:LaunchProgram,{cm:ProductName}}"; Flags: nowait postinstall skipifsilent

[Code]
function IsKeylockUpdate: Boolean;
begin
  Result := FileExists(ExpandConstant('{app}\installed.marker')) and
    FileExists(ExpandConstant('{app}\Keylock.exe'));
end;

function OldShortcut(Path: String): Boolean;
var
  Shell, Link: Variant;
begin
  Result := False;
  Path := ExpandConstant(Path);
  if IsKeylockUpdate and FileExists(Path) then
    try
      Shell := CreateOleObject('WScript.Shell');
      Link := Shell.CreateShortcut(Path);
      Result := CompareText(Link.TargetPath, ExpandConstant('{app}\Keylock.exe')) = 0;
    except
      Result := False;
    end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  LanguageJson, DataDir: String;
begin
  // Only a non-sensitive language choice is initialized. Never copy a vault.
  if CurStep = ssPostInstall then begin
#ifdef IsolatedTest
    DataDir := ExpandConstant('{app}\test-user-data\Keylock\data');
#else
    DataDir := ExpandConstant('{localappdata}\Keylock\data');
#endif
    if not FileExists(DataDir + '\vault.kvault.language.json') then begin
      if ActiveLanguage = 'english' then LanguageJson := '{"language":"en"}'
      else LanguageJson := '{"language":"ru"}';
      if ForceDirectories(DataDir) then
        SaveStringToFile(DataDir + '\vault.kvault.language.json', LanguageJson, False);
    end;
  end;
end;
// No UninstallDelete entries: user vaults under LocalAppData\Keylock are never removed.
