Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")

scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)
serverPy = scriptDir & "\server.py"

' Discover pythonw.exe cleanly across common Windows Python 3 installations
pyw = ""
versions = Array("Python314", "Python313", "Python312", "Python311", "Python310", "Python39")
For Each v In versions
  cand = shell.ExpandEnvironmentStrings("%LOCALAPPDATA%\Programs\Python\" & v & "\pythonw.exe")
  If fso.FileExists(cand) Then
    pyw = cand
    Exit For
  End If
Next

If pyw = "" Then
  pyw = "pythonw.exe"
End If

cmd = Chr(34) & pyw & Chr(34) & " " & Chr(34) & serverPy & Chr(34)
shell.CurrentDirectory = scriptDir
shell.Run cmd, 0, False
