// MicLab.exe - the Mic Lab's own window (built on the PC by Setup with the C# compiler that ships with Windows,
// like the Beat Lab's). A real Windows program: its own window, icon and title bar, showing the Mic Lab's page through
// WebView2 (the display component built into Windows) - no browser, no tabs.
// The sound itself runs in the Python part (in the tray, next to the clock): closing this window only closes the
// window - your mic keeps working.
// v2 ("make all its processing show up in one place in Task Manager"): there is ONE MicLab.exe. It starts the Python part
// and shows the window, so Task Manager lists everything under one "MooNxShaDoOW's Mic Lab". Any later start only asks
// the running one to show its window, and leaves.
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
[assembly: System.Reflection.AssemblyVersion("2.0.0.0")]

class MicLabWindow : Form
{
    const string Name_ = "MooNxShaDoOW's Mic Lab";
    static int Port = 8790;
    static string Url { get { return "http://127.0.0.1:" + Port + "/"; } }

    readonly string root, userDir, stateFile;
    WebView2 web;
    bool active = true, helloSeen, nativeFrame;
    int reloads;
    public bool Loaded;                                                  // the Mic Lab's page was opened (not "Starting..." any more)

    [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr h, int attr, ref int val, int size);
    [StructLayout(LayoutKind.Sequential)] struct MARGINS { public int L, R, T, B; }
    [DllImport("dwmapi.dll")] static extern int DwmExtendFrameIntoClientArea(IntPtr h, ref MARGINS m);
    [StructLayout(LayoutKind.Sequential)] struct RECT { public int Left, Top, Right, Bottom; }
    [DllImport("user32.dll")] static extern bool IsZoomed(IntPtr h);
    [DllImport("user32.dll")] static extern int GetSystemMetrics(int i);
    [DllImport("user32.dll")] static extern bool ReleaseCapture();
    [DllImport("user32.dll")] static extern IntPtr SendMessage(IntPtr h, int msg, IntPtr w, IntPtr l);
    [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr h, IntPtr after, int x, int y, int cx, int cy, uint flags);
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr h);
    // 20 Dec (MooNxShaDoOW: "if minimized and opened from the system tray it loads blank"): the second start used to
    // restore the window from outside (ShowWindow) - the page inside never woke up. Now the window comes back by itself
    // (BringBack), and wakes its page up after every restore.
    FormWindowState lastState = FormWindowState.Normal;
    readonly MicLabHost host;

    public MicLabWindow(MicLabHost host_)
    {
        host = host_;
        root = Path.GetDirectoryName(Application.ExecutablePath);
        userDir = Path.Combine(root, "user");
        stateFile = Path.Combine(userDir, "window.txt");
        Text = Name_;
        try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch { }
        BackColor = Color.FromArgb(10, 10, 16);
        float k = 1f;                                                    // 150 % display scaling: everything inside is bigger, so is the window
        try { using (var g = Graphics.FromHwnd(IntPtr.Zero)) k = Math.Max(1f, g.DpiX / 96f); } catch { }
        var area = Screen.PrimaryScreen.WorkingArea;
        MinimumSize = new Size(Math.Min((int)(380 * k), area.Width), Math.Min((int)(520 * k), area.Height));
        MaximizeBox = false;
        StartPosition = FormStartPosition.CenterScreen;
        Size = new Size(Math.Min((int)(470 * k), area.Width), Math.Min((int)(860 * k), area.Height));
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

    public void BringBack()                                              // the tray's Open / a second start
    {
        if (!Visible) Show();
        if (WindowState == FormWindowState.Minimized) WindowState = FormWindowState.Normal;
        Activate();
        SetForegroundWindow(Handle);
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
            {
                string d = sr.ReadToEnd();                               // ours - not the one of another signed-in Windows user
                return rs.StatusCode == HttpStatusCode.OK && d.Contains("miclab") &&
                       (!d.Contains("\"session\"") || d.Contains("\"session\": " + Process.GetCurrentProcess().SessionId + "}"));
            }
        }
        catch { return false; }
    }

    // the port the background program wrote down when it started (8790, or the next free one)
    public static bool FindRunning()
    {
        string userDir = Path.Combine(Path.GetDirectoryName(Application.ExecutablePath), "user");
        try { int p; if (int.TryParse(File.ReadAllText(Path.Combine(userDir, "port.txt")).Trim(), out p) && Up(p)) { Port = p; return true; } }
        catch { }
        if (Up(8790)) { Port = 8790; return true; }
        return false;
    }

    // web links open in your own browser, started by Windows itself - not as a part of the Mic Lab
    static void OpenOutside(string url)
    {
        Uri u;
        if (!Uri.TryCreate(url, UriKind.Absolute, out u) || (u.Scheme != "http" && u.Scheme != "https")) return;
        try { Process.Start("explorer.exe", "\"" + u.AbsoluteUri + "\""); } catch { }
    }

    async void OnLoad(object s, EventArgs e)
    {
        try { host.EnsureEngine(); }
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
                OpenOutside(Url);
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
        cw.NewWindowRequested += (o, a) => { a.Handled = true; OpenOutside(a.Uri); };   // links open outside
        cw.NavigationStarting += (o, a) =>
        {
            if (a.Uri.StartsWith("http://127.0.0.1:", StringComparison.OrdinalIgnoreCase) || a.Uri.StartsWith("data:")) return;
            a.Cancel = true;
            OpenOutside(a.Uri);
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
                if (i % 8 == 7) { try { host.EnsureEngine(); } catch { } }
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
        Loaded = true;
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
        if (!host.EngineRuns) return;
        try   // tell the background program the window closed (it shows "still running next to the clock" once)
        {
            var rq = (HttpWebRequest)WebRequest.Create(Url + "api/window_closed");
            rq.Method = "POST"; rq.ContentLength = 0; rq.Timeout = 1000; rq.Proxy = null;
            rq.Headers.Add("X-Mic-Lab", "1");
            rq.GetResponse().Close();
        }
        catch { }
    }
}

