[Code]
// Shared by scripts/build_windows_installer.ps1 and
// scripts/build_windows_enterprise_installer.ps1, which paste this section into
// the generated Inno Setup script.
//
// Before files are replaced, close OpenWorkGraph processes that run from the
// install folder: the tray, the local service, and AI app connections that
// started its bundled Python. Inno Setup's own CloseApplications check only sees
// files it is about to overwrite, so it misses the previous runtime folder that
// [InstallDelete] removes.

function OwgInstallPrefix(): String;
begin
  Result := Lowercase(AddBackslash(ExpandConstant('{app}')));
end;

// Counts processes started from the install folder and stops them when Stop is
// True. Returns -1 when Windows cannot list processes; Setup then falls back to
// its CloseApplications check.
function OwgRunningProcesses(Stop: Boolean): Integer;
var
  Locator, Service, Items, Item: Variant;
  Prefix, ExePath: String;
  I: Integer;
begin
  Result := 0;
  Prefix := OwgInstallPrefix();
  try
    Locator := CreateOleObject('WbemScripting.SWbemLocator');
    Service := Locator.ConnectServer('.', 'root\CIMV2');
    Items := Service.ExecQuery('SELECT ProcessId, ExecutablePath FROM Win32_Process');
    for I := 0 to Items.Count - 1 do
    begin
      Item := Items.ItemIndex(I);
      if not VarIsNull(Item.ExecutablePath) then
      begin
        // Lowercase takes a String; passing the Variant itself does not compile.
        ExePath := Item.ExecutablePath;
        ExePath := Lowercase(ExePath);
        if Pos(Prefix, ExePath) = 1 then
        begin
          Result := Result + 1;
          if Stop then
          begin
            try
              Item.Terminate();
            except
              // Already exited, or not ours to stop; the recount below decides.
            end;
          end;
        end;
      end;
    end;
  except
    Result := -1;
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Running: Integer;
begin
  Result := '';
  Running := OwgRunningProcesses(False);
  if Running <= 0 then
    Exit;
  if SuppressibleMsgBox('OpenWorkGraph is running from ' + ExpandConstant('{app}') + '.' + #13#10 +
      'Setup needs to close it, and any AI app connections that use it, before updating. ' +
      'Your data and settings are kept.' + #13#10#13#10 + 'Close OpenWorkGraph now?',
      mbConfirmation, MB_YESNO, IDYES) <> IDYES then
  begin
    Result := 'OpenWorkGraph is still running. Quit it from its tray icon (Quit OpenWorkGraph), then run Setup again.';
    Exit;
  end;
  OwgRunningProcesses(True);
  Sleep(2000);
  if OwgRunningProcesses(False) > 0 then
    Result := 'Setup could not close OpenWorkGraph. Quit it from its tray icon (Quit OpenWorkGraph), then run Setup again.';
end;
