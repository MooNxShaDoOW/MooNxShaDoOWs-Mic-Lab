// Setup.exe / Uninstall.exe for MooNxShaDoOW's Mic Lab - one program, the file name decides which it is (like the Beat Lab).
// Setup: pick a folder, it copies the Mic Lab there, downloads Python and 7 small packages (each checked against its
// fingerprint), builds the Mic Lab's own window with the C# compiler that ships with Windows, adds shortcuts and an
// entry in Windows' "Apps & features", and checks everything works. No PowerShell, no admin rights needed.
// Uninstall: removes only what Setup put there (your settings can stay).
// Setup.exe /update "folder" show|quiet: the Mic Lab updating itself (miclab\updater.py). No questions; the old version is kept
// until the new one passed its test, and comes back if anything goes wrong.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.IO.Compression;
using System.Net;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;
using System.Text;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: System.Reflection.AssemblyTitle("MooNxShaDoOW's Mic Lab - Setup")]
[assembly: System.Reflection.AssemblyProduct("MooNxShaDoOW's Mic Lab")]
[assembly: System.Reflection.AssemblyCompany("MooNxShaDoOW")]
[assembly: System.Reflection.AssemblyVersion("2.0.0.0")]

static class Info
{
    public const string Name = "MooNxShaDoOW's Mic Lab";
    public const string Version = "2.0.0";
    public const string Folder = "MooNxShaDoOWs Mic Lab";
    public const string UninstallKey = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\MooNxShaDoOWsMicLab";
    public const string RunKey = @"Software\Microsoft\Windows\CurrentVersion\Run";
    public const string RunName = "MooNxShaDoOWsMicLab";
    public const string Shortcut = "MooNxShaDoOW's Mic Lab.lnk";
    public const string PyVer = "3.12.10";
    public const string PyUrl = "https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip";
    // The voice cleaner (DeepFilterNet3, 12.9 MB) isn't in the small Setup zip: it comes from this repository, pinned to
    // one commit and checked against its SHA-256 fingerprint like every other download.
    public const string ModelUrl = "https://raw.githubusercontent.com/MooNxShaDoOW/MooNxShaDoOWs-Mic-Lab/48b130fa48b248ee49094fad740ab58855d045c6/models/denoiser_model.onnx";
    public const string ModelSha = "b758c49d6708a5b7979e3de185705a8a4915076c862fb17b1b304d9a72b75cdc";
    // Microsoft's window parts: this very version, checked by fingerprint AND Microsoft's signature
    public const string WebView2Url = "https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/1.0.4402.50/microsoft.web.webview2.1.0.4402.50.nupkg";
    public static readonly string[][] WebView2 = {
        new[] { "Microsoft.Web.WebView2.Core.dll", "e0d7ce1a7cd11f5ba3ca15986eef8fee405b40b72aa69d0fa98030baa910b9e7" },
        new[] { "Microsoft.Web.WebView2.WinForms.dll", "8427511721a4cb7ada8d0e4466a46ef34106a20f9dfdf51f3ff0b12d969ec494" },
        new[] { "WebView2Loader.dll", "aab9cedc175f7c4173a864e4d8b5708ccde7a2bd5fd07ea7365e85944e6aaff3" },
    };
    // the packages, exactly these files - their SHA-256 fingerprints as published on pypi.org
    public static readonly string[][] Wheels = {
        new[] { "cffi-1.17.1-cp312-cp312-win_amd64.whl", "https://files.pythonhosted.org/packages/50/b9/db34c4755a7bd1cb2d1603ac3863f22bcecbd1ba29e5ee841a4bc510b294/cffi-1.17.1-cp312-cp312-win_amd64.whl", "51392eae71afec0d0c8fb1a53b204dbb3bcabcb3c9b807eedf3e1e6ccf2de903" },
        new[] { "numpy-2.2.6-cp312-cp312-win_amd64.whl", "https://files.pythonhosted.org/packages/36/fa/8c9210162ca1b88529ab76b41ba02d433fd54fecaf6feb70ef9f124683f1/numpy-2.2.6-cp312-cp312-win_amd64.whl", "c1f9540be57940698ed329904db803cf7a402f3fc200bfe599334c9bd84a40b2" },
        new[] { "onnxruntime-1.22.1-cp312-cp312-win_amd64.whl", "https://files.pythonhosted.org/packages/5d/54/7139d463bb0a312890c9a5db87d7815d4a8cce9e6f5f28d04f0b55fcb160/onnxruntime-1.22.1-cp312-cp312-win_amd64.whl", "6a64291d57ea966a245f749eb970f4fa05a64d26672e05a83fdb5db6b7d62f87" },
        new[] { "pillow-11.3.0-cp312-cp312-win_amd64.whl", "https://files.pythonhosted.org/packages/8c/ce/e7dfc873bdd9828f3b6e5c2bbb74e47a98ec23cc5c74fc4e54462f0d9204/pillow-11.3.0-cp312-cp312-win_amd64.whl", "a6444696fce635783440b7f7a9fc24b3ad10a9ea3f0ab66c5905be1c19ccf17d" },
        new[] { "pystray-0.19.5-py2.py3-none-any.whl", "https://files.pythonhosted.org/packages/5c/64/927a4b9024196a4799eba0180e0ca31568426f258a4a5c90f87a97f51d28/pystray-0.19.5-py2.py3-none-any.whl", "a0c2229d02cf87207297c22d86ffc57c86c227517b038c0d3c59df79295ac617" },
        new[] { "six-1.17.0-py2.py3-none-any.whl", "https://files.pythonhosted.org/packages/b7/ce/149a00dd41f10bc29e5921b496af8b574d8413afcd5e30dfa0ed46c2cc5e/six-1.17.0-py2.py3-none-any.whl", "4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274" },
        new[] { "sounddevice-0.5.2-py3-none-win_amd64.whl", "https://files.pythonhosted.org/packages/e1/3e/61d88e6b0a7383127cdc779195cb9d83ebcf11d39bc961de5777e457075e/sounddevice-0.5.2-py3-none-win_amd64.whl", "e18944b767d2dac3771a7771bdd7ff7d3acd7d334e72c4bedab17d1aed5dbc22" },
    };
    // what Setup puts in the install folder (Uninstall removes only these)
    public static readonly string[] AppDirs = { "miclab", "models", "launcher", "runtime" };
    // Windows' .NET 4.8 only has the char[] versions of TrimEnd/Split (a single-char overload compiles here with Mono but
    // crashes on Windows with MissingMethodException) - always pass a char array.
    public static readonly char[] Slash = { '\\' };
    public static readonly string[] AppFiles = { "MicLab.exe", "Uninstall.exe", "icon.ico", "LICENSE", "CREDITS.md", "README.md", "GUIDE.md", "GUIDE.ar.md",
        "Microsoft.Web.WebView2.Core.dll", "Microsoft.Web.WebView2.WinForms.dll", "WebView2Loader.dll", "MicLab.exe.log" };

    public static readonly Color Bg = Color.FromArgb(13, 11, 20), Card = Color.FromArgb(22, 19, 31), Line = Color.FromArgb(42, 37, 56);
    public static readonly Color Tx = Color.FromArgb(236, 233, 245), Mu = Color.FromArgb(154, 147, 173);
    public static readonly Color A1 = Color.FromArgb(139, 92, 246), A2 = Color.FromArgb(34, 211, 238);
    public static readonly Color Warn = Color.FromArgb(251, 191, 36), Bad = Color.FromArgb(251, 113, 133), Ok = Color.FromArgb(52, 211, 153);

    public static string InstalledAt()
    {
        try
        {
            using (var k = Registry.CurrentUser.OpenSubKey(UninstallKey))
            {
                var p = k == null ? null : k.GetValue("InstallLocation") as string;
                return !string.IsNullOrEmpty(p) && Directory.Exists(p) ? p : null;
            }
        }
        catch { return null; }
    }

    // ask a running Mic Lab to quit (it listens on 127.0.0.1 only), then make sure its window is gone too
    static List<Process> Ours(string dir)
    {
        var l = new List<Process>();
        foreach (var name in new[] { "MicLab", "pythonw", "python" })
            foreach (var p in Process.GetProcessesByName(name))
                try { if (p.MainModule.FileName.StartsWith(dir.TrimEnd(Info.Slash) + "\\", StringComparison.OrdinalIgnoreCase)) l.Add(p); } catch { }
        return l;
    }

