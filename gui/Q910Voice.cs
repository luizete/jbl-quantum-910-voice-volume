// JBL Quantum 910 voice prompt volume. Unofficial. Changes only NVKEY 0xF23E, never the firmware.
using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32.SafeHandles;

[assembly: System.Reflection.AssemblyTitle("Q910 Voice")]
[assembly: System.Reflection.AssemblyDescription("JBL Quantum 910 voice prompt volume (unofficial)")]
[assembly: System.Reflection.AssemblyVersion("1.0.0.0")]

static class Volume {
    // 4 header bytes + 16 volume levels; the headset plays its prompts at the last one
    static readonly byte[] Original = { 0x10,0x0f,0x0f,0x00, 0x00,0x27,0x2c,0x31,0x36,0x3b,0x41,0x44,0x48,0x4c,0x50,0x54,0x57,0x5a,0x5d,0x64 };

    public static byte[] ToTable(int percent) {
        byte[] t = (byte[])Original.Clone();
        if (percent < 100) for (int i = 5; i < t.Length; i++) t[i] = (byte)percent;
        return t;
    }

    public static int FromTable(byte[] t) {
        bool ok = t.Length == Original.Length;
        for (int i = 0; ok && i < t.Length; i++) ok = i < 4 ? t[i] == Original[i] : t[i] <= 100;
        if (!ok) throw new NotSupportedException("Unexpected value in this headset. Nothing was changed.");
        return t[t.Length - 1];
    }
}

// Airoha RACE protocol over HID: send in report 0x06, poll responses from report 0x07
static class Headset {
    const ushort Key = 0xF23E, ReadNv = 0x0A0C, WriteNv = 0x0A01;
    const byte Target = 0x80;       // 0x80 = headset, 0x00 = dongle
    public static readonly object Sync = new object();

    public static int GetVolume() { lock (Sync) using (SafeFileHandle h = Open()) return Volume.FromTable(Read(h)); }

    public static void SetVolume(int percent) {
        lock (Sync) using (SafeFileHandle h = Open()) {
            Volume.FromTable(Read(h));      // refuse to write over a format we do not know
            byte[] table = Volume.ToTable(percent);
            byte[] data = new byte[2 + table.Length];
            data[0] = Key & 0xFF; data[1] = Key >> 8;
            table.CopyTo(data, 2);
            byte[] r = Request(h, WriteNv, data);
            if (r != null && r[0] != 0) throw new InvalidOperationException("The headset refused the new value.");
            Thread.Sleep(200);
            if (BitConverter.ToString(Read(h)) != BitConverter.ToString(table))
                throw new InvalidOperationException("The new value was not saved. Try again.");
        }
    }

    static byte[] Read(SafeFileHandle h) {
        for (int attempt = 0; attempt < 3; attempt++) {
            byte[] d = Request(h, ReadNv, new byte[] { Key & 0xFF, Key >> 8, 0xE8, 0x03 });
            if (d == null || d.Length < 3 || d[1] != (Key & 0xFF) || d[2] != Key >> 8) continue;
            if (d[0] != 0 || d.Length < 5) throw new NotSupportedException("This headset does not have this setting.");
            int n = d[3] | d[4] << 8;
            if (d.Length < 5 + n) continue;
            byte[] v = new byte[n];
            Array.Copy(d, 5, v, 0, n);
            return v;
        }
        throw new TimeoutException("Turn the headset on to continue.");
    }