// The one Mic Lab program: a hidden window that other starts can talk to, the Python part as its child, and the window
// when you want to see it. "--background" (Start with Windows) starts without the window.
// The Python part runs inside a Windows job: ending the Mic Lab in Task Manager ends every part of it (nothing is left
// running on its own), and Quit in the tray ends Python, then this.
class MicLabHost : NativeWindow
{
    const string Title = "MooNxShaDoOWsMicLab.Host";
    const int EngineLeftMsg = 0x8001;                                         // WM_APP + 1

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
    [DllImport("user32.dll")] static extern bool SetProcessDPIAware();
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern IntPtr FindWindow(string cls, string title);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int RegisterWindowMessage(string name);
    [DllImport("user32.dll")] static extern bool PostMessage(IntPtr h, int msg, IntPtr w, IntPtr l);
    [DllImport("user32.dll")] static extern IntPtr SendMessageTimeout(IntPtr h, int msg, IntPtr w, IntPtr l, uint flags, uint ms, out IntPtr result);
    [DllImport("user32.dll")] static extern bool AllowSetForegroundWindow(int pid);
    [DllImport("user32.dll")] static extern int GetWindowThreadProcessId(IntPtr h, out int pid);
    static readonly int ShowMsg = RegisterWindowMessage("MooNxShaDoOWsMicLab.Show2");

    readonly string dir = Path.GetDirectoryName(Application.ExecutablePath);
    readonly object gate = new object();
    IntPtr job = IntPtr.Zero;
    Process engine;
    DateTime started;
    int again;
    volatile bool leaving;
    bool restarting, shown;
    DateTime asked = DateTime.MinValue;                                       // opened while the engine is (perhaps) quitting
    MicLabWindow window;

    public bool EngineRuns
    {
        get { try { return !leaving && ((engine != null && !engine.HasExited) || MicLabWindow.FindRunning()); } catch { return false; } }
    }

