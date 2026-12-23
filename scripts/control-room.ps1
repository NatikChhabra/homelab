# control-room.ps1 -- the server laptop's screen as a control room (2026-11-01).
#
# Replaces the single Glances kiosk: three full-screen Edge app windows, Glances,
# the Homarr board and the Homelable map (2026-12-06), rotated every $Seconds. Runs at logon from the Startup
# folder (Interactive session -- it needs the desktop).
#
# Why two windows and not one page with iframes: Homarr's login cookie is
# SameSite=Lax, so browsers drop it inside an iframe and the board would sit on
# its login page forever. Separate top-level windows keep the login.
# Why a dedicated --user-data-dir: plain --kiosk runs InPrivate and forgets the
# Homarr login at every restart; this profile remembers it (log in once).
#
# Swapping only minimises one window and restores the other, which Windows
# allows from a background script (stealing focus is not). It pauses while
# anyone has touched the mouse/keyboard in the last $IdlePauseSec, so it never
# yanks the screen away from someone using the laptop.
param([int]$Seconds = 60, [int]$IdlePauseSec = 45)

$log  = 'C:\ServerData\Stacks\logs\control-room.log'
$edge = 'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
$prof = 'C:\ServerData\Kiosk\edge-profile'
$mapKey = ((Get-Content 'C:\ServerData\Stacks\homelable\.env') -match '^LIVEVIEW_KEY=' -replace '^LIVEVIEW_KEY=','') | Select-Object -First 1
# 2026-12-21: Glances only, to save RAM (each extra Edge window cost ~150-250 MB).
# To bring the rotation back, re-add the two entries from control-room.ps1.bak.20261221.
$urls = [ordered]@{ 'Glances' = 'http://localhost:61208' }
# Window titles to look for: the Homarr window title ends in "'s Server" once logged
# in, but "Homarr"/"Login" before that -- match all or it reopens forever.
$titles = @{ 'Glances' = @('Glances'); 'Homarr' = @("'s Server", 'Homarr', 'Login', 'Sign in'); 'Map' = @('Homelable') }
function Log($m) { "$(Get-Date -Format s) $m" | Add-Content $log }

Add-Type @'
using System; using System.Text; using System.Runtime.InteropServices; using System.Collections.Generic;
public static class W {
  delegate bool EnumProc(IntPtr h, IntPtr p);
  [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc f, IntPtr p);
  [DllImport("user32.dll")] static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int cmd);
  [DllImport("user32.dll")] public static extern bool IsHungAppWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [StructLayout(LayoutKind.Sequential)] struct LII { public uint cb; public uint t; }
  [DllImport("user32.dll")] static extern bool GetLastInputInfo(ref LII l);
  public static uint IdleMs() { var l = new LII(); l.cb = 8; GetLastInputInfo(ref l); return (uint)Environment.TickCount - l.t; }
  public static IntPtr Find(string part) {
    IntPtr found = IntPtr.Zero;
    EnumWindows((h, p) => { if (!IsWindowVisible(h)) return true; var s = new StringBuilder(256); GetWindowText(h, s, 256);
      if (s.ToString().Contains(part)) { found = h; return false; } return true; }, IntPtr.Zero);
    return found;
  }
}
'@

# Only one copy may run: two copies swap at the same moment and cancel out.
# Done FIRST, newest wins (2026-11-02): Startup and Server mode both launch one
# at boot; when this ran after the wait, both woke together and could kill each
# other, leaving no control room at all.
Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" |
  Where-Object { $_.CommandLine -like '*-File*control-room.ps1*' -and $_.ProcessId -ne $PID } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }

# Wait (up to 15 min) for both services -- Docker usually answers in ~5 s, but a
# slow boot must not open windows on an error page (titles would not match).
foreach ($u in $urls.Values) {
  $up = $false
  for ($i = 0; $i -lt 180; $i++) {
    try { Invoke-WebRequest $u -UseBasicParsing -TimeoutSec 5 -MaximumRedirection 0 -ErrorAction Stop | Out-Null; $up = $true; break }
    catch { if ($_.Exception.Response) { $up = $true; break }; Start-Sleep 5 }
  }
  # College mode stops these containers: then there is no control room to show,
  # and opening windows on error pages would cover the user's work.
  if (-not $up) { Log "$u never came up (College mode?) - control room not started"; exit 0 }
}
Log "services up, opening windows"

function FindWin($name) { foreach ($t in $titles[$name]) { $h = [W]::Find($t); if ($h -ne [IntPtr]::Zero) { return $h } }; [IntPtr]::Zero }

# Open only windows that are missing. Never kill existing ones: Edge may not
# have flushed the Homarr login cookie to disk yet.
foreach ($n in $urls.Keys) {
  if ((FindWin $n) -eq [IntPtr]::Zero) {
    Start-Process $edge "--user-data-dir=`"$prof`" --app=$($urls[$n]) --start-fullscreen --no-first-run --disable-features=Translate"
    Start-Sleep 6
  }
}
$names = @($urls.Keys); $cur = 0; $reopens = 0; $hung = 0
while ($true) {
  Start-Sleep $Seconds
  if ([W]::IdleMs() -lt $IdlePauseSec * 1000) { continue }        # someone is using the laptop
  $nxt = ($cur + 1) % $names.Count
  $show = FindWin $names[$nxt]
  if ($show -eq [IntPtr]::Zero) {                                  # window closed or crashed: reopen it
    if (++$reopens -gt 5) { Log "gave up reopening $($names[$nxt]) after 5 tries"; $cur = $nxt; continue }
    Log "reopening $($names[$nxt])"
    Start-Process $edge "--user-data-dir=`"$prof`" --app=$($urls[$names[$nxt]]) --start-fullscreen --no-first-run"
    continue
  }
  # A frozen window (Glances hung, 2026-11-03) used to stay frozen until someone closed it. Hung on two checks in a
  # row: end the kiosk browser (all windows share it); the loop above reopens each window on the next cycles.
  if ([W]::IsHungAppWindow($show)) {
    if (++$hung -ge 2) { $p = [uint32]0; [void][W]::GetWindowThreadProcessId($show, [ref]$p); Log "$($names[$nxt]) window frozen - restarting the kiosk browser"; Stop-Process -Id $p -Force -ErrorAction SilentlyContinue; $hung = 0 }
    continue
  }
  $hung = 0
  [W]::ShowWindow($show, 3) | Out-Null                             # SW_MAXIMIZE (stays full-screen)
  foreach ($o in $names) { if ($o -ne $names[$nxt]) { $h = FindWin $o; if ($h -ne [IntPtr]::Zero) { [W]::ShowWindow($h, 6) | Out-Null } } }  # SW_MINIMIZE the rest
  $cur = $nxt
  $reopens = 0   # only crashes in a row count toward the give-up limit
}