    // only one Setup, update or Uninstall works at a time (the Beat Lab's lesson: two in one folder break each other)
    static Mutex busy;
    public static bool Mine(int wait)
    {
        if (busy != null) return true;
        var m = new Mutex(false, "MooNxShaDoOWsMicLab.Setup");
        bool got;
        try { got = m.WaitOne(wait); } catch (AbandonedMutexException) { got = true; }
        if (got) busy = m; else m.Dispose();
        return got;
    }
    public static void Release() { if (busy == null) return; try { busy.ReleaseMutex(); } catch { } busy.Dispose(); busy = null; }

    static bool Same(string a, string b)
    {
        return a != null && b != null && string.Equals(a.Trim().TrimEnd(Slash), b.Trim().TrimEnd(Slash), StringComparison.OrdinalIgnoreCase);
    }
    // shortcuts and Windows' entries that belong to a Mic Lab in ANOTHER folder are left alone
    public static bool LnkIsFor(string lnk, string dir)
    {
        if (!File.Exists(lnk)) return false;
        var link = (IShellLinkW)new ShellLink();
        try
        {
            ((System.Runtime.InteropServices.ComTypes.IPersistFile)link).Load(lnk, 0);
            var b = new StringBuilder(1024);
            link.GetWorkingDirectory(b, b.Capacity);
            return Same(b.ToString(), dir);
        }
        catch { return false; }
        finally { Marshal.ReleaseComObject(link); }
    }
    public static bool EntryIsFor(string dir)
    {
        try { using (var k = Registry.CurrentUser.OpenSubKey(UninstallKey)) return k != null && Same(k.GetValue("InstallLocation") as string, dir); }
        catch { return false; }
    }
    public static bool StartsWithWindows(string dir)
    {
        try
        {
            using (var k = Registry.CurrentUser.OpenSubKey(RunKey))
            {
                var v = k == null ? null : k.GetValue(RunName) as string;
                return v != null && v.IndexOf(dir.TrimEnd(Slash) + "\\", StringComparison.OrdinalIgnoreCase) >= 0;
            }
        }
        catch { return false; }
    }

    // a virus scanner looks at every new file for a moment: try again before giving up
    public static void Patient(Action a)
    {
        for (int i = 0; ; i++)
            try { a(); return; }
            catch (Exception e) { if (i >= 9 || !(e is IOException || e is UnauthorizedAccessException)) throw; Thread.Sleep(300); }
    }
    public static void CopyFile(string from, string to)
    {
        Patient(() =>
        {
            if (File.Exists(to) && (File.GetAttributes(to) & FileAttributes.ReadOnly) != 0) File.SetAttributes(to, FileAttributes.Normal);
            File.Copy(from, to, true);
        });
    }

    public static void StopRunning(string dir)
    {
        if (Ours(dir).Count == 0) return;                                    // (a Mic Lab in another folder is left alone)
        int port = 0;                                                        // (never guess: another Mic Lab may listen on 8790)
        try { int p; if (int.TryParse(File.ReadAllText(Path.Combine(dir, @"user\port.txt")).Trim(), out p)) port = p; } catch { }
        if (port > 0) try
        {
            var rq = (HttpWebRequest)WebRequest.Create("http://127.0.0.1:" + port + "/api/quit");
            rq.Method = "POST"; rq.ContentType = "application/json"; rq.Timeout = 2000; rq.Proxy = null;
            rq.Headers.Add("X-Mic-Lab", "1");
            var b = Encoding.ASCII.GetBytes("{}");
            rq.ContentLength = b.Length;
            using (var s = rq.GetRequestStream()) s.Write(b, 0, b.Length);
            rq.GetResponse().Close();
        }
        catch { }
        for (int i = 0; port > 0 && i < 20 && Ours(dir).Count > 0; i++) Thread.Sleep(200);       // it closes your mic and the cable properly
        foreach (var p in Ours(dir)) try { p.Kill(); p.WaitForExit(3000); } catch { }
    }

