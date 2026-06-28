' Mianshibaodian silent launcher: no console window, single process.
' Derives its own folder from the script path, so no hard-coded paths.
Set fso = CreateObject("Scripting.FileSystemObject")
base = fso.GetParentFolderName(WScript.ScriptFullName)
Set sh = CreateObject("WScript.Shell")
sh.CurrentDirectory = base
sh.Run """" & base & "\.venv\Scripts\python.exe"" main.py", 0, False
