Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
baseDir = fso.GetParentFolderName(WScript.ScriptFullName)
pythonw = fso.BuildPath(baseDir, ".venv\Scripts\pythonw.exe")
runner = fso.BuildPath(baseDir, "backend\service_runner.py")
shell.CurrentDirectory = baseDir
shell.Run """" & pythonw & """ """ & runner & """ launch-pwa", 0, False
