Set WshShell = CreateObject("WScript.Shell")
Set FSO = CreateObject("Scripting.FileSystemObject")
StartupPath = WshShell.SpecialFolders("Startup") & "\NumpadLauncher.lnk"
If FSO.FileExists(StartupPath) Then
    FSO.DeleteFile(StartupPath)
    WScript.Echo "Numpad Launcher removed from startup!"
Else
    WScript.Echo "Shortcut not found in startup folder."
End If
