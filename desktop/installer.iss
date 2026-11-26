; Inno-Setup-Skript – Financial Forensics Dashboard
; Voraussetzung: PyInstaller-Build in dist\ (build.ps1 erledigt beides).
;
; Deutsche Version (Standard):  ISCC installer.iss
; Türkische Version:            ISCC /DVariant=tr installer.iss

#ifndef Variant
  #define Variant "de"
#endif

#define AppVersion "1.0.0"

#if Variant == "tr"
  #define AppName   "Financial Forensics Dashboard Türkçe"
  #define AppBase   "FinForensics-Turkce"
  #define AppGuid   "{{A3C9E2D4-71B5-4F08-9E3A-5D2B8C6F1E47}"
#else
  #define AppName   "Financial Forensics Dashboard"
  #define AppBase   "FinForensics"
  #define AppGuid   "{{6E0B7C1A-4F2D-4B8E-9A61-3C5D2F7E8B90}"
#endif

#define AppExe AppBase + ".exe"

[Setup]
AppId={#AppGuid}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Ali Kiratli
AppPublisherURL=https://github.com/alikiratli/FinForensics
DefaultDirName={autopf}\{#AppBase}
DefaultGroupName={#AppName}
UninstallDisplayIcon={app}\{#AppExe}
OutputDir=..\dist\installer
OutputBaseFilename={#AppBase}-Setup-{#AppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Installation pro Benutzer auch ohne Administratorrechte möglich
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog

[Languages]
#if Variant == "tr"
Name: "turkish"; MessagesFile: "compiler:Languages\Turkish.isl"
Name: "german"; MessagesFile: "compiler:Languages\German.isl"
#else
Name: "german"; MessagesFile: "compiler:Languages\German.isl"
Name: "turkish"; MessagesFile: "compiler:Languages\Turkish.isl"
#endif
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\{#AppBase}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\{cm:UninstallProgram,{#AppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[Code]
// Das Anwendungsfenster nutzt die Microsoft Edge WebView2 Runtime.
// Unter Windows 11 und aktuellem Windows 10 ist sie vorinstalliert;
// fehlt sie, wird der Benutzer darauf hingewiesen.
function WebView2Installed(): Boolean;
var
  Version: String;
  Key: String;
begin
  Key := 'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
  Result :=
    (RegQueryStringValue(HKLM, 'SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0'))
    or (RegQueryStringValue(HKLM, Key, 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0'))
    or (RegQueryStringValue(HKCU, Key, 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0'));
end;

function InitializeSetup(): Boolean;
var
  ErrCode: Integer;
  Msg: String;
begin
  Result := True;
  if not WebView2Installed() then
  begin
#if Variant == "tr"
    Msg := 'Bu bilgisayarda Microsoft Edge WebView2 Runtime bulunamadı.' + #13#10 +
           'Uygulama penceresi için gereklidir (ücretsiz, Microsoft).' + #13#10#13#10 +
           'İndirme sayfası şimdi açılsın mı? Kurulum yine de devam edecek.';
#else
    Msg := 'Auf diesem Computer wurde die Microsoft Edge WebView2 Runtime nicht gefunden.' + #13#10 +
           'Sie wird für das Anwendungsfenster benötigt (kostenlos, Microsoft).' + #13#10#13#10 +
           'Downloadseite jetzt öffnen? Die Installation wird trotzdem fortgesetzt.';
#endif
    if MsgBox(Msg, mbConfirmation, MB_YESNO) = IDYES then
      ShellExec('open', 'https://developer.microsoft.com/microsoft-edge/webview2/',
                '', '', SW_SHOWNORMAL, ewNoWait, ErrCode);
  end;
end;