    void MakeJob()
    {
        try
        {
            job = CreateJobObject(IntPtr.Zero, null);
            var info = new JobExtended();
            info.Basic.LimitFlags = 0x2000 | 0x800;                          // KILL_ON_JOB_CLOSE | BREAKAWAY_OK (what it opens for you - a player, a browser - may leave)
            if (!SetInformationJobObject(job, 9, ref info, Marshal.SizeOf(typeof(JobExtended)))) job = IntPtr.Zero;
        }
        catch { job = IntPtr.Zero; }
    }

    // The power went during an update: the version from before comes back, by itself (the Beat Lab's lesson). Setup leaves
    // "working.txt" from its backup until the new version was opened once; while Setup still works, it holds its mutex.
    void UndoHalfAnUpdate()
    {
        string up = Path.Combine(dir, @"user\update"), mark = Path.Combine(up, "working.txt"), old = Path.Combine(up, "old");
        if (!File.Exists(mark)) return;
        try
        {
            using (var m = new Mutex(false, "MooNxShaDoOWsMicLab.Setup"))
            {
                try { if (!m.WaitOne(0)) return; } catch (AbandonedMutexException) { }
                try
                {
                    string rt = Path.Combine(dir, "runtime"), was = Path.Combine(old, "runtime");
                    if (Directory.Exists(was)) { if (Directory.Exists(rt)) Directory.Delete(rt, true); Directory.Move(was, rt); }
                    foreach (var d in new[] { "miclab", "launcher" }) CopyDir(Path.Combine(old, d), Path.Combine(dir, d));
                    string v = File.ReadAllText(mark).Trim();
                    File.Delete(mark);
                    File.WriteAllText(Path.Combine(up, "result.txt"), "failed|" + v + "|it was cut off - the version from before is back");
                }
                finally { m.ReleaseMutex(); }
            }
        }
        catch { }
    }

    static void CopyDir(string from, string to)
    {
        if (!Directory.Exists(from)) return;
        Directory.CreateDirectory(to);
        foreach (var f in Directory.GetFiles(from)) File.Copy(f, Path.Combine(to, Path.GetFileName(f)), true);
        foreach (var d in Directory.GetDirectories(from)) CopyDir(d, Path.Combine(to, Path.GetFileName(d)));
    }

    // starts the Python part unless it runs already (it checks by itself that it's the only one)
    public void EnsureEngine()
    {
        lock (gate)
        {
            if (leaving || (engine != null && !engine.HasExited)) return;
            if (engine != null && MicLabWindow.FindRunning()) return;
            string py = Path.Combine(dir, @"runtime\python\pythonw.exe");
            string app = Path.Combine(dir, @"miclab\app.py");
            if (!File.Exists(py) || !File.Exists(app))
                throw new FileNotFoundException("The Mic Lab isn't fully installed here - run Setup again.\n\n" + py);
            var p = Process.Start(new ProcessStartInfo(py, "\"" + app + "\" --tray" + (shown ? " --shown" : "")) { WorkingDirectory = dir, UseShellExecute = false, CreateNoWindow = true });
            try { if (job != IntPtr.Zero) AssignProcessToJobObject(job, p.Handle); } catch { }
            engine = p;
            started = DateTime.UtcNow;
            p.Exited += (o, a) => PostMessage(Handle, EngineLeftMsg, IntPtr.Zero, IntPtr.Zero);
            p.EnableRaisingEvents = true;
        }
    }

    void EngineLeft()
    {
        if (leaving || (engine != null && !engine.HasExited)) return;
        int code = 0;
        try { code = engine.ExitCode; } catch { }
        // it crashed (Windows' own error codes, 0xC.......; not Quit, not ended by hand): your mic comes back by itself
        if (code < -1000000 && again < 3 && (DateTime.UtcNow - started).TotalSeconds > 20)
        {
            again++;
            try { EnsureEngine(); return; } catch { }
        }
        if (window != null && MicLabWindow.FindRunning()) return;             // another one is doing the work: the window shows that
        if (window != null && (DateTime.UtcNow - started).TotalSeconds < 20 && code != 0) return;   // it didn't start: the window says so
        Leave();
    }

