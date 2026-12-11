using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Net;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Forms;

[assembly: System.Reflection.AssemblyTitle("Local LLM Tray Controller")]
[assembly: System.Reflection.AssemblyDescription("Minimal system tray controller for portable llama.cpp multi-model router")]
[assembly: System.Reflection.AssemblyProduct("Portable Windows Local LLM Manager")]
[assembly: System.Reflection.AssemblyVersion("1.1.0.0")]

namespace LocalModelTray
{
    static class Program
    {
        [DllImport("user32.dll")]
        private static extern bool SetProcessDPIAware();

        [STAThread]
        static void Main(string[] args)
        {
            string baseDir = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\', '/');
            string mutexId = @"Local\PortableLocalLlmTray_" + Math.Abs(baseDir.ToLowerInvariant().GetHashCode());
            bool createdNew;
            using (Mutex mutex = new Mutex(true, mutexId, out createdNew))
            {
                if (!createdNew)
                {
                    MessageBox.Show(
                        "Local LLM Tray is already running in the system tray.\n模型托盘程序已在右下角运行中。",
                        "Local LLM Tray",
                        MessageBoxButtons.OK,
                        MessageBoxIcon.Information
                    );
                    return;
                }

                try { SetProcessDPIAware(); } catch { }
                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);
                bool autoStart = args != null && Array.Exists(
                    args,
                    a => string.Equals(a, "--autostart", StringComparison.OrdinalIgnoreCase)
                );
                Application.Run(new TrayContext(autoStart));
            }
        }
    }

    sealed class TrayContext : ApplicationContext
    {
        [DllImport("user32.dll", CharSet = CharSet.Auto)]
        private static extern bool DestroyIcon(IntPtr handle);

        private readonly string _rootDir;
        private readonly string _llamaExe;
        private readonly string _pythonExe;
        private readonly string _managePy;
        private readonly string _presetIni;
        private readonly string _logFile;
        private readonly string _settingsFile;
        private readonly int _port;

        private readonly NotifyIcon _tray;
        private readonly Control _invoker;
        private readonly Icon _iconRunning;
        private readonly Icon _iconIdle;
        private readonly Icon _iconStopped;

        private readonly ToolStripMenuItem _statusItem;
        private readonly ToolStripMenuItem _startItem;
        private readonly ToolStripMenuItem _unloadItem;
        private readonly ToolStripMenuItem _stopItem;
        private readonly ToolStripMenuItem _openWebItem;
        private readonly ToolStripMenuItem _openDirItem;
        private readonly ToolStripMenuItem _langItem;
        private readonly ToolStripMenuItem _exitItem;

        private readonly System.Windows.Forms.Timer _pollTimer;
        private Process _serverProc;
        private StreamWriter _logWriter;
        private bool _busy;
        private bool _isRunning;
        private string _loadedModel = "";
        private string _lang = "en"; // English primary; switchable to "zh"

        public TrayContext(bool autoStart)
        {
            _rootDir = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\', '/');
            if (string.Equals(Path.GetFileName(_rootDir), "tray", StringComparison.OrdinalIgnoreCase))
            {
                _rootDir = Directory.GetParent(_rootDir).FullName;
            }

            _llamaExe = Path.Combine(_rootDir, @"runtime\llama.cpp\llama-server.exe");
            _pythonExe = Path.Combine(_rootDir, @".venv\Scripts\python.exe");
            _managePy = Path.Combine(_rootDir, "manage.py");
            _presetIni = Path.Combine(_rootDir, "models-preset.ini");
            _logFile = Path.Combine(_rootDir, @"logs\router-server.log");
            _settingsFile = Path.Combine(_rootDir, ".local-settings.json");
            _port = ReadDefaultPort(Path.Combine(_rootDir, "models.json"), 8081);
            _lang = LoadLanguage(_settingsFile);

            _iconRunning = CreateDotIcon(Color.FromArgb(34, 197, 94), Color.FromArgb(21, 128, 61));   // Green
            _iconIdle = CreateDotIcon(Color.FromArgb(59, 130, 246), Color.FromArgb(29, 78, 216));     // Blue
            _iconStopped = CreateDotIcon(Color.FromArgb(148, 163, 184), Color.FromArgb(71, 85, 105)); // Gray

            ContextMenuStrip menu = new ContextMenuStrip();
            menu.Font = new Font("Segoe UI", 9F, FontStyle.Regular);

            _statusItem = new ToolStripMenuItem { Enabled = false };
            _startItem = new ToolStripMenuItem(null, null, OnStartClick);
            _unloadItem = new ToolStripMenuItem(null, null, OnUnloadClick);
            _stopItem = new ToolStripMenuItem(null, null, OnStopClick);
            _openWebItem = new ToolStripMenuItem(null, null, OnOpenWebClick);
            _openDirItem = new ToolStripMenuItem(null, null, OnOpenDirClick);
            _langItem = new ToolStripMenuItem(null, null, OnToggleLanguageClick);
            _exitItem = new ToolStripMenuItem(null, null, OnExitClick);

            menu.Items.Add(_statusItem);
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add(_startItem);
            menu.Items.Add(_unloadItem);
            menu.Items.Add(_stopItem);
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add(_openWebItem);
            menu.Items.Add(_openDirItem);
            menu.Items.Add(_langItem);
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add(_exitItem);

            _invoker = new Control();
            _invoker.CreateControl();

            _tray = new NotifyIcon
            {
                Icon = _iconStopped,
                Text = "Local LLM: Checking...",
                ContextMenuStrip = menu,
                Visible = true
            };
            _tray.DoubleClick += OnTrayDoubleClick;

            UpdateMenuLabels();
            ApplyUiState(false, "");

            _pollTimer = new System.Windows.Forms.Timer { Interval = 2500 };
            _pollTimer.Tick += delegate { RefreshStatusAsync(); };
            _pollTimer.Start();

            if (autoStart && Process.GetProcessesByName("llama-server").Length == 0)
            {
                OnStartClick(this, EventArgs.Empty);
            }
            else
            {
                RefreshStatusAsync();
            }
        }

        private bool IsZh { get { return string.Equals(_lang, "zh", StringComparison.OrdinalIgnoreCase); } }

        private static string LoadLanguage(string settingsPath)
        {
            try
            {
                if (File.Exists(settingsPath))
                {
                    string txt = File.ReadAllText(settingsPath, Encoding.UTF8);
                    Match m = Regex.Match(txt, "\"lang\"\\s*:\\s*\"(zh|en)\"", RegexOptions.IgnoreCase);
                    if (m.Success) return m.Groups[1].Value.ToLowerInvariant();
                }
            }
            catch { }
            return "en";
        }

        private static void SaveLanguage(string settingsPath, string lang)
        {
            try
            {
                string json = "{\n  \"lang\": \"" + lang + "\"\n}\n";
                File.WriteAllText(settingsPath, json, new UTF8Encoding(false));
            }
            catch { }
        }

        private void OnToggleLanguageClick(object sender, EventArgs e)
        {
            _lang = IsZh ? "en" : "zh";
            SaveLanguage(_settingsFile, _lang);
            UpdateMenuLabels();
            ApplyUiState(_isRunning, _loadedModel);
        }

        private void UpdateMenuLabels()
        {
            if (IsZh)
            {
                _startItem.Text = "▶ 启动模型服务";
                _unloadItem.Text = "💤 卸载当前模型 (释放内存，保留网页)";
                _stopItem.Text = "■ 彻底关闭服务 (释放全部内存)";
                _openWebItem.Text = "🌐 打开聊天网页 (127.0.0.1:" + _port + ")";
                _openDirItem.Text = "📂 打开项目目录";
                _langItem.Text = "🌍 Language: Switch to English";
                _exitItem.Text = "✕ 退出托盘并关闭服务";
            }
            else
            {
                _startItem.Text = "▶ Start Model Service";
                _unloadItem.Text = "💤 Unload Model (Free RAM, Keep Web UI)";
                _stopItem.Text = "■ Stop Service (Free All VRAM/RAM)";
                _openWebItem.Text = "🌐 Open Chat Web UI (127.0.0.1:" + _port + ")";
                _openDirItem.Text = "📂 Open Project Folder";
                _langItem.Text = "🌍 语言: 切换到中文";
                _exitItem.Text = "✕ Exit Tray & Stop Service";
            }
        }

        private static int ReadDefaultPort(string jsonPath, int fallback)
        {
            try
            {
                if (File.Exists(jsonPath))
                {
                    string txt = File.ReadAllText(jsonPath, Encoding.UTF8);
                    Match m = Regex.Match(txt, "\"default_port\"\\s*:\\s*(\\d+)");
                    if (m.Success) return int.Parse(m.Groups[1].Value);
                }
            }
            catch { }
            return fallback;
        }

        private Icon CreateDotIcon(Color fill, Color border)
        {
            using (Bitmap bmp = new Bitmap(32, 32))
            {
                using (Graphics g = Graphics.FromImage(bmp))
                {
                    g.SmoothingMode = SmoothingMode.AntiAlias;
                    g.Clear(Color.Transparent);

                    using (SolidBrush bg = new SolidBrush(Color.FromArgb(240, 15, 23, 42)))
                    using (Pen ring = new Pen(border, 2.2f))
                    {
                        g.FillEllipse(bg, 2, 2, 28, 28);
                        g.DrawEllipse(ring, 2, 2, 28, 28);
                    }

                    using (SolidBrush dot = new SolidBrush(fill))
                    {
                        g.FillEllipse(dot, 8, 8, 16, 16);
                    }

                    using (SolidBrush shine = new SolidBrush(Color.FromArgb(90, 255, 255, 255)))
                    {
                        g.FillEllipse(shine, 10, 9, 7, 5);
                    }
                }
                IntPtr hIcon = bmp.GetHicon();
                Icon cloned = (Icon)Icon.FromHandle(hIcon).Clone();
                DestroyIcon(hIcon);
                return cloned;
            }
        }

        private void RefreshStatusAsync()
        {
            if (_busy) return;
            ThreadPool.QueueUserWorkItem(delegate
            {
                string diskLang = LoadLanguage(_settingsFile);
                bool running = false;
                string loaded = "";
                try
                {
                    HttpWebRequest req = (HttpWebRequest)WebRequest.Create("http://127.0.0.1:" + _port + "/models");
                    req.Timeout = 1200;
                    req.ReadWriteTimeout = 1200;
                    req.Proxy = null;
                    using (HttpWebResponse resp = (HttpWebResponse)req.GetResponse())
                    using (StreamReader sr = new StreamReader(resp.GetResponseStream(), Encoding.UTF8))
                    {
                        string body = sr.ReadToEnd();
                        running = resp.StatusCode == HttpStatusCode.OK;
                        MatchCollection ids = Regex.Matches(
                            body,
                            "\"id\"\\s*:\\s*\"([^\"]+)\"[\\s\\S]*?\"value\"\\s*:\\s*\"(loaded|loading)\""
                        );
                        foreach (Match m in ids)
                        {
                            string slice = m.Value;
                            int lastId = slice.LastIndexOf("\"id\"");
                            if (lastId > 0)
                            {
                                Match sub = Regex.Match(slice.Substring(lastId), "\"id\"\\s*:\\s*\"([^\"]+)\"");
                                if (sub.Success) loaded = sub.Groups[1].Value;
                            }
                            else
                            {
                                loaded = m.Groups[1].Value;
                            }
                            if (m.Groups[2].Value == "loading")
                            {
                                loaded += (diskLang == "zh") ? " (加载中)" : " (loading)";
                            }
                            break;
                        }
                    }
                }
                catch
                {
                    running = Process.GetProcessesByName("llama-server").Length > 0;
                }

                try
                {
                    if (_invoker != null && _invoker.IsHandleCreated)
                    {
                        _invoker.BeginInvoke((MethodInvoker)delegate
                        {
                            if (!string.Equals(_lang, diskLang, StringComparison.OrdinalIgnoreCase))
                            {
                                _lang = diskLang;
                                UpdateMenuLabels();
                            }
                            ApplyUiState(running, loaded);
                        });
                    }
                }
                catch { }
            });
        }

        private void ApplyUiState(bool running, string loadedModel)
        {
            _isRunning = running;
            _loadedModel = loadedModel ?? "";

            if (!running)
            {
                _tray.Icon = _iconStopped;
                if (IsZh)
                {
                    SetTrayText("本地模型服务: 已关闭 (显存/内存已释放)");
                    _statusItem.Text = "⚪ 状态: 已关闭 (内存已释放)";
                }
                else
                {
                    SetTrayText("Local LLM: Stopped (VRAM/RAM Freed)");
                    _statusItem.Text = "⚪ Status: Stopped (Memory Freed)";
                }
            }
            else if (string.IsNullOrEmpty(_loadedModel))
            {
                _tray.Icon = _iconIdle;
                if (IsZh)
                {
                    SetTrayText("本地模型服务: 待命中 (127.0.0.1:" + _port + ")");
                    _statusItem.Text = "🔵 状态: 路由待命中 (发消息自动按需加载)";
                }
                else
                {
                    SetTrayText("Local LLM: Standby (127.0.0.1:" + _port + ")");
                    _statusItem.Text = "🔵 Status: Router Standby (0 GB Model RAM)";
                }
            }
            else
            {
                _tray.Icon = _iconRunning;
                if (IsZh)
                {
                    SetTrayText("运行中: " + _loadedModel + " (:" + _port + ")");
                    _statusItem.Text = "🟢 运行中: " + _loadedModel;
                }
                else
                {
                    SetTrayText("Running: " + _loadedModel + " (:" + _port + ")");
                    _statusItem.Text = "🟢 Running: " + _loadedModel;
                }
            }

            _startItem.Enabled = !running && !_busy;
            _unloadItem.Enabled = running && !string.IsNullOrEmpty(_loadedModel) && !_busy;
            _stopItem.Enabled = running && !_busy;
            _openWebItem.Enabled = running;
        }

        private void SetTrayText(string text)
        {
            if (text.Length > 62) text = text.Substring(0, 62);
            _tray.Text = text;
        }

        private void OnTrayDoubleClick(object sender, EventArgs e)
        {
            if (_isRunning)
            {
                OpenBrowser();
            }
            else
            {
                OnStartClick(sender, e);
            }
        }

        private void OnStartClick(object sender, EventArgs e)
        {
            if (_busy || _isRunning) return;
            if (!File.Exists(_llamaExe))
            {
                MessageBox.Show(
                    IsZh
                        ? "找不到 llama-server.exe，请先双击运行 start.bat 完成初始化:\n" + _llamaExe
                        : "llama-server.exe not found. Please run start.bat first to auto-install runtime:\n" + _llamaExe,
                    IsZh ? "启动失败" : "Runtime Missing",
                    MessageBoxButtons.OK,
                    MessageBoxIcon.Warning
                );
                return;
            }

            _busy = true;
            _statusItem.Text = IsZh ? "⏳ 正在启动服务..." : "⏳ Starting service...";
            _tray.ShowBalloonTip(
                1500,
                IsZh ? "本地模型服务" : "Local LLM Service",
                IsZh ? "正在后台启动多模型路由服务..." : "Starting multi-model router in background...",
                ToolTipIcon.Info
            );

            ThreadPool.QueueUserWorkItem(delegate
            {
                try
                {
                    if (File.Exists(_pythonExe) && File.Exists(_managePy))
                    {
                        ProcessStartInfo psiGen = new ProcessStartInfo
                        {
                            FileName = _pythonExe,
                            Arguments = "\"" + _managePy + "\" router --dry-run",
                            WorkingDirectory = _rootDir,
                            CreateNoWindow = true,
                            UseShellExecute = false
                        };
                        using (Process p = Process.Start(psiGen))
                        {
                            if (p != null) p.WaitForExit(5000);
                        }
                    }

                    if (!File.Exists(_presetIni))
                    {
                        MessageBox.Show(
                            IsZh
                                ? "尚未下载任何模型权重！请先运行 manage.bat download <model_id> 下载模型。"
                                : "No downloaded models found yet! Run `manage.bat list` and `manage.bat download <model_id>` first.",
                            IsZh ? "尚未下载模型" : "No Models Ready",
                            MessageBoxButtons.OK,
                            MessageBoxIcon.Information
                        );
                        return;
                    }

                    Directory.CreateDirectory(Path.GetDirectoryName(_logFile));
                    CloseLogWriter();
                    try
                    {
                        _logWriter = new StreamWriter(
                            new FileStream(_logFile, FileMode.Create, FileAccess.Write, FileShare.ReadWrite),
                            Encoding.UTF8
                        )
                        {
                            AutoFlush = true
                        };
                    }
                    catch
                    {
                        _logWriter = null;
                    }

                    string args = "--models-preset \"" + _presetIni + "\" --models-max 1 --host 127.0.0.1 --port " + _port + " --jinja --no-mmproj-offload";
                    ProcessStartInfo psi = new ProcessStartInfo
                    {
                        FileName = _llamaExe,
                        Arguments = args,
                        WorkingDirectory = _rootDir,
                        CreateNoWindow = true,
                        UseShellExecute = false,
                        RedirectStandardOutput = true,
                        RedirectStandardError = true,
                        StandardOutputEncoding = Encoding.UTF8,
                        StandardErrorEncoding = Encoding.UTF8
                    };

                    _serverProc = new Process { StartInfo = psi, EnableRaisingEvents = true };
                    _serverProc.OutputDataReceived += OnProcLog;
                    _serverProc.ErrorDataReceived += OnProcLog;
                    _serverProc.Start();
                    _serverProc.BeginOutputReadLine();
                    _serverProc.BeginErrorReadLine();

                    Thread.Sleep(800);
                    _tray.ShowBalloonTip(
                        2000,
                        IsZh ? "模型服务已就绪" : "Router Service Online",
                        IsZh
                            ? "双击托盘图标可打开 http://127.0.0.1:" + _port
                            : "Double-click tray icon to open http://127.0.0.1:" + _port,
                        ToolTipIcon.Info
                    );
                }
                catch (Exception ex)
                {
                    MessageBox.Show(
                        (IsZh ? "启动失败: " : "Failed to start: ") + ex.Message,
                        "Local LLM Tray",
                        MessageBoxButtons.OK,
                        MessageBoxIcon.Error
                    );
                }
                finally
                {
                    _busy = false;
                    RefreshStatusAsync();
                }
            });
        }

        private void OnProcLog(object sender, DataReceivedEventArgs e)
        {
            if (e.Data == null) return;
            try
            {
                StreamWriter w = _logWriter;
                if (w != null)
                {
                    lock (w) { w.WriteLine(e.Data); }
                }
            }
            catch { }
        }

        private void CloseLogWriter()
        {
            try
            {
                if (_logWriter != null)
                {
                    _logWriter.Dispose();
                    _logWriter = null;
                }
            }
            catch { }
        }

        private void OnUnloadClick(object sender, EventArgs e)
        {
            if (_busy || !_isRunning || string.IsNullOrEmpty(_loadedModel)) return;
            string modelName = _loadedModel.Replace(" (加载中)", "").Replace(" (loading)", "").Trim();
            _busy = true;
            ThreadPool.QueueUserWorkItem(delegate
            {
                try
                {
                    HttpWebRequest req = (HttpWebRequest)WebRequest.Create("http://127.0.0.1:" + _port + "/models/unload");
                    req.Method = "POST";
                    req.ContentType = "application/json";
                    req.Timeout = 8000;
                    req.Proxy = null;
                    byte[] payload = Encoding.UTF8.GetBytes("{\"model\":\"" + modelName + "\"}");
                    req.ContentLength = payload.Length;
                    using (Stream s = req.GetRequestStream()) { s.Write(payload, 0, payload.Length); }
                    using (HttpWebResponse resp = (HttpWebResponse)req.GetResponse()) { }
                    _tray.ShowBalloonTip(
                        1800,
                        IsZh ? "已卸载模型权重" : "Model Unloaded",
                        IsZh
                            ? modelName + " 显存与内存已释放，网页保持在线。"
                            : modelName + " unloaded from VRAM/RAM. Web UI remains online.",
                        ToolTipIcon.Info
                    );
                }
                catch { }
                finally
                {
                    _busy = false;
                    RefreshStatusAsync();
                }
            });
        }

        private void OnStopClick(object sender, EventArgs e)
        {
            if (_busy) return;
            _busy = true;
            ThreadPool.QueueUserWorkItem(delegate
            {
                StopAllLlamaServers();
                _tray.ShowBalloonTip(
                    1800,
                    IsZh ? "服务已关闭" : "Service Stopped",
                    IsZh
                        ? "llama-server 已退出，全部显存与内存已释放。"
                        : "llama-server exited. All VRAM and system RAM freed.",
                    ToolTipIcon.Info
                );
                _busy = false;
                RefreshStatusAsync();
            });
        }

        private void StopAllLlamaServers()
        {
            try
            {
                if (_serverProc != null && !_serverProc.HasExited)
                {
                    try { _serverProc.Kill(); } catch { }
                }
            }
            catch { }

            foreach (Process p in Process.GetProcessesByName("llama-server"))
            {
                try
                {
                    p.Kill();
                    p.WaitForExit(3000);
                }
                catch { }
                finally
                {
                    p.Dispose();
                }
            }
            CloseLogWriter();
        }

        private void OpenBrowser()
        {
            try
            {
                Process.Start(new ProcessStartInfo
                {
                    FileName = "http://127.0.0.1:" + _port,
                    UseShellExecute = true
                });
            }
            catch { }
        }

        private void OnOpenWebClick(object sender, EventArgs e)
        {
            OpenBrowser();
        }

        private void OnOpenDirClick(object sender, EventArgs e)
        {
            try
            {
                Process.Start(new ProcessStartInfo
                {
                    FileName = _rootDir,
                    UseShellExecute = true
                });
            }
            catch { }
        }

        private void OnExitClick(object sender, EventArgs e)
        {
            _pollTimer.Stop();
            StopAllLlamaServers();
            _tray.Visible = false;
            _tray.Dispose();
            _invoker.Dispose();
            _iconRunning.Dispose();
            _iconIdle.Dispose();
            _iconStopped.Dispose();
            Application.Exit();
        }
    }
}