    // Returns the response payload, or null if none arrived
    static byte[] Request(SafeFileHandle h, ushort cmd, byte[] data) {
        byte[] rep;
        for (int i = 0; i < 64 && Poll(h, out rep); i++) { }    // drop old responses
        byte[] p = new byte[62];
        int len = 2 + data.Length;
        p[0] = 6; p[1] = (byte)(4 + len); p[2] = Target;
        p[3] = 0x05; p[4] = 0x5A; p[5] = (byte)len; p[6] = (byte)(len >> 8); p[7] = (byte)cmd; p[8] = (byte)(cmd >> 8);
        data.CopyTo(p, 9);
        uint written;
        if (!WriteFile(h, p, p.Length, out written, IntPtr.Zero)) throw new Win32Exception(Marshal.GetLastWin32Error());

        List<byte> buf = new List<byte>();
        for (int end = Environment.TickCount + 1000; Environment.TickCount - end < 0; ) {
            if (!Poll(h, out rep)) { Thread.Sleep(4); continue; }
            if ((rep[2] & 0x80) != Target) continue;
            for (int i = 0; i < rep[1] && 3 + i < rep.Length; i++) buf.Add(rep[3 + i]);
            while (buf.Count >= 6) {
                if (buf[0] != 0x05 || buf[1] < 0x5A || buf[1] > 0x5D) { buf.RemoveAt(0); continue; }
                int n = buf[2] | buf[3] << 8;
                if (buf.Count < 4 + n) break;
                if (n > 2 && buf[1] == 0x5B && (buf[4] | buf[5] << 8) == cmd) return buf.GetRange(6, n - 2).ToArray();
                buf.RemoveRange(0, 4 + n);
            }
        }
        return null;
    }

    static bool Poll(SafeFileHandle h, out byte[] rep) {
        rep = new byte[64];
        rep[0] = 7;
        return HidD_GetInputReport(h, rep, rep.Length) && rep[1] != 0;
    }

    static SafeFileHandle Open() {
        Guid g;
        HidD_GetHidGuid(out g);
        IntPtr set = SetupDiGetClassDevs(ref g, IntPtr.Zero, IntPtr.Zero, 0x12);
        try {
            IfData d = new IfData();
            d.Size = Marshal.SizeOf(typeof(IfData));
            for (int i = 0; SetupDiEnumDeviceInterfaces(set, IntPtr.Zero, ref g, i, ref d); i++) {
                int need;
                SetupDiGetDeviceInterfaceDetail(set, ref d, IntPtr.Zero, 0, out need, IntPtr.Zero);
                IntPtr m = Marshal.AllocHGlobal(need);
                try {
                    Marshal.WriteInt32(m, IntPtr.Size == 8 ? 8 : 6);
                    if (!SetupDiGetDeviceInterfaceDetail(set, ref d, m, need, out need, IntPtr.Zero)) continue;
                    string path = Marshal.PtrToStringUni(new IntPtr(m.ToInt64() + 4));
                    if (path.IndexOf("vid_0ecb&pid_2088&mi_05&col01", StringComparison.OrdinalIgnoreCase) < 0) continue;
                    SafeFileHandle h = CreateFile(path, 0xC0000000, 3, IntPtr.Zero, 3, 0, IntPtr.Zero);
                    if (h.IsInvalid) throw new Win32Exception(Marshal.GetLastWin32Error());
                    return h;
                } finally { Marshal.FreeHGlobal(m); }
            }
        } finally { SetupDiDestroyDeviceInfoList(set); }
        throw new TimeoutException("Plug in the Quantum 910 USB dongle.");
    }

    [StructLayout(LayoutKind.Sequential)] struct IfData { public int Size; public Guid G; public int Flags; public IntPtr Reserved; }
    [DllImport("hid.dll")] static extern void HidD_GetHidGuid(out Guid g);
    [DllImport("hid.dll", SetLastError = true)] [return: MarshalAs(UnmanagedType.U1)] static extern bool HidD_GetInputReport(SafeFileHandle h, byte[] b, int n);
    [DllImport("setupapi.dll", CharSet = CharSet.Unicode)] static extern IntPtr SetupDiGetClassDevs(ref Guid g, IntPtr e, IntPtr w, int f);
    [DllImport("setupapi.dll")] static extern bool SetupDiEnumDeviceInterfaces(IntPtr s, IntPtr d, ref Guid g, int i, ref IfData o);
    [DllImport("setupapi.dll", CharSet = CharSet.Unicode)] static extern bool SetupDiGetDeviceInterfaceDetail(IntPtr s, ref IfData i, IntPtr d, int n, out int need, IntPtr x);
    [DllImport("setupapi.dll")] static extern bool SetupDiDestroyDeviceInfoList(IntPtr s);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)] static extern SafeFileHandle CreateFile(string n, uint a, uint s, IntPtr x, uint c, uint f, IntPtr t);
    [DllImport("kernel32.dll", SetLastError = true)] static extern bool WriteFile(SafeFileHandle h, byte[] b, int n, out uint w, IntPtr o);
}

