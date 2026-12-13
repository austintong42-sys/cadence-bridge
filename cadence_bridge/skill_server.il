; skill_server.il -- Virtuoso-side half of cadence_bridge.
;
; Load in the Virtuoso CIW:
;     load("skill_server.il")
;     cbStartServer(18765)
;
; It spawns a small Python helper that owns the TCP socket (SKILL has no
; public listen-socket API) and exchanges length-prefixed expressions with
; this process over pipes. Each expression is evaluated with evalstring and
; the printed result is sent back. One client at a time; expressions run in
; the CIW context, so dbOpenCellViewByType etc. behave as if typed by hand.
;
; Security: this evaluates arbitrary SKILL from the network. Bind it to
; localhost only (the helper does) and reach it through an SSH tunnel.

procedure(cbStartServer(port)
  let((helper)
    helper = ipcBeginProcess(
      sprintf(nil "python3 %s/cb_helper.py %d"
              getWorkingDir() port)
      "" 'cbDataHandler 'cbErrHandler 'cbDoneHandler)
    printf("cadence_bridge: listening on 127.0.0.1:%d\n" port)
    helper))

; The helper frames each request as one line of base64 so SKILL string
; quoting never has to survive the pipe. Decode, eval, reply the same way.
procedure(cbDataHandler(ipcId data)
  let((expr result)
    expr = cbBase64Decode(car(parseString(data "\n")))
    result = errset(evalstring(expr) t)
    ipcWriteProcess(ipcId
      strcat(cbBase64Encode(sprintf(nil "%L" car(result))) "\n"))))

procedure(cbErrHandler(ipcId data)
  printf("cadence_bridge helper: %s" data))

procedure(cbDoneHandler(ipcId status)
  printf("cadence_bridge: helper exited (%L)\n" status))

; cbBase64Encode / cbBase64Decode: thin wrappers kept separate so a site can
; swap in its own codec. The reference implementation shells out to python3.
procedure(cbBase64Encode(s)
  car(errset(
    let((p out)
      p = ipcBeginProcess("python3 -c 'import sys,base64;print(base64.b64encode(sys.stdin.buffer.read()).decode())'" "" nil nil nil)
      ipcWriteProcess(p s)
      ipcCloseProcess(p)
      out = ipcReadProcess(p)
      car(parseString(out "\n"))))))

procedure(cbBase64Decode(s)
  car(errset(
    let((p out)
      p = ipcBeginProcess("python3 -c 'import sys,base64;sys.stdout.write(base64.b64decode(sys.stdin.read()).decode())'" "" nil nil nil)
      ipcWriteProcess(p s)
      ipcCloseProcess(p)
      out = ipcReadProcess(p)
      out))))