    void Leave()
    {
        // you opened it while it was still quitting: start again instead of leaving. (Asked here, last: the checks before
        // this take a moment, and Windows delivers another start's question in between.)
        if ((DateTime.UtcNow - asked).TotalSeconds < 10)
        {
            asked = DateTime.MinValue;
            try
            {
                EnsureEngine();
                if (window != null && window.Loaded) { restarting = true; window.Close(); }
                restarting = false;
                ShowTheWindow();
                return;
            }
            catch { restarting = false; }
        }
        leaving = true;
        if (window != null) { try { window.Close(); } catch { } }
        Application.ExitThread();
    }

    void ShowTheWindow()
    {
        if (window != null) { window.BringBack(); return; }
        window = new MicLabWindow(this);
        window.FormClosed += (o, a) =>
        {
            var w = window;
            window = null;
            w.Dispose();                                                     // the display parts (WebView2) end with it
            if (!leaving && !restarting && (engine == null || engine.HasExited)) Leave();
        };
        window.Show();
        window.BringBack();
    }

    protected override void WndProc(ref Message m)
    {
        if (m.Msg == ShowMsg && ShowMsg != 0)
        {
            if (leaving) { m.Result = (IntPtr)2; return; }
            m.Result = (IntPtr)1;
            if (m.WParam != IntPtr.Zero)
            {
                var now = DateTime.UtcNow;
                asked = now;
                ThreadPool.QueueUserWorkItem(o => { if (MicLabWindow.FindRunning() && asked == now) asked = DateTime.MinValue; });   // it answers: not quitting
                PostMessage(Handle, EngineLeftMsg + 1, IntPtr.Zero, IntPtr.Zero);   // answer first, then show it
            }
            return;
        }
        if (m.Msg == EngineLeftMsg) { EngineLeft(); return; }
        if (m.Msg == EngineLeftMsg + 1) { if (!leaving) ShowTheWindow(); return; }
        base.WndProc(ref m);
    }

    int Run(bool show)
    {
        shown = show;                                                    // (a new version waiting to go in opens the same way again)
        CreateHandle(new CreateParams { Caption = Title });
        MakeJob();
        UndoHalfAnUpdate();
        try { EnsureEngine(); }
        catch (Exception ex)
        {
            if (show) MessageBox.Show(ex.Message, "MooNxShaDoOW's Mic Lab", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
        if (show) ShowTheWindow();
        Application.Run();
        leaving = true;
        try { if (engine != null) engine.WaitForExit(4000); } catch { }       // it closes your mic and the cable properly
        return 0;
    }

    [STAThread]
    static int Main(string[] args)
    {
        bool show = Array.IndexOf(args, "--background") < 0;
        try { SetProcessDPIAware(); } catch { }
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        using (var only = new Mutex(false, "MooNxShaDoOWsMicLab.Host"))
        {
            for (int i = 0; i < 100; i++)                                    // the last one may still be quitting: up to 25 s
            {
                bool mine;
                try { mine = only.WaitOne(i == 0 ? 0 : 250); } catch (AbandonedMutexException) { mine = true; }
                if (mine)
                {
                    try { return new MicLabHost().Run(show); }
                    finally { try { only.ReleaseMutex(); } catch { } }
                }
                var h = FindWindow(null, Title);
                if (h == IntPtr.Zero) continue;
                int pid; GetWindowThreadProcessId(h, out pid);
                try { AllowSetForegroundWindow(pid); } catch { }              // this start was the click: let it come forward
                IntPtr got;
                if (SendMessageTimeout(h, ShowMsg, (IntPtr)(show ? 1 : 0), IntPtr.Zero, 2, 2000, out got) != IntPtr.Zero && got == (IntPtr)1) return 0;
            }
        }
        return 1;
    }
}