class MainForm : Form {
    internal readonly TrackBar Bar = new TrackBar();
    internal readonly Label Percent = new Label(), Status = new Label();
    readonly System.Windows.Forms.Timer apply = new System.Windows.Forms.Timer(), retry = new System.Windows.Forms.Timer();
    bool busy, loading;

    public MainForm() {
        Text = "Quantum 910 Voice";
        Font = new Font("Segoe UI", 10F);
        BackColor = Color.White;
        AutoScaleDimensions = new SizeF(96F, 96F);
        AutoScaleMode = AutoScaleMode.Dpi;
        ClientSize = new Size(380, 158);
        FormBorderStyle = FormBorderStyle.FixedSingle;
        MaximizeBox = false;
        StartPosition = FormStartPosition.CenterScreen;

        Label title = new Label();
        title.Text = "Voice prompt volume";
        title.SetBounds(20, 20, 220, 28);
        Percent.SetBounds(250, 12, 110, 38);
        Percent.Font = new Font("Segoe UI Semibold", 17F);
        Percent.TextAlign = ContentAlignment.MiddleRight;
        Bar.SetBounds(12, 58, 356, 45);
        Bar.Maximum = 100; Bar.TickFrequency = 10; Bar.LargeChange = 10;
        Bar.AccessibleName = "Voice prompt volume";
        Status.SetBounds(20, 108, 340, 42);
        Status.ForeColor = Color.FromArgb(90, 90, 90);
        Status.Font = new Font("Segoe UI", 9F);
        Controls.AddRange(new Control[] { title, Percent, Bar, Status });

        Offline("Connecting...");
        Bar.ValueChanged += delegate {
            Percent.Text = Bar.Value + "%";
            if (!loading) { apply.Stop(); apply.Start(); }
        };
        apply.Interval = 350;
        apply.Tick += delegate {
            if (busy || MouseButtons != MouseButtons.None) return;      // write once, after the slider is released
            apply.Stop();
            Save(Bar.Value);
        };
        retry.Interval = 3000;
        retry.Tick += delegate { if (!Bar.Enabled) Connect(); };
        retry.Start();
        Shown += delegate { Connect(); };
        FormClosing += delegate {
            retry.Stop();
            bool pending = apply.Enabled;
            apply.Stop();
            lock (Headset.Sync) if (pending) try { Headset.SetVolume(Bar.Value); } catch (Exception) { }
        };
    }

    void Offline(string message) {
        Bar.Enabled = false;
        apply.Stop();
        Percent.Text = "";
        Status.Text = message;
    }

    void Connect() {
        int v = 0;
        Run(delegate { v = Headset.GetVolume(); }, delegate {
            loading = true;
            Bar.Value = v;
            loading = false;
            Percent.Text = v + "%";
            Bar.Enabled = true;
            Status.Text = Hint(v, "Connected.");
        });
    }

    void Save(int v) {
        Status.Text = "Saving...";
        Run(delegate { Headset.SetVolume(v); }, delegate { Status.Text = Hint(v, "Saved to the headset."); });
    }

    static string Hint(int v, string ok) {
        return v == 0 ? ok + " Muted: you will not hear the low battery warning." : ok;
    }

    void Run(Action work, Action done) {
        if (busy) return;
        busy = true;
        ThreadPool.QueueUserWorkItem(delegate {
            string error = null;
            try { work(); } catch (Exception e) { error = e.Message; }
            try {
                BeginInvoke((Action)delegate {
                    busy = false;
                    if (error == null) done(); else Offline(error);
                });
            } catch (InvalidOperationException) { }     // window already closed
        });
    }
}

static class Program {
    [STAThread]
    static void Main() {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        Application.Run(new MainForm());
    }
}
