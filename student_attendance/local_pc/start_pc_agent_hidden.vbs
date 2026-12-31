Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
localPcDir = fso.GetParentFolderName(WScript.ScriptFullName)
projDir = fso.GetParentFolderName(localPcDir)
rootDir = fso.GetParentFolderName(projDir)
pythonw = fso.BuildPath(rootDir, ".venv\Scripts\pythonw.exe")
if Not fso.FileExists(pythonw) Then
  pythonw = "pythonw.exe"
End If
shell.CurrentDirectory = projDir
shell.Run """" & pythonw & """ """ & fso.BuildPath(localPcDir, "runner.py") & """ start", 0, False
