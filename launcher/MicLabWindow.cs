// MicLab.exe - the Mic Lab's own window (built on the PC by Setup with the C# compiler that ships with Windows,
// like the Beat Lab's). A real Windows program: its own window, icon and title bar, showing the Mic Lab's page through
// WebView2 (the display component built into Windows) - no browser, no tabs.
// The sound itself runs in the background program (in the tray, next to the clock): closing this window only closes
// the window - your mic keeps working. If the background program isn't running, this starts it.
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Net;
using System.Runtime.InteropServices;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

[assembly: System.Reflection.AssemblyTitle("MooNxShaDoOW's Mic Lab")]
[assembly: System.Reflection.AssemblyProduct("MooNxShaDoOW's Mic Lab")]
[assembly: System.Reflection.AssemblyCompany("MooNxShaDoOW")]
[assembly: System.Reflection.AssemblyVersion("1.0.0.0")]

class MicLabWindow : Form
{
    const string Name_ = "MooNxShaDoOW's Mic Lab";
    static int Port = 8790;
    static string Url { get { return "http://127.0.0.1:" + Port + "/"; } }

    readonly string root, userDir, stateFile;
    WebView2 web;
    bool active = true, helloSeen, nativeFrame;
    int reloads;

    [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr h, int attr, ref int val, int size);
    [StructLayout(LayoutKind.Sequential)] struct MARGINS { public int L, R, T, B; }
    [DllImport("dwmapi.dll")] static extern int DwmExtendFrameIntoClientArea(IntPtr h, ref MARGINS m);
    [StructLayout(LayoutKind.Sequential)] struct RECT { public int Left, Top, Right, Bottom; }
    [DllImport("user32.dll")] static extern bool IsZoomed(IntPtr h);
    [DllImport("user32.dll")] static extern int GetSystemMetrics(int i);
    [DllImport("user32.dll")] static extern bool ReleaseCapture();
    [DllImport("user32.dll")] static extern IntPtr SendMessage(IntPtr h, int msg, IntPtr w, IntPtr l);
    [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr h, IntPtr after, int x, int y, int cx, int cy, uint flags);
    [DllImport("user32.dll")] static extern IntPtr FindWindow(string cls, string title);
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr h, int cmd);
    [DllImport("user32.dll")] static extern bool IsIconic(IntPtr h);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int RegisterWindowMessage(string name);
    [DllImport("user32.dll")] static extern bool PostMessage(IntPtr h, int msg, IntPtr w, IntPtr l);
    [DllImport("user32.dll")] static extern bool AllowSetForegroundWindow(int pid);
    [DllImport("user32.dll")] static extern int GetWindowThreadProcessId(IntPtr h, out int pid);
    // 20 Dec (MooNxShaDoOW: "if minimized and opened from the system tray it loads blank"): the second start used to
    // restore the window from outside (ShowWindow) - the page inside never woke up. Now it asks the window to come back
    // by itself (this message), and the window wakes its page up after every restore.
    static readonly int ShowMsg = RegisterWindowMessage("MooNxShaDoOWsMicLab.Show");
    FormWindowState lastState = FormWindowState.Normal;
    [DllImport("user32.dll")] static extern bool SetProcessDPIAware();

    public MicLabWindow()
    {
        root = Path.GetDirectoryName(Application.ExecutablePath);
        userDir = Path.Combine(root, "user");
        stateFile = Path.Combine(userDir, "window.txt");
        Text = Name_;
        try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch { }
        BackColor = Color.FromArgb(10, 10, 16);
        MinimumSize = new Size(380, 520);
        MaximizeBox = false;
        StartPosition = FormStartPosition.CenterScreen;
        Size = new Size(470, 860);
        RestoreBounds_();
        web = new WebView2 { Dock = DockStyle.Fill, DefaultBackgroundColor = Color.FromArgb(11, 10, 18) };
        Controls.Add(web);
        Load += OnLoad;
        FormClosing += OnClosing;
        Resize += (o, a) =>
        {
            Padding = new Padding(0, nativeFrame ? 0 : 4, 0, 0);
            if (lastState == FormWindowState.Minimized && WindowState != FormWindowState.Minimized) WakePage();
            lastState = WindowState;
        };
        Activated += (o, a) => { active = true; SendState(); };
        Deactivate += (o, a) => { active = false; SendState(); };
    }

    // ---- own title bar: the Windows caption is removed (WM_NCCALCSIZE) but the frame stays, so resizing, Snap,
    // the minimise animation and the shadow keep working (same as the Beat Lab's window).
    protected override void WndProc(ref Message m)
    {
        if (m.Msg == 0x0083 && m.WParam != IntPtr.Zero && !nativeFrame)          // WM_NCCALCSIZE
        {
            var r = (RECT)Marshal.PtrToStructure(m.LParam, typeof(RECT));
            int top = r.Top;
            base.WndProc(ref m);
            r = (RECT)Marshal.PtrToStructure(m.LParam, typeof(RECT));
            r.Top = top + (IsZoomed(Handle) ? GetSystemMetrics(33) + GetSystemMetrics(92) : 0);
            Marshal.StructureToPtr(r, m.LParam, false);
            m.Result = IntPtr.Zero;
            return;
        }
        if (m.Msg == ShowMsg && ShowMsg != 0) { BringBack(); m.Result = (IntPtr)1; return; }
        base.WndProc(ref m);
        if (m.Msg == 0x0084 && (int)m.Result == 1 && !nativeFrame && !IsZoomed(Handle))   // WM_NCHITTEST: top strip resizes
        {
            var p = PointToClient(new Point((short)((long)m.LParam & 0xFFFF), (short)(((long)m.LParam >> 16) & 0xFFFF)));
            if (p.Y < 4) m.Result = (IntPtr)(p.X < 10 ? 13 : p.X > ClientSize.Width - 10 ? 14 : 12);
        }
    }

    protected override void OnHandleCreated(EventArgs e)
    {
        base.OnHandleCreated(e);
        try
        {
            int on = 1; DwmSetWindowAttribute(Handle, 20, ref on, 4);              // dark frame
            int cap = 0x00100A0A; DwmSetWindowAttribute(Handle, 35, ref cap, 4);   // caption colour (Windows 11)
            var mg = new MARGINS { T = 1 }; DwmExtendFrameIntoClientArea(Handle, ref mg);   // keeps the shadow
            SetWindowPos(Handle, IntPtr.Zero, 0, 0, 0, 0, 0x0027);
        }
        catch { }
    }

    void BringBack()                                                     // the tray's Open / a second start
    {
        if (!Visible) Show();
        if (WindowState == FormWindowState.Minimized) WindowState = FormWindowState.Normal;
        Activate();
        WakePage();
    }

    void WakePage()                                                      // the page inside: visible and painted again
    {
        try { web.Visible = false; web.Visible = true; web.Invalidate(); web.Focus(); } catch { }
    }

    void Post(string msg) { try { if (web.CoreWebView2 != null) web.CoreWebView2.PostWebMessageAsString(msg); } catch { } }
    void SendState() { Post("state:" + (TopMost ? 1 : 0) + "," + (active ? 1 : 0)); }

    void OnMessage(string m)
    {
        if (m == "drag") { ReleaseCapture(); SendMessage(Handle, 0x00A1, (IntPtr)2, IntPtr.Zero); }   // WM_NCLBUTTONDOWN, HTCAPTION
        else if (m == "min") WindowState = FormWindowState.Minimized;
        else if (m == "close" || m == "exit") Close();
        else if (m == "pin") { TopMost = !TopMost; SendState(); }
        else if (m == "hello") { helloSeen = true; SendState(); }
    }

    void RestoreBounds_()
    {
        try
        {
            var p = File.ReadAllText(stateFile).Split(new[] { ',' });
            var r = new Rectangle(int.Parse(p[0]), int.Parse(p[1]), int.Parse(p[2]), int.Parse(p[3]));
            if (Screen.FromRectangle(r).WorkingArea.IntersectsWith(r)) { StartPosition = FormStartPosition.Manual; Bounds = r; }
            if (p.Length > 4 && p[4] == "top") TopMost = true;
        }
        catch { }
    }

    static bool Up(int port)
    {
        try
        {
            var rq = (HttpWebRequest)WebRequest.Create("http://127.0.0.1:" + port + "/api/ping");
            rq.Timeout = 700; rq.Proxy = null;
            using (var rs = (HttpWebResponse)rq.GetResponse())
            using (var sr = new StreamReader(rs.GetResponseStream()))
                return rs.StatusCode == HttpStatusCode.OK && sr.ReadToEnd().Contains("miclab");
        }
        catch { return false; }
    }

    // the port the background program wrote down when it started (8790, or the next free one)
    bool FindRunning()
    {
        try { int p; if (int.TryParse(File.ReadAllText(Path.Combine(userDir, "port.txt")).Trim(), out p) && Up(p)) { Port = p; return true; } }
        catch { }
        if (Up(8790)) { Port = 8790; return true; }
        return false;
    }

    void StartBackground()
    {
        if (FindRunning()) return;
        string py = Path.Combine(root, @"runtime\python\pythonw.exe");
        string app = Path.Combine(root, @"miclab\app.py");
        if (!File.Exists(py) || !File.Exists(app))
            throw new FileNotFoundException("The Mic Lab isn't fully installed here - run Setup again.\n\n" + py);
        // the background runs inside this same program (" --background"), so Task Manager shows it under its own name
        // with Python underneath - not as a bare "Python"
        Process.Start(new ProcessStartInfo(Application.ExecutablePath, "--background") { WorkingDirectory = root, UseShellExecute = false, CreateNoWindow = true });
    }

    async void OnLoad(object s, EventArgs e)
    {
        try { StartBackground(); }
        catch (Exception ex) { MessageBox.Show(ex.Message, Name_, MessageBoxButtons.OK, MessageBoxIcon.Error); Close(); return; }
        string failed = null;                       // C# 5 (Windows' own compiler): no "await" inside a catch block
        try
        {
            Directory.CreateDirectory(userDir);
            var env = await CoreWebView2Environment.CreateAsync(null, Path.Combine(userDir, "webview"));
            await web.EnsureCoreWebView2Async(env);
        }
        catch (Exception ex) { failed = ex.Message; }
        if (failed != null)
        {
            if (MessageBox.Show("This PC is missing the Windows WebView2 component (" + failed + ").\n\nOpen the Mic Lab in your browser instead?",
                                Name_, MessageBoxButtons.YesNo, MessageBoxIcon.Warning) == DialogResult.Yes)
            {
                await Task.Run(() => { for (int i = 0; i < 80 && !FindRunning(); i++) Thread.Sleep(250); });
                try { Process.Start(Url); } catch { }
            }
            Close();
            return;
        }
        var cw = web.CoreWebView2;
        cw.Settings.AreDevToolsEnabled = false;
        cw.Settings.AreDefaultContextMenusEnabled = false;
        cw.Settings.IsStatusBarEnabled = false;
        cw.Settings.AreBrowserAcceleratorKeysEnabled = false;
        cw.Settings.IsZoomControlEnabled = false;
        try { cw.Settings.IsNonClientRegionSupportEnabled = true; } catch { }   // title bar dragging/snapping by CSS app-region
        cw.WebMessageReceived += (o, a) => { try { OnMessage(a.TryGetWebMessageAsString() ?? ""); } catch { } };
        cw.NavigationCompleted += (o, a) => SendState();
        cw.NewWindowRequested += (o, a) => { a.Handled = true; try { Process.Start(a.Uri); } catch { } };   // links open outside
        cw.NavigationStarting += (o, a) =>
        {
            if (a.Uri.StartsWith("http://127.0.0.1:", StringComparison.OrdinalIgnoreCase) || a.Uri.StartsWith("data:")) return;
            a.Cancel = true;
            try { Process.Start(a.Uri); } catch { }
        };
        web.NavigateToString("<html><body style='margin:0;background:#0b0a12;color:#9a93ad;font:13px Segoe UI;display:grid;" +
                             "place-items:center;height:100vh'>Starting the Mic Lab…</body></html>");
        bool up = false;
        // 22 Dec: opened while the last Mic Lab was still quitting, the window found the old one, didn't start a new
        // one, and then waited for nothing ("Starting the Mic Lab..." until closed and opened again). Now it starts
        // the engine again every 2 s while nothing answers (a second copy never runs - the engine checks that itself).
        await Task.Run(() =>
        {
            for (int i = 0; i < 240 && !(up = FindRunning()); i++)
            {
                if (i % 8 == 7) { try { StartBackground(); } catch { } }
                Thread.Sleep(250);
            }
        });
        if (IsDisposed) return;
        if (!up)
        {
            MessageBox.Show("The Mic Lab didn't start. Run Setup again, or send the file user\\log.txt.", Name_,
                            MessageBoxButtons.OK, MessageBoxIcon.Warning);
            Close();
            return;
        }
        web.Source = new Uri(Url);
        Watchdog();
    }

    // the page says "hello" once it runs. No hello: reload it (3 times); still nothing: the normal Windows title bar comes
    // back, so the window can always be moved and closed.
    void Watchdog()
    {
        var watch = new System.Windows.Forms.Timer { Interval = 8000 };
        watch.Tick += (o, a) =>
        {
            if (helloSeen || IsDisposed) { watch.Stop(); watch.Dispose(); return; }
            if (reloads < 3) { reloads++; try { web.Reload(); } catch { } return; }
            watch.Stop(); watch.Dispose();
            nativeFrame = true;
            Padding = new Padding(0);
            SetWindowPos(Handle, IntPtr.Zero, 0, 0, 0, 0, 0x0027);
        };
        watch.Start();
    }

    void OnClosing(object s, FormClosingEventArgs e)
    {
        try
        {
            Directory.CreateDirectory(userDir);
            var r = WindowState == FormWindowState.Normal ? Bounds : RestoreBounds;
            File.WriteAllText(stateFile, r.X + "," + r.Y + "," + r.Width + "," + r.Height + "," + (TopMost ? "top" : "normal"));
        }
        catch { }
        try   // tell the background program the window closed (it shows "still running next to the clock" once)
        {
            var rq = (HttpWebRequest)WebRequest.Create(Url + "api/window_closed");
            rq.Method = "POST"; rq.ContentLength = 0; rq.Timeout = 1000; rq.Proxy = null;
            rq.Headers.Add("X-Mic-Lab", "1");
            rq.GetResponse().Close();
        }
        catch { }
    }

    // ---- background mode: "MicLab.exe --background" (Start with Windows, and the window when it's not running yet).
    // Starts the Python part as this program's child inside a Windows job: in Task Manager it all sits under
    // "MooNxShaDoOW's Mic Lab", and ending that ends every part of it (nothing left running on its own).
    [StructLayout(LayoutKind.Sequential)] struct JobBasic
    {
        public long PerProcessUserTimeLimit, PerJobUserTimeLimit; public uint LimitFlags;
        public UIntPtr MinimumWorkingSetSize, MaximumWorkingSetSize; public uint ActiveProcessLimit;
        public UIntPtr Affinity; public uint PriorityClass, SchedulingClass;
    }
    [StructLayout(LayoutKind.Sequential)] struct JobIo { public ulong R, W, O, RB, WB, OB; }
    [StructLayout(LayoutKind.Sequential)] struct JobExtended
    {
        public JobBasic Basic; public JobIo Io;
        public UIntPtr ProcessMemoryLimit, JobMemoryLimit, PeakProcessMemoryUsed, PeakJobMemoryUsed;
    }
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] static extern IntPtr CreateJobObject(IntPtr a, string name);
    [DllImport("kernel32.dll")] static extern bool SetInformationJobObject(IntPtr job, int cls, ref JobExtended info, int size);
    [DllImport("kernel32.dll")] static extern bool AssignProcessToJobObject(IntPtr job, IntPtr process);

    static int RunBackground()
    {
        string dir = Path.GetDirectoryName(Application.ExecutablePath);
        string py = Path.Combine(dir, @"runtime\python\pythonw.exe");
        string app = Path.Combine(dir, @"miclab\app.py");
        if (!File.Exists(py) || !File.Exists(app)) return 1;
        IntPtr job = IntPtr.Zero;
        try
        {
            job = CreateJobObject(IntPtr.Zero, null);
            var info = new JobExtended();
            info.Basic.LimitFlags = 0x2000 | 0x800;                          // KILL_ON_JOB_CLOSE | BREAKAWAY_OK (what it opens for you - a player, a browser - may leave)
            if (!SetInformationJobObject(job, 9, ref info, Marshal.SizeOf(typeof(JobExtended)))) job = IntPtr.Zero;
        }
        catch { job = IntPtr.Zero; }
        using (var p = Process.Start(new ProcessStartInfo(py, "\"" + app + "\" --tray") { WorkingDirectory = dir, UseShellExecute = false, CreateNoWindow = true }))
        {
            try { if (job != IntPtr.Zero) AssignProcessToJobObject(job, p.Handle); } catch { }
            p.WaitForExit();                                                 // Quit in the tray ends Python, then this
            return p.ExitCode;
        }
    }

    [STAThread]
    static int Main(string[] args)
    {
        if (Array.IndexOf(args, "--background") >= 0) return RunBackground();
        try { SetProcessDPIAware(); } catch { }
        bool first;
        using (new Mutex(true, "MooNxShaDoOWsMicLab.Window", out first))
        {
            if (!first)    // already open: bring it to the front
            {
                var h = FindWindow(null, Name_);
                if (h != IntPtr.Zero)
                {
                    int pid; GetWindowThreadProcessId(h, out pid);
                    try { AllowSetForegroundWindow(pid); } catch { }      // this start was the click: let it come forward
                    if (ShowMsg == 0 || !PostMessage(h, ShowMsg, IntPtr.Zero, IntPtr.Zero))
                    {
                        ShowWindow(h, IsIconic(h) ? 9 : 5); SetForegroundWindow(h);   // (an older window: the old way)
                    }
                }
                return 0;
            }
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new MicLabWindow());
        }
        return 0;
    }
}
