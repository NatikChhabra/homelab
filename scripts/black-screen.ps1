# Solid black desktop, then switch the panel off. Must run in the logged-in session.
Add-Type @'
using System; using System.Runtime.InteropServices;
public static class B {
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern bool SystemParametersInfo(int a, int b, string c, int d);
  [DllImport("user32.dll")] public static extern bool SetSysColors(int n, int[] i, int[] c);
  [DllImport("user32.dll")] public static extern IntPtr SendMessageTimeout(IntPtr h, uint m, IntPtr w, IntPtr l, uint f, uint t, out IntPtr r);
}
'@
$c = [B]::SetSysColors(1, @(1), @(0))
$w = [B]::SystemParametersInfo(20, 0, '', 3)
Start-Sleep 2
$r = [IntPtr]::Zero
$m = [B]::SendMessageTimeout([IntPtr]0xffff, 0x112, [IntPtr]0xF170, [IntPtr]2, 2, 1000, [ref]$r)
"$(Get-Date -Format s) session $((Get-Process -Id $PID).SessionId) color=$c wallpaper=$w monitor-off=$m" | Add-Content C:\ServerData\Stacks\logs\black-screen.log