    // a part of Windows that games usually bring along: the voice cleaner can't start without it
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)] static extern IntPtr LoadLibraryEx(string file, IntPtr none, uint flags);
    [DllImport("kernel32.dll")] static extern bool FreeLibrary(IntPtr h);
    public const string VcUrl = "https://aka.ms/vs/17/release/vc_redist.x64.exe";
    public static bool VcHere()
    {
        foreach (var n in new[] { "msvcp140.dll", "msvcp140_1.dll", "vcruntime140.dll", "vcruntime140_1.dll" })
        {
            var h = LoadLibraryEx(n, IntPtr.Zero, 0x800);                    // only from Windows' own folder
            if (h == IntPtr.Zero) return false;
            FreeLibrary(h);
        }
        return true;
    }

    public static string Signer(string file)
    {
        try { return X509Certificate.CreateFromSignedFile(file).Subject; } catch { return ""; }
    }

    // 30 Dec (audit): the old way (WScript.Shell) can't write Arabic letters on an English Windows - with an Arabic user name
    // there were no shortcuts, and nobody was told. This one is Windows' own, and takes every language.
    [ComImport, Guid("000214F9-0000-0000-C000-000000000046"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IShellLinkW
    {
        void GetPath([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder f, int n, IntPtr d, uint fl);
        void GetIDList(out IntPtr p);
        void SetIDList(IntPtr p);
        void GetDescription([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder s, int n);
        void SetDescription([MarshalAs(UnmanagedType.LPWStr)] string s);
        void GetWorkingDirectory([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder s, int n);
        void SetWorkingDirectory([MarshalAs(UnmanagedType.LPWStr)] string s);
        void GetArguments([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder s, int n);
        void SetArguments([MarshalAs(UnmanagedType.LPWStr)] string s);
        void GetHotkey(out short k);
        void SetHotkey(short k);
        void GetShowCmd(out int c);
        void SetShowCmd(int c);
        void GetIconLocation([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder s, int n, out int i);
        void SetIconLocation([MarshalAs(UnmanagedType.LPWStr)] string s, int i);
        void SetRelativePath([MarshalAs(UnmanagedType.LPWStr)] string s, uint r);
        void Resolve(IntPtr h, uint f);
        void SetPath([MarshalAs(UnmanagedType.LPWStr)] string s);
    }
    [ComImport, Guid("00021401-0000-0000-C000-000000000046")] class ShellLink { }

    public static void Shortcut_(string lnk, string target, string args, string workdir, string icon)
    {
        var link = (IShellLinkW)new ShellLink();
        try
        {
            link.SetPath(target); link.SetArguments(args); link.SetWorkingDirectory(workdir); link.SetIconLocation(icon, 0);
            link.SetDescription(Name + " - clean mic, tone and pitch");
            ((System.Runtime.InteropServices.ComTypes.IPersistFile)link).Save(lnk, true);
        }
        finally { Marshal.ReleaseComObject(link); }
    }

    public static string DesktopLnk() { return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory), Shortcut); }
    public static string StartLnk() { return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), Shortcut); }
}

// ------------------------------------------------------------------------------------------------- look & feel
class Btn : Button
{
    public bool Primary;
    public Btn(string text, bool primary)
    {
        Text = text; Primary = primary;
        FlatStyle = FlatStyle.Flat; FlatAppearance.BorderSize = primary ? 0 : 1; FlatAppearance.BorderColor = Info.Line;
        BackColor = primary ? Info.A1 : Info.Card; ForeColor = primary ? Color.White : Info.Tx;
        Font = new Font("Segoe UI", 10f, primary ? FontStyle.Bold : FontStyle.Regular);
        Size = new Size(120, 36); Cursor = Cursors.Hand;
    }
    protected override void OnPaint(PaintEventArgs e)
    {
        if (!Primary || !Enabled) { base.OnPaint(e); return; }
        using (var br = new LinearGradientBrush(ClientRectangle, Info.A1, Info.A2, 0f)) e.Graphics.FillRectangle(br, ClientRectangle);
        TextRenderer.DrawText(e.Graphics, Text, Font, ClientRectangle, Color.FromArgb(11, 10, 16),
                              TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter);
    }
}

class Header : Panel
{
    public string Title = Info.Name, Sub = "";
    Image logo;
    public Header(Image logo) { this.logo = logo; Height = 86; Dock = DockStyle.Top; DoubleBuffered = true; }
    protected override void OnPaint(PaintEventArgs e)
    {
        var g = e.Graphics; g.SmoothingMode = SmoothingMode.AntiAlias;
        using (var br = new LinearGradientBrush(ClientRectangle, Color.FromArgb(46, 30, 84), Color.FromArgb(14, 40, 52), 0f)) g.FillRectangle(br, ClientRectangle);
        using (var p = new Pen(Info.Line)) g.DrawLine(p, 0, Height - 1, Width, Height - 1);
        if (logo != null) g.DrawImage(logo, 22, 19, 48, 48);
        using (var f1 = new Font("Segoe UI", 9f)) TextRenderer.DrawText(g, "MooNxShaDoOW's", f1, new Point(82, 17), Info.Mu);
        using (var f2 = new Font("Segoe UI Semibold", 17f)) TextRenderer.DrawText(g, Title, f2, new Point(80, 32), Info.Tx);
        if (Sub.Length > 0) using (var f3 = new Font("Segoe UI", 9f)) TextRenderer.DrawText(g, Sub, f3, new Point(Width - 22 - TextRenderer.MeasureText(Sub, f3).Width, 34), Info.Mu);
    }
}

abstract class DarkForm : Form
{
    protected Header head;
    protected Panel body, foot;
    protected readonly string src = Path.GetDirectoryName(Application.ExecutablePath);
    [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr h, int attr, ref int val, int size);

    protected DarkForm(int w, int h)
    {
        Text = Info.Name;
        Font = new Font("Segoe UI", 10f);
        BackColor = Info.Bg; ForeColor = Info.Tx;
        FormBorderStyle = FormBorderStyle.FixedSingle; MaximizeBox = false;
        StartPosition = FormStartPosition.CenterScreen;
        ClientSize = new Size(w, h);
        Image logo = null;
        try
        {
            var ico = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
            Icon = ico;
            string png = Path.Combine(src, @"miclab\ui\icon.png");
            logo = File.Exists(png) ? Image.FromStream(new MemoryStream(File.ReadAllBytes(png))) : ico.ToBitmap();   // (FromFile keeps the file open: Uninstall couldn't remove it)
        }
        catch { }
        head = new Header(logo);
        foot = new Panel { Dock = DockStyle.Bottom, Height = 62, BackColor = Info.Card };
        body = new Panel { Dock = DockStyle.Fill, Padding = new Padding(28, 18, 28, 10) };
        Controls.Add(body); Controls.Add(foot); Controls.Add(head);
    }

    protected override void OnHandleCreated(EventArgs e)
    {
        base.OnHandleCreated(e);
        try { int on = 1; DwmSetWindowAttribute(Handle, 20, ref on, 4); } catch { }       // dark title bar
    }

    protected Label Lbl(string text, int y, float size = 10f, Color? c = null, int h = 0, bool bold = false)
    {
        var l = new Label { Text = text, AutoSize = h == 0, Left = 28, Top = y, ForeColor = c ?? Info.Tx,
                            Font = new Font("Segoe UI", size, bold ? FontStyle.Bold : FontStyle.Regular) };
        if (h > 0) { l.Width = ClientSize.Width - 56; l.Height = h; }
        else l.MaximumSize = new Size(ClientSize.Width - 56, 0);
        body.Controls.Add(l);
        return l;
    }

    protected CheckBox Chk(string text, int y, bool on)
    {
        var c = new CheckBox { Text = text, Checked = on, Left = 28, Top = y, AutoSize = true, ForeColor = Info.Tx, FlatStyle = FlatStyle.Flat };
        body.Controls.Add(c);
        return c;
    }
}

// ------------------------------------------------------------------------------------------------- Setup
class SetupForm : DarkForm
{
    int page;
    Btn back, next, cancel;
    TextBox folder; Label space, warn; CheckBox cDesk, cAuto, cOpen;
    ProgressBar bar; Label step; TextBox logBox;
    string dir;
    bool installing, needCable, windowBuilt, noShortcut;
    readonly string had = Info.InstalledAt();
    readonly bool update, quiet;                                             // the Mic Lab updates itself / its window was closed

    public SetupForm(string updateDir, bool quiet_) : base(640, 470)
    {
        update = updateDir != null; quiet = quiet_;
        if (update) { dir = updateDir; if (quiet) WindowState = FormWindowState.Minimized; }
        head.Sub = "Setup  ·  v" + Info.Version;
        back = new Btn("Back", false) { Left = 28, Top = 13 };
        cancel = new Btn("Cancel", false) { Top = 13 };
        next = new Btn("Next", true) { Top = 13 };
        foot.Controls.AddRange(new Control[] { back, next, cancel });
        foot.Resize += (o, a) => { next.Left = foot.Width - 28 - next.Width; cancel.Left = next.Left - 10 - cancel.Width; };
        back.Click += (o, a) => Show(page - 1);
        next.Click += (o, a) => Next();
        cancel.Click += (o, a) => Close();
        FormClosing += (o, a) =>
        {
            if (installing && update) { if (a.CloseReason == CloseReason.UserClosing) a.Cancel = true; return; }   // half a minute: let it finish
            if (installing && MessageBox.Show(this, "Setup is still working. Stop it?", Info.Name, MessageBoxButtons.YesNo,
                                              MessageBoxIcon.Question, MessageBoxDefaultButton.Button2) != DialogResult.Yes) a.Cancel = true;
        };
        Load += (o, a) => { next.Left = foot.Width - 28 - next.Width; cancel.Left = next.Left - 10 - cancel.Width; Show(update ? 2 : 0); };
    }

    bool SourceOk()
    {
        if (src.StartsWith(Path.GetTempPath(), StringComparison.OrdinalIgnoreCase))
        {
            MessageBox.Show("It looks like Setup is running from inside the zip file.\n\nRight-click the zip > Extract All..., " +
                            "then open Setup from the extracted folder.", Info.Name, MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return false;
        }
        if (!File.Exists(Path.Combine(src, @"miclab\app.py")))
        {
            MessageBox.Show("The Mic Lab's files aren't next to Setup.\n\nUnzip the whole MooNxShaDoOWs-Mic-Lab folder (not just Setup.exe) " +
                            "and run Setup from there.", Info.Name, MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return false;
        }
        return true;
    }

    void Show(int p)
    {
        if (p < 0) return;
        page = p;
        body.Controls.Clear();
        back.Visible = p == 1; back.Text = "Back";
        next.Enabled = true; cancel.Visible = p < 4; next.Text = "Next";
        if (p == 0) PageWelcome();
        else if (p == 1) PageFolder();
        else if (p == 2) PageInstall();
        else if (p == 3) PageCable();
        else PageDone();
    }

    void Next()
    {
        if (page == 0) { if (SourceOk()) Show(1); }
        else if (page == 1) { if (CheckFolder()) Show(2); }
        else if (page == 2) Show(needCable ? 3 : 4);
        else if (page == 3) Show(4);
        else Finish();
    }

    void PageWelcome()
    {
        head.Title = "Mic Lab"; head.Invalidate();
        Lbl(had != null ? "Update the Mic Lab" : "Welcome", 4, 15f, Info.Tx, 0, true);
        Lbl(had != null
            ? "The Mic Lab is installed in " + had + ". Setup updates it - your settings stay as they are."
            : "A small, free mic app: it cleans your voice live (keyboard, fans, AC, street noise gone), gives it a " +
              "high-end Studio sound, tone, pitch and an even level - and sends it to Discord, OBS or any game.", 40, 10f, Info.Mu, 64);
        int y = 112;
        foreach (var l in new[] { "✦  Runs on your PC's processor - no graphics card, nothing uploaded",
                                  "✦  About 45 MB to download, about 120 MB on disk",
                                  "✦  One more free step after Setup: VB-CABLE, the virtual mic Discord and OBS listen to" })
        { Lbl(l, y, 10f, Info.Tx); y += 28; }
        Lbl("Windows 10 (1803 or newer) or Windows 11, 64-bit, and an internet connection for the install.", y + 14, 9f, Info.Mu);
    }

    void PageFolder()
    {
        head.Title = "Where to put it"; head.Invalidate();
        Lbl("Install the Mic Lab in this folder:", 4, 10f, Info.Tx);
        folder = new TextBox { Left = 28, Top = 32, Width = ClientSize.Width - 56 - 110, BackColor = Info.Card, ForeColor = Info.Tx,
                               BorderStyle = BorderStyle.FixedSingle, Font = new Font("Segoe UI", 10.5f) };
        var browse = new Btn("Browse…", false) { Left = folder.Right + 10, Top = 30, Width = 100, Height = 30 };
        body.Controls.Add(folder); body.Controls.Add(browse);
        folder.Text = dir ?? had ?? DefaultFolder();
        space = Lbl("", 68, 9f, Info.Mu);
        warn = Lbl("", 92, 9.5f, Info.Warn, 54);
        cDesk = Chk("Desktop and Start menu shortcuts", 160, true);
        cAuto = Chk("Start with Windows (quietly, in the tray next to the clock)", 190, true);
        if (had != null) cAuto.Checked = AutostartOn();
        folder.TextChanged += (o, a) => Recheck();
        browse.Click += (o, a) =>
        {
            using (var d = new FolderBrowserDialog { Description = "Where should the Mic Lab go? (a folder named \"" + Info.Folder + "\" is made inside)" })
                if (d.ShowDialog(this) == DialogResult.OK)
                    folder.Text = d.SelectedPath.TrimEnd(Info.Slash).EndsWith(Info.Folder, StringComparison.OrdinalIgnoreCase)
                                  ? d.SelectedPath : Path.Combine(d.SelectedPath, Info.Folder);
        };
        Recheck();
    }

    static string DefaultFolder()
    {
        try
        {
            var d = new DriveInfo("D");
            if (d.IsReady && d.DriveType == DriveType.Fixed && d.AvailableFreeSpace > 1L << 30) return @"D:\" + Info.Folder;
        }
        catch { }
        return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs", Info.Folder);
    }

    static bool AutostartOn()
    {
        try { using (var k = Registry.CurrentUser.OpenSubKey(Info.RunKey)) return k != null && k.GetValue(Info.RunName) != null; }
        catch { return false; }
    }

    // the same checks the Beat Lab's Setup does, so friends' installs don't trip
    List<string> Problems(string p, out bool blocking)
    {
        blocking = false;
        var list = new List<string>();
        string low = p.ToLowerInvariant();
        if (p.IndexOfAny(Path.GetInvalidPathChars()) >= 0 || p.IndexOfAny(new[] { '*', '?' }) >= 0 || !Path.IsPathRooted(p) || p.Length < 4 || p.LastIndexOf(':') > 1) { blocking = true; list.Add("Pick a full folder path, like D:\\" + Info.Folder + "."); return list; }
        string pf = Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles).ToLowerInvariant();
        string pf86 = Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86).ToLowerInvariant();
        string win = Environment.GetFolderPath(Environment.SpecialFolder.Windows).ToLowerInvariant();
        if ((pf.Length > 0 && low.StartsWith(pf)) || (pf86.Length > 0 && low.StartsWith(pf86)) || (win.Length > 0 && low.StartsWith(win)))
        { blocking = true; list.Add("Windows protects Program Files and the Windows folder - pick another place (D:\\ or your user folder)."); }
        if (low.StartsWith(Path.GetTempPath().ToLowerInvariant())) { blocking = true; list.Add("That's the temporary folder - Windows cleans it up. Pick another place."); }
        if (low.Contains("onedrive")) list.Add("That's inside OneDrive - it would sync about 120 MB of program files. A folder outside OneDrive is better.");
        if (p.Length > 90) list.Add("That path is very long - a shorter one avoids trouble.");
        if (p.StartsWith(@"\\")) list.Add("That's a network folder - the Mic Lab works best on this PC's own drive.");
        return list;
    }

    string Typed() { return folder.Text.Trim().Trim(new[] { '"' }).Trim(); }      // (Explorer's "Copy as path" adds quotes)

    void Recheck()
    {
        string p = Typed();
        bool blocking;
        var probs = Problems(p, out blocking);
        warn.Text = string.Join("\n", probs.ToArray());
        warn.ForeColor = blocking ? Info.Bad : Info.Warn;
        try
        {
            var d = new DriveInfo(Path.GetPathRoot(p));
            space.Text = d.IsReady ? "Free space on " + d.Name.TrimEnd(Info.Slash) + "  " + (d.AvailableFreeSpace >> 20) + " MB  (needs about 300 MB)" : "";
        }
        catch { space.Text = ""; }
    }

    static bool InUse(string p)
    {
        try
        {
            if (!Directory.Exists(p) || File.Exists(Path.Combine(p, @"miclab\app.py"))) return false;
            foreach (var e in Directory.GetFileSystemEntries(p))
            {
                string n = Path.GetFileName(e).ToLowerInvariant();
                if (n != "user" && n != "runtime" && n != "desktop.ini") return true;      // (what an uninstall or a stopped Setup leaves)
            }
        }
        catch { }
        return false;
    }

    bool CheckFolder()
    {
        string p = Typed().TrimEnd(Info.Slash);
        bool blocking;
        var probs = Problems(p, out blocking);
        if (blocking) { MessageBox.Show(this, string.Join("\n", probs.ToArray()), Info.Name, MessageBoxButtons.OK, MessageBoxIcon.Warning); return false; }
        // someone's own folder: the Mic Lab gets one of its own inside it (Uninstall removes whole folders, "models" for example)
        if (InUse(p)) { p = Path.Combine(p, Info.Folder); folder.Text = p; }
        if (InUse(p)) { MessageBox.Show(this, "That folder already has other things in it. Pick another one.", Info.Name); return false; }
        try
        {
            var d = new DriveInfo(Path.GetPathRoot(p));
            if (d.IsReady && d.AvailableFreeSpace < (300L << 20))
            { MessageBox.Show(this, "There isn't enough free space on " + d.Name + " (needs about 300 MB while installing).", Info.Name); return false; }
        }
        catch { }
        if (probs.Count > 0 && MessageBox.Show(this, string.Join("\n\n", probs.ToArray()) + "\n\nUse this folder anyway?", Info.Name,
                                               MessageBoxButtons.YesNo, MessageBoxIcon.Warning) != DialogResult.Yes) return false;
        try
        {
            Directory.CreateDirectory(p);
            string t = Path.Combine(p, ".write_test");
            File.WriteAllText(t, "ok"); File.Delete(t);
        }
        catch (Exception e) { MessageBox.Show(this, "Can't write to that folder:\n" + e.Message, Info.Name); return false; }
        dir = p;
        return true;
    }

    // ---------------------------------------------------------------------------------------------- installing
    void PageInstall()
    {
        head.Title = update ? "Updating" : "Installing"; head.Invalidate();
        back.Visible = false; next.Enabled = false; cancel.Visible = !update; next.Visible = !update;
        step = Lbl("Starting…", 4, 10.5f, Info.Tx, 0, true);
        bar = new ProgressBar { Left = 28, Top = 34, Width = ClientSize.Width - 56, Height = 10, Maximum = 1000, Style = ProgressBarStyle.Continuous };
        body.Controls.Add(bar);
        logBox = new TextBox { Left = 28, Top = 58, Width = ClientSize.Width - 56, Height = 210, Multiline = true, ReadOnly = true,
                               ScrollBars = ScrollBars.Vertical, BackColor = Info.Card, ForeColor = Info.Mu, BorderStyle = BorderStyle.None,
                               Font = new Font("Consolas", 9f) };
        body.Controls.Add(logBox);
        installing = true;
        bool desk = !update && cDesk.Checked, auto = update ? Info.StartsWithWindows(dir) : cAuto.Checked;
        var t = new Thread(() => Work(desk, auto)) { IsBackground = true };
        t.Start();
    }

    void Ui(Action a) { try { if (!IsDisposed) BeginInvoke(a); } catch { } }
    readonly System.Text.StringBuilder logText = new System.Text.StringBuilder();
    void Log(string s) { lock (logText) logText.Append(s + "\r\n"); Ui(() => { logBox.AppendText(s + "\r\n"); }); }
    void SaveLog()      // user\setup_log.txt - so a problem can be looked at after Setup closes
    {
        try
        {
            string u = Path.Combine(dir, "user"); Directory.CreateDirectory(u);
            lock (logText) File.WriteAllText(Path.Combine(u, "setup_log.txt"), Info.Name + " " + Info.Version + " Setup  " +
                                             DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") + "\r\n" + logText.ToString());
        }
        catch { }
    }
    void Step(string s, int pct) { Ui(() => { step.Text = s; bar.Value = Math.Max(0, Math.Min(1000, pct * 10)); }); Log("» " + s); }

    void Work(bool desk, bool auto)
    {
        try
        {
            ServicePointManager.SecurityProtocol |= (SecurityProtocolType)3072;          // TLS 1.2
            string rt = Path.Combine(dir, "runtime"), py = Path.Combine(rt, "python"), dl = Path.Combine(rt, "downloads");
            string site = Path.Combine(py, @"Lib\site-packages");
            if (!Info.Mine(update ? 20000 : 0)) throw new Exception("Another Mic Lab Setup is still working. Wait until it's done.");
            bool over = File.Exists(Path.Combine(dir, @"miclab\app.py"));                       // there is a Mic Lab here already
            if (update)
            {
                try { File.Delete(Result); } catch { }
                var room = new DriveInfo(Path.GetPathRoot(dir));
                long need = PythonStays(py) ? 60 : 400;
                if (room.IsReady && room.AvailableFreeSpace < (need << 20)) throw new Exception("There isn't enough free space on " + room.Name + " (needs " + need + " MB).");
            }

            Step("Closing the Mic Lab if it's running", 2);
            Info.StopRunning(dir);
            if (over) { Step("Keeping a copy of your version, just in case", 3); Backup(py); }
            Directory.CreateDirectory(dl);
            fresh = false;

            Step("Copying the Mic Lab", 5);
            if (!string.Equals(Path.GetFullPath(src).TrimEnd(Info.Slash), Path.GetFullPath(dir).TrimEnd(Info.Slash), StringComparison.OrdinalIgnoreCase))
            {
                foreach (var d in new[] { "miclab", "models", "launcher" }) CopyDir(Path.Combine(src, d), Path.Combine(dir, d));
                foreach (var f in new[] { "icon.ico", "LICENSE", "CREDITS.md", "README.md", "GUIDE.md", "GUIDE.ar.md" })
                    if (File.Exists(Path.Combine(src, f))) Info.CopyFile(Path.Combine(src, f), Path.Combine(dir, f));
            }

            string model = Path.Combine(dir, @"models\denoiser_model.onnx");
            Step("Voice cleaner (DeepFilterNet3, 13 MB)", 6);
            if (File.Exists(model) && Sha256(model) == Info.ModelSha) Log("   already here");
            else
            {
                Directory.CreateDirectory(Path.GetDirectoryName(model));
                string f = Path.Combine(dl, "denoiser_model.onnx");
                if (!File.Exists(f) || Sha256(f) != Info.ModelSha) Download(Info.ModelUrl, f, 6, 10);
                if (Sha256(f) != Info.ModelSha) { File.Delete(f); throw new Exception("The voice cleaner didn't match its fingerprint - the download was damaged. Run Setup again."); }
                File.Copy(f, model, true);
                Log("   fingerprint ok");
            }

            Step("Python " + Info.PyVer + " (python.org)", 10);
            if (!File.Exists(Path.Combine(py, "pythonw.exe")))
            {
                string zip = Path.Combine(dl, "python.zip");
                Download(Info.PyUrl, zip, 10, 25);
                Unzip(zip, py);
                if (!Info.Signer(Path.Combine(py, "python.exe")).Contains("Python Software Foundation"))
                    throw new Exception("python.exe isn't signed by the Python Software Foundation - the download looks wrong. Run Setup again.");
                Log("   python.exe signed by the Python Software Foundation - ok");
            }
            else Log("   already here");
            File.WriteAllText(Path.Combine(py, "python312._pth"), "python312.zip\r\n.\r\nLib\\site-packages\r\nimport site\r\n");
            Directory.CreateDirectory(site);

            string mark = Path.Combine(rt, "packages.txt");
            var have = new HashSet<string>(File.Exists(mark) ? File.ReadAllLines(mark) : new string[0]);
            int i = 0;
            foreach (var w in Info.Wheels)
            {
                int a = 25 + i * 45 / Info.Wheels.Length, b = 25 + (i + 1) * 45 / Info.Wheels.Length; i++;
                Step("Package " + i + " of " + Info.Wheels.Length + ": " + w[0].Split(new[] { '-' })[0], a);
                if (have.Contains(w[0])) { Log("   already here"); continue; }
                string f = Path.Combine(dl, w[0]);
                if (!File.Exists(f) || Sha256(f) != w[2]) Download(w[1], f, a, b);
                if (Sha256(f) != w[2]) { File.Delete(f); throw new Exception(w[0] + " didn't match its fingerprint - the download was damaged. Run Setup again."); }
                Log("   fingerprint ok");
                Unzip(f, site);
                have.Add(w[0]);
                File.WriteAllLines(mark, new List<string>(have).ToArray());
            }
            // trim what the Mic Lab never uses (numpy's own tests, onnxruntime's model-conversion tools) - about 12 MB
            try
            {
                foreach (var t in Directory.GetDirectories(Path.Combine(site, "numpy"), "tests", SearchOption.AllDirectories)) Directory.Delete(t, true);
                foreach (var t in new[] { "transformers", "quantization", "tools" })
                { string p = Path.Combine(site, @"onnxruntime\" + t); if (Directory.Exists(p)) Directory.Delete(p, true); }
            }
            catch { }

            VcRuntime(dl);
            Step("The Mic Lab's window (Microsoft WebView2)", 72);
            windowBuilt = BuildWindow(dl);

            Step("Uninstaller and shortcuts", 82);
            // 21 Dec: a friend's Setup stopped here with "Attempted to perform an unauthorized operation" - Windows (or an
            // antivirus) refused a registry write. None of these extras is needed for the Mic Lab to work, so a refusal
            // is noted in the log and Setup goes on.
            string me = Application.ExecutablePath, un = Path.Combine(dir, "Uninstall.exe");
            try { if (!string.Equals(Path.GetFullPath(me), Path.GetFullPath(un), StringComparison.OrdinalIgnoreCase)) File.Copy(me, un, true); }
            catch (Exception e) { Log("   uninstaller not copied (" + e.Message + ") - to remove the Mic Lab later, run Setup once more first"); }
            string target = windowBuilt ? Path.Combine(dir, "MicLab.exe") : Path.Combine(py, "pythonw.exe");
            string args = windowBuilt ? "" : "\"" + Path.Combine(dir, @"miclab\app.py") + "\"";
            string ico = Path.Combine(dir, "icon.ico");
            if (desk)
            {
                try { Info.Shortcut_(Info.DesktopLnk(), target, args, dir, ico); } catch (Exception e) { Log("   desktop shortcut: " + e.Message); noShortcut = true; }
                try { Info.Shortcut_(Info.StartLnk(), target, args, dir, ico); } catch (Exception e) { Log("   start menu shortcut: " + e.Message); }
            }
            bool other = update && had != null && !string.Equals(had.TrimEnd(Info.Slash), dir.TrimEnd(Info.Slash), StringComparison.OrdinalIgnoreCase);
            if (other) Log("   (another copy is the installed one - its entries in Windows stay)");
            else try
            {
                using (var k = Registry.CurrentUser.CreateSubKey(Info.UninstallKey))
                {
                    k.SetValue("DisplayName", Info.Name);
                    k.SetValue("DisplayVersion", Info.Version);
                    k.SetValue("Publisher", "MooNxShaDoOW");
                    k.SetValue("DisplayIcon", ico);
                    k.SetValue("InstallLocation", dir);
                    k.SetValue("UninstallString", "\"" + un + "\"");
                    k.SetValue("URLInfoAbout", "https://github.com/MooNxShaDoOW");
                    k.SetValue("NoModify", 1, RegistryValueKind.DWord);
                    k.SetValue("NoRepair", 1, RegistryValueKind.DWord);
                    k.SetValue("EstimatedSize", (int)(FolderSize(dir) / 1024), RegistryValueKind.DWord);
                }
            }
            catch (Exception e) { Log("   Windows didn't allow the entry in Settings > Apps (" + e.Message + ") - the Mic Lab works anyway"); }
            if (!update) try
            {
                using (var k = Registry.CurrentUser.CreateSubKey(Info.RunKey))
                {
                    if (auto) k.SetValue(Info.RunName, windowBuilt
                        ? "\"" + Path.Combine(dir, "MicLab.exe") + "\" --background"          // shows under its own name in Task Manager
                        : "\"" + Path.Combine(py, "pythonw.exe") + "\" \"" + Path.Combine(dir, @"miclab\app.py") + "\" --tray");
                    else if (Info.StartsWithWindows(dir)) k.DeleteValue(Info.RunName);
                }
            }
            catch (Exception e)
            {
                Log("   Windows (or your antivirus) didn't allow \"Start with Windows\" (" + e.Message + ") - the Mic Lab works, open it from the Desktop shortcut");
                auto = false;
            }
            Directory.CreateDirectory(Path.Combine(dir, "user"));
            if (!update) File.WriteAllText(Path.Combine(dir, @"user\setup_autostart.txt"), auto ? "on" : "off");   // Setup decided - the app won't change it

            Step("Checking everything works", 90);
            int code = SelfTest(py);
            if (code != 0 && code != 2)
            {
                // the next try must not trust what is here now: a file may be damaged, or an antivirus took one away
                fresh = !update;
                throw new Exception(update ? "The new version didn't pass its test on this PC (user\\setup_log.txt says what)." : "The self-test failed (see above). Click Try again - Setup then downloads everything fresh. If it fails again, send a screenshot of this window.");
            }
            if (update && !windowBuilt && File.Exists(Path.Combine(Old, "MicLab.exe"))) throw new Exception("The Mic Lab's window couldn't be built.");
            needCable = code == 2;
            try { Directory.Delete(dl, true); } catch { }
            if (update) Try();                                               // it opens and answers - or your version comes back
            else if (over) { try { Directory.Delete(Old, true); } catch { } }
            backedUp = false;
            try { File.Delete(Working); } catch { }
            Info.Release();

            Step(needCable ? "Done - one more step: the virtual mic" : "Done!", 100);
            SaveLog();
            if (update) { UpdateDone(true, ""); return; }
            installing = false;
            Ui(() => { next.Enabled = true; cancel.Visible = false; });
        }
        catch (Exception e)
        {
            Log("");
            Log("Stopped: " + e.Message);
            SaveLog();
            if (update) { UpdateDone(false, e.Message); return; }
            if (backedUp && PutBack()) Log("The Mic Lab you had is back as it was.");
            SaveLog();
            Info.Release();
            installing = false;
            Ui(() =>
            {
                step.Text = "Setup stopped - see below"; step.ForeColor = Info.Bad;
                back.Visible = true; back.Text = "Try again";
                next.Enabled = false;
            });
        }
    }

    // ---------------------------------------------------------------------------------------------- the Mic Lab updating itself
    string Old { get { return Path.Combine(dir, @"user\update\old"); } }
    static readonly string[] Parts = { "MicLab.exe", "Uninstall.exe", "icon.ico", "LICENSE", "CREDITS.md", "README.md", "GUIDE.md", "GUIDE.ar.md",
        "Microsoft.Web.WebView2.Core.dll", "Microsoft.Web.WebView2.WinForms.dll", "WebView2Loader.dll" };
    bool backedUp, fresh;                                                    // fresh: download Python and its packages again
    string Result { get { return Path.Combine(dir, @"user\update\result.txt"); } }
    // there from the backup until the end: when the power goes in between, the Mic Lab's own start puts the old version back
    string Working { get { return Path.Combine(dir, @"user\update\working.txt"); } }

    static bool PythonStays(string py)
    {
        try
        {
            if (FileVersionInfo.GetVersionInfo(Path.Combine(py, "python.exe")).ProductVersion != Info.PyVer) return false;
            var have = new HashSet<string>(File.ReadAllLines(Path.Combine(Path.GetDirectoryName(py), "packages.txt")));
            foreach (var w in Info.Wheels) if (!have.Contains(w[0])) return false;
            return true;
        }
        catch { return false; }
    }

    void Backup(string py)
    {
        // an update that was cut off: what is in "old" is the good version, not what is in the folder now
        if (File.Exists(Working)) { backedUp = true; if (!PutBack()) throw new Exception("couldn't put back the version from before the last, unfinished update"); }
        if (Directory.Exists(Old)) Info.Patient(() => Directory.Delete(Old, true));
        CopyDir(Path.Combine(dir, "miclab"), Path.Combine(Old, "miclab"));
        CopyDir(Path.Combine(dir, "launcher"), Path.Combine(Old, "launcher"));
        foreach (var f in Parts) if (File.Exists(Path.Combine(dir, f))) Info.CopyFile(Path.Combine(dir, f), Path.Combine(Old, f));
        File.WriteAllText(Working, Info.Version);
        backedUp = true;
        // Python and its packages (about 120 MB) step aside whole when this version brings others: never two versions mixed
        string rt = Path.GetDirectoryName(py);
        if (Directory.Exists(py) && (fresh || !PythonStays(py))) Info.Patient(() => Directory.Move(rt, Path.Combine(Old, "runtime")));
    }

    bool PutBack()
    {
        try
        {
            Info.StopRunning(dir);
            string rt = Path.Combine(dir, "runtime"), was = Path.Combine(Old, "runtime");
            if (Directory.Exists(was))
            {
                if (Directory.Exists(rt)) Info.Patient(() => Directory.Delete(rt, true));
                Info.Patient(() => Directory.Move(was, rt));
            }
            foreach (var d in new[] { "miclab", "launcher" }) CopyDir(Path.Combine(Old, d), Path.Combine(dir, d));
            foreach (var f in Parts) if (File.Exists(Path.Combine(Old, f))) Info.CopyFile(Path.Combine(Old, f), Path.Combine(dir, f));
            File.Delete(Working);
            backedUp = false;
            Log("your version is back");
            return true;
        }
        catch (Exception e) { Log("putting the old version back: " + e.Message); return false; }
    }

    void Write(bool worked, string why)
    {
        try
        {
            Directory.CreateDirectory(Path.GetDirectoryName(Result));
            File.WriteAllText(Result, (worked ? "ok|" : "failed|") + Info.Version + "|" + why.Replace("\r", " ").Replace("\n", " "), new UTF8Encoding(false));
        }
        catch { }
    }

    // the last test of an update: open the new Mic Lab and wait until it answers with the new version
    void Try()
    {
        Step("Opening the new version", 97);
        string port = Path.Combine(dir, @"user\port.txt");
        try { File.Delete(port); } catch { }
        Write(true, "");
        Launch(quiet);
        for (int i = 0; i < 90; i++)
        {
            Thread.Sleep(500);
            try
            {
                var rq = (HttpWebRequest)WebRequest.Create("http://127.0.0.1:" + int.Parse(File.ReadAllText(port).Trim()) + "/api/ping");
                rq.Timeout = 1000; rq.Proxy = null;
                using (var rs = rq.GetResponse()) using (var r = new StreamReader(rs.GetResponseStream()))
                    if (r.ReadToEnd().Contains("\"" + Info.Version + "\"")) { opened = true; return; }
            }
            catch { }
        }
        throw new Exception("The new version was installed but didn't open.");
    }
    bool opened;

    void UpdateDone(bool worked, string why)
    {
        if (!worked && backedUp) { if (!PutBack()) why += " / your version couldn't be put back - run Setup once"; SaveLog(); }
        if (!worked) Write(false, why);
        Info.Release();
        installing = false;
        if (!opened || !worked) try { Launch(quiet); } catch { }
        Ui(() =>
        {
            if (!worked && !quiet)
                MessageBox.Show(this, "The update didn't work, so you keep the version you had. Nothing is lost.\n\n" + why, Info.Name, MessageBoxButtons.OK, MessageBoxIcon.Warning);
            Close();
        });
    }

    void Launch(bool background)
    {
        string exe = Path.Combine(dir, "MicLab.exe");
        if (File.Exists(exe)) Process.Start(new ProcessStartInfo(exe, background ? "--background" : "") { WorkingDirectory = dir });
        else Process.Start(new ProcessStartInfo(Path.Combine(dir, @"runtime\python\pythonw.exe"),
                                                "\"" + Path.Combine(dir, @"miclab\app.py") + "\"" + (background ? " --tray" : "")) { WorkingDirectory = dir });
    }

    // a PC where no game ever put Microsoft's Visual C++ files: fetch them from Microsoft (Windows asks for your OK)
    void VcRuntime(string dl)
    {
        if (Info.VcHere()) return;
        Step("A free Windows part from Microsoft (Visual C++)", 71);
        string f = Path.Combine(dl, "vc_redist.x64.exe");
        try
        {
            Download(Info.VcUrl, f, 71, 72);
            if (!Info.Signer(f).Contains("Microsoft Corporation")) throw new Exception("the download isn't signed by Microsoft");
            Log("   Windows asks now if Microsoft's installer may run - choose Yes");
            using (var p = Process.Start(new ProcessStartInfo(f, "/install /passive /norestart") { UseShellExecute = true })) p.WaitForExit();
        }
        catch (Exception e) { Log("   " + e.Message); }
        if (!Info.VcHere())
            throw new Exception("Windows is missing a free part from Microsoft, and the voice cleaner needs it. Install it from " + Info.VcUrl + " and then click Try again.");
        Log("   installed");
    }

    bool BuildWindow(string dl)
    {
        string[] need = { "Microsoft.Web.WebView2.Core.dll", "Microsoft.Web.WebView2.WinForms.dll", "WebView2Loader.dll" };
        try
        {
            bool all = true;
            foreach (var n in need) if (!File.Exists(Path.Combine(dir, n))) all = false;
            if (!all)
            {
                string pkg = Path.Combine(dl, "webview2.nupkg");
                Download(Info.WebView2Url, pkg, 72, 78);
                using (var z = ZipFile.OpenRead(pkg))
                {
                    string[] prefer = { "lib/net462/", "lib/net45/", "lib/net4" };
                    foreach (var n in need)
                    {
                        ZipArchiveEntry hit = null;
                        foreach (var e in z.Entries)
                        {
                            string full = e.FullName.Replace('\\', '/').ToLowerInvariant();
                            if (!full.EndsWith("/" + n.ToLowerInvariant())) continue;
                            if (n == "WebView2Loader.dll") { if (full.Contains("runtimes/win-x64/native/")) { hit = e; break; } }
                            else
                            {
                                foreach (var p in prefer) if (full.Contains(p)) { hit = e; break; }
                                if (hit != null) break;
                            }
                        }
                        if (hit == null) throw new Exception(n + " isn't in the WebView2 package");
                        hit.ExtractToFile(Path.Combine(dir, n), true);
                    }
                }
                foreach (var n in need)
                {
                    if (!Info.Signer(Path.Combine(dir, n)).Contains("Microsoft"))
                    { File.Delete(Path.Combine(dir, n)); throw new Exception(n + " isn't signed by Microsoft"); }
                }
                foreach (var w in Info.WebView2)
                    if (Sha256(Path.Combine(dir, w[0])) != w[1]) { File.Delete(Path.Combine(dir, w[0])); throw new Exception(w[0] + " didn't match its fingerprint"); }
                Log("   WebView2 files signed by Microsoft - ok");
            }
            string win = Environment.GetFolderPath(Environment.SpecialFolder.Windows);
            string csc = Path.Combine(win, @"Microsoft.NET\Framework64\v4.0.30319\csc.exe");
            if (!File.Exists(csc)) csc = Path.Combine(win, @"Microsoft.NET\Framework\v4.0.30319\csc.exe");
            if (!File.Exists(csc)) throw new Exception("the Windows C# compiler isn't here");
            string q = "\"", made = Path.Combine(dir, @"runtime\MicLab.exe");      // next to the old one first: never half a program
            string args = "/nologo /target:winexe /optimize+ /platform:x64 /out:" + q + made + q +
                          " /win32icon:" + q + Path.Combine(dir, "icon.ico") + q +
                          " /r:System.Windows.Forms.dll /r:System.Drawing.dll /r:System.dll" +
                          " /r:" + q + Path.Combine(dir, "Microsoft.Web.WebView2.Core.dll") + q +
                          " /r:" + q + Path.Combine(dir, "Microsoft.Web.WebView2.WinForms.dll") + q +
                          " " + q + Path.Combine(dir, @"launcher\MicLabWindow.cs") + q;
            string output;
            int code = Run(csc, args, dir, out output);
            if (code != 0 || !File.Exists(made)) throw new Exception("building the window failed:\r\n" + output);
            Info.CopyFile(made, Path.Combine(dir, "MicLab.exe"));
            try { File.Delete(made); } catch { }
            Log("   MicLab.exe built");
            // the plain Edge window (used only when MicLab.exe can't be built) keeps its own browser profile here -
            // not needed any more, and it can hold a signed-in Edge profile, so remove it
            string edgeProfile = Path.Combine(dir, @"user\window");
            if (Directory.Exists(edgeProfile))
            {
                try { Directory.Delete(edgeProfile, true); Log("   removed the old Edge window profile"); }
                catch (Exception e) { Log("   old Edge window profile not removed (" + e.Message + ") - close that window and run Setup again"); }
            }
            return true;
        }
        catch (Exception e)
        {
            Log("   (no own window: " + e.Message + " - the Mic Lab opens in an Edge window instead)");
            return false;
        }
    }

    int SelfTest(string py)
    {
        string output;
        int code = Run(Path.Combine(py, "python.exe"), "\"" + Path.Combine(dir, @"miclab\selftest.py") + "\"", dir, out output);
        foreach (var l in output.Replace("\r", "").Split(new[] { '\n' })) if (l.Trim().Length > 0) Log(l);
        return code;
    }

    static int Run(string exe, string args, string cwd, out string output)
    {
        var psi = new ProcessStartInfo(exe, args)
        {
            WorkingDirectory = cwd, UseShellExecute = false, CreateNoWindow = true,
            RedirectStandardOutput = true, RedirectStandardError = true
        };
        psi.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
        using (var p = Process.Start(psi))
        {
            var err = p.StandardError.ReadToEndAsync();
            string o = p.StandardOutput.ReadToEnd();
            p.WaitForExit();
            output = o + err.Result;
            return p.ExitCode;
        }
    }

    void Download(string url, string file, int from, int to)
    {
        Log("   " + url);
        Exception last = null;
        for (int attempt = 1; attempt <= 3; attempt++)
        {
            try
            {
                var rq = (HttpWebRequest)WebRequest.Create(url);
                rq.UserAgent = "MooNxShaDoOWs-Mic-Lab-Setup";
                rq.Timeout = 30000; rq.ReadWriteTimeout = 60000;
                using (var rs = rq.GetResponse())
                using (var s = rs.GetResponseStream())
                using (var o = File.Create(file + ".part"))
                {
                    long total = rs.ContentLength, got = 0; var buf = new byte[1 << 16]; int n;
                    while ((n = s.Read(buf, 0, buf.Length)) > 0)
                    {
                        o.Write(buf, 0, n); got += n;
                        if (total > 0) { int pct = from + (int)((to - from) * got / total); Ui(() => bar.Value = Math.Min(1000, pct * 10)); }
                    }
                }
                if (File.Exists(file)) File.Delete(file);
                File.Move(file + ".part", file);
                return;
            }
            catch (Exception e) { last = e; Log("   try " + attempt + " failed: " + e.Message); Thread.Sleep(2000); }
        }
        throw new Exception("Couldn't download - check the internet connection and run Setup again (it continues where it stopped). " +
                            (last != null ? last.Message : ""));
    }

    static string Sha256(string f)
    {
        using (var s = File.OpenRead(f)) using (var h = SHA256.Create())
            return BitConverter.ToString(h.ComputeHash(s)).Replace("-", "").ToLowerInvariant();
    }

    static void Unzip(string zip, string to)
    {
        string root = Path.GetFullPath(to).TrimEnd(Info.Slash) + "\\";
        using (var z = ZipFile.OpenRead(zip))
            foreach (var e in z.Entries)
            {
                string dest = Path.GetFullPath(Path.Combine(to, e.FullName.Replace('/', '\\')));
                if (!dest.StartsWith(root, StringComparison.OrdinalIgnoreCase)) continue;        // never outside the folder
                if (e.FullName.EndsWith("/") || e.Name.Length == 0) { Directory.CreateDirectory(dest); continue; }
                Directory.CreateDirectory(Path.GetDirectoryName(dest));
                e.ExtractToFile(dest, true);
            }
    }

    static void CopyDir(string from, string to)
    {
        if (!Directory.Exists(from)) return;
        Directory.CreateDirectory(to);
        foreach (var f in Directory.GetFiles(from)) Info.CopyFile(f, Path.Combine(to, Path.GetFileName(f)));
        foreach (var d in Directory.GetDirectories(from))
            if (!Path.GetFileName(d).Equals("__pycache__", StringComparison.OrdinalIgnoreCase)) CopyDir(d, Path.Combine(to, Path.GetFileName(d)));
    }

    static long FolderSize(string d)
    {
        long n = 0;
        try { foreach (var f in Directory.GetFiles(d, "*", SearchOption.AllDirectories)) try { n += new FileInfo(f).Length; } catch { } } catch { }
        return n;
    }

    // ---------------------------------------------------------------------------------------------- VB-CABLE + done
    void PageCable()
    {
        head.Title = "One more step"; head.Invalidate();
        Lbl("The virtual mic: VB-CABLE", 4, 13f, Info.Tx, 0, true);
        Lbl("Discord, OBS and games hear the Mic Lab through a free virtual mic called VB-CABLE, made by VB-Audio. " +
            "It can't come inside the Mic Lab, so get it once from its official page:", 36, 10f, Info.Mu, 56);
        Lbl("1.  Click Get VB-CABLE and download VBCABLE_Driver_Pack.\n" +
            "2.  Extract it, right-click VBCABLE_Setup_x64 > Run as administrator > Install Driver.\n" +
            "3.  Restart your PC.", 100, 10f, Info.Tx, 74);
        var get = new Btn("Get VB-CABLE", true) { Left = 28, Top = 186, Width = 160 };
        get.Click += (o, a) => { try { Process.Start("https://vb-audio.com/Cable/"); } catch { } };
        body.Controls.Add(get);
        Lbl("Already have Voicemeeter? The Mic Lab can use it instead - you can skip this.", 236, 9f, Info.Mu);
    }

    void PageDone()
    {
        head.Title = "All set"; head.Invalidate();
        next.Text = "Finish"; back.Visible = false;
        Lbl("The Mic Lab is installed", 4, 15f, Info.Tx, 0, true);
        Lbl("in " + dir, 40, 9.5f, Info.Mu);
        Lbl("In Discord, OBS or your game, choose  CABLE Output  as your microphone.", 76, 10.5f, Info.A2, 0, true);
        Lbl("The Mic Lab lives next to the clock (in the tray): right-click its icon to mute, open it or quit. " +
            "Click ✦ Studio sound for the high-end sound in one click.", 112, 10f, Info.Mu, 60);
        if (!windowBuilt) Lbl("(It opens in an Edge window - its own window couldn't be built on this PC.)", 176, 9f, Info.Warn);
        else if (noShortcut) Lbl("(Windows didn't allow the Desktop shortcut. Open the Mic Lab with MicLab.exe in its folder.)", 176, 9f, Info.Warn);
        cOpen = Chk("Open the Mic Lab now", 206, true);
    }

    void Finish()
    {
        if (cOpen != null && cOpen.Checked) try { Launch(false); } catch { }
        Close();
    }
}

// ------------------------------------------------------------------------------------------------- Uninstall
class UninstallForm : DarkForm
{
    CheckBox keep;
    readonly string dir;

    public UninstallForm() : base(560, 330)
    {
        dir = src;
        head.Title = "Uninstall"; head.Sub = "v" + Info.Version;
        Lbl("Remove the Mic Lab from this PC?", 4, 13f, Info.Tx, 0, true);
        Lbl("Removes the Mic Lab from " + dir + ", its shortcuts, \"Start with Windows\" and its entry in Apps & features. " +
            "VB-CABLE is separate - remove it with its own VBCABLE_Setup_x64 > Remove Driver.", 36, 9.5f, Info.Mu, 62);
        keep = Chk("Keep my settings (the \"user\" folder)", 108, true);
        var go = new Btn("Uninstall", true) { Top = 13 };
        var no = new Btn("Cancel", false) { Top = 13 };
        foot.Controls.AddRange(new Control[] { go, no });
        Load += (o, a) => { go.Left = foot.Width - 28 - go.Width; no.Left = go.Left - 10 - no.Width; };
        no.Click += (o, a) => Close();
        go.Click += (o, a) => { go.Enabled = no.Enabled = false; Remove(); };
    }

    void Remove()
    {
        var errors = new List<string>();
        if (!Info.Mine(0))
        {
            MessageBox.Show(this, "The Mic Lab's Setup is still working. Wait until it's done, then try again.", Info.Name, MessageBoxButtons.OK, MessageBoxIcon.Warning);
            Close();
            return;
        }
        Info.StopRunning(dir);
        // (only this one's: a second Mic Lab in another folder keeps its shortcuts, its entry and "Start with Windows")
        if (Info.StartsWithWindows(dir)) try { using (var k = Registry.CurrentUser.OpenSubKey(Info.RunKey, true)) k.DeleteValue(Info.RunName); } catch { }
        foreach (var l in new[] { Info.DesktopLnk(), Info.StartLnk() }) try { if (Info.LnkIsFor(l, dir)) File.Delete(l); } catch { }
        if (Info.EntryIsFor(dir)) try { Registry.CurrentUser.DeleteSubKeyTree(Info.UninstallKey, false); } catch { }
        try { string up = Path.Combine(dir, @"user\update"); if (Directory.Exists(up)) Directory.Delete(up, true); } catch { }
        // only what Setup put here - never anything else that happens to be in this folder
        foreach (var d in Info.AppDirs)
        {
            string p = Path.Combine(dir, d);
            try { if (Directory.Exists(p)) Info.Patient(() => Directory.Delete(p, true)); } catch (Exception e) { errors.Add(d + ": " + e.Message); }
        }
        if (!keep.Checked) try { string u = Path.Combine(dir, "user"); if (Directory.Exists(u)) Info.Patient(() => Directory.Delete(u, true)); }      // (its window's parts need a second to close)
            catch (Exception e) { errors.Add("user: " + e.Message); }
        foreach (var f in Info.AppFiles)
        {
            if (f == "Uninstall.exe") continue;
            try { string p = Path.Combine(dir, f); if (File.Exists(p)) Info.Patient(() => File.Delete(p)); } catch (Exception e) { errors.Add(f + ": " + e.Message); }
        }
        if (errors.Count > 0)
            MessageBox.Show(this, "Mostly done - a few things couldn't be removed (they may be in use):\n\n" + string.Join("\n", errors.ToArray()),
                            Info.Name, MessageBoxButtons.OK, MessageBoxIcon.Warning);
        else
            MessageBox.Show(this, "The Mic Lab has been removed." + (keep.Checked ? "\n\nYour settings are still in " + Path.Combine(dir, "user") + "." : ""),
                            Info.Name, MessageBoxButtons.OK, MessageBoxIcon.Information);
        // this program can't delete itself while it runs: a tiny command does it a moment after it closes
        try
        {
            string cmd = "/c timeout /t 2 /nobreak >nul & del /f /q \"" + Path.Combine(dir, "Uninstall.exe") + "\" & rmdir \"" + dir + "\"";
            Process.Start(new ProcessStartInfo("cmd.exe", cmd) { CreateNoWindow = true, UseShellExecute = false, WindowStyle = ProcessWindowStyle.Hidden,
                                                                       WorkingDirectory = Path.GetTempPath() });
        }
        catch { }
        Close();
    }
}

static class Program
{
    // (30 Dec, audit: it used to call itself DPI-aware with fixed sizes - on a laptop at 150 % the texts were cut off, "Restart your
    // PC" among them. Windows enlarges it now: a little softer, but whole.)
    [STAThread]
    static void Main(string[] args)
    {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        bool un = Path.GetFileNameWithoutExtension(Application.ExecutablePath).ToLowerInvariant().Contains("uninstall");
        string updateDir = null;
        if (args.Length >= 2 && args[0] == "/update" && File.Exists(Path.Combine(args[1], @"miclab\app.py"))) updateDir = args[1].TrimEnd(Info.Slash);
        Application.Run(un ? (Form)new UninstallForm() : new SetupForm(updateDir, args.Length > 2 && args[2] == "quiet"));
    }
}
