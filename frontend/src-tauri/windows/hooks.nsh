; What Primnox adds to Tauri's installer (tauri.conf.json, bundle.windows.nsis.installerHooks).
;
; Primnox Setup (installer/) runs that installer without a window and passes on what the person chose:
;   /NODESKTOP   no icon on the desktop. A silent install always makes one, and Tauri's own /NS leaves
;                out the Start menu as well.
;   /AUTOSTART   open Primnox when Windows starts. Tauri's uninstaller already removes an entry of this name.

;
; And `primnox` for every terminal (backend/primnox2/on_path.py says why that program changes the PATH and not this one).

; One left open in a terminal holds on to the files that are about to be replaced. The engine it talks to is going as well.
!macro NSIS_HOOK_PREINSTALL
  nsExec::Exec 'taskkill /F /IM primnox.exe'
  Pop $R0
!macroend

!macro NSIS_HOOK_POSTINSTALL
  nsExec::Exec '"$INSTDIR\primnox_backend\primnox.exe" --on-path add'
  Pop $R0
  ${If} ${Silent}
    ClearErrors
    ${GetOptions} $CMDLINE "/NODESKTOP" $R0
    ${IfNot} ${Errors}
      Delete "$DESKTOP\${PRODUCTNAME}.lnk"
    ${EndIf}
    ClearErrors
    ${GetOptions} $CMDLINE "/AUTOSTART" $R0
    ${IfNot} ${Errors}
      WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "${PRODUCTNAME}" "$\"$INSTDIR\${MAINBINARYNAME}.exe$\""
    ${EndIf}
    ClearErrors
  ${EndIf}
!macroend

!macro NSIS_HOOK_PREUNINSTALL
  ${If} $UpdateMode <> 1
    nsExec::Exec '"$INSTDIR\primnox_backend\primnox.exe" --on-path remove'
    Pop $R0
  ${EndIf}
  nsExec::Exec 'taskkill /F /IM primnox.exe'
  Pop $R0
!macroend

; The downloaded models go with the app: half a gigabyte that only it uses. Chats and settings stay.
!macro NSIS_HOOK_POSTUNINSTALL
  ${If} $UpdateMode <> 1
    RmDir /r "$LOCALAPPDATA\Primnox2\models"
  ${EndIf}
!macroend
