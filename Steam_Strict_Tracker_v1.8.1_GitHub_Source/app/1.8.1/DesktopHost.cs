using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Text;
using System.Collections.Generic;
using System.Windows.Forms;
using System.Web.Script.Serialization;
#if WEBVIEW
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;
#endif

namespace SST {
  static class Program {
    [STAThread] static void Main(string[] args) {
      Application.EnableVisualStyles(); Application.SetCompatibleTextRenderingDefault(false);
      if (args.Length != 3) { MessageBox.Show("Launch using Steam Strict Tracker.exe.", "Steam Strict Tracker"); return; }
      Uri uri;
      if (!Uri.TryCreate(args[0], UriKind.Absolute, out uri) || uri.Scheme != "http" || uri.Host != "127.0.0.1" || uri.Port <= 0) return;
      try { Application.Run(new Host(uri, args[1], args[2] == "en")); }
      catch (Exception e) { Console.Error.WriteLine(e); MessageBox.Show("Desktop host failed: " + e.Message, "Steam Strict Tracker"); Environment.ExitCode=24; }
    }
  }
  sealed class Host : Form {
    readonly string version=File.ReadAllText(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"VERSION")).Trim();
    readonly Uri home; readonly string session; readonly bool en;
    readonly NotifyIcon tray; readonly Timer poll; readonly Icon icon;
    readonly Panel fallback; readonly Label status; readonly Button open, install;
    bool exiting; int eventCount;
#if WEBVIEW
    readonly WebView2 view;
    readonly Timer startupDelay, startupTimeout;
    bool startupPending=true;
    ulong? startupNavigationId;
#endif
    string T(string zh, string english) { return en ? english : zh; }
    public Host(Uri url, string dir, bool english) {
      home=url; session=dir; en=english;
      Text="Steam Strict Tracker — V"+version; StartPosition=FormStartPosition.CenterScreen;
      Size=new Size(1450,950); MinimumSize=new Size(840,560); BackColor=Color.FromArgb(16,23,34);
      icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath); Icon=icon;
      var menu=new MenuStrip(); var file=new ToolStripMenuItem(T("程序", "App"));
      file.DropDownItems.Add(T("打开备用浏览器", "Open in browser"), null, (s,e)=>OpenHome());
      file.DropDownItems.Add(T("最小化到托盘", "Minimize to tray"),null,(s,e)=>Hide());
      file.DropDownItems.Add(T("关于", "About"),null,(s,e)=>MessageBox.Show(T("Steam Strict Tracker "+version+"\n独立非官方项目\n创意与需求：项目发起人（署名待确认）\nAI 协作开发：ChatGPT", "Steam Strict Tracker "+version+"\nUnofficial project\nConcept: project founder (credit pending)\nAI-assisted development: ChatGPT"),"Steam Strict Tracker"));
      file.DropDownItems.Add(T("退出程序", "Quit"),null,(s,e)=>Quit()); menu.Items.Add(file); MainMenuStrip=menu;
      fallback=new Panel { Dock=DockStyle.Fill, BackColor=BackColor };
      status=new Label { Dock=DockStyle.Top, Height=120, Padding=new Padding(25), ForeColor=Color.White, Text=T("正在初始化独立桌面窗口…", "Initializing desktop window…"), Font=new Font("Segoe UI",12) };
      open=new Button { Text=T("打开备用浏览器", "Open in browser"), Dock=DockStyle.Top, Height=45, ForeColor=Color.Black, BackColor=Color.WhiteSmoke, UseVisualStyleBackColor=false }; open.Click+=(s,e)=>OpenHome();
      install=new Button { Text=T("WebView2 官方下载 / 帮助", "WebView2 official download / help"), Dock=DockStyle.Top, Height=45, ForeColor=Color.Black, BackColor=Color.WhiteSmoke, UseVisualStyleBackColor=false }; install.Click+=(s,e)=>External("https://developer.microsoft.com/microsoft-edge/webview2/");
      fallback.Controls.Add(install); fallback.Controls.Add(open); fallback.Controls.Add(status);
#if WEBVIEW
      view=new WebView2 { Dock=DockStyle.Fill, Visible=false }; Controls.Add(view);
#endif
      Controls.Add(fallback); Controls.Add(menu); menu.Dock=DockStyle.Top;
      tray=new NotifyIcon { Icon=icon, Text="Steam Strict Tracker", Visible=true };
      var trayMenu=new ContextMenuStrip(); trayMenu.Items.Add(T("显示主窗口", "Show window"), null, (s,e)=>Restore());
      trayMenu.Items.Add(T("打开备用浏览器", "Open in browser"), null, (s,e)=>OpenHome());
      trayMenu.Items.Add(T("退出程序", "Quit"),null,(s,e)=>Quit()); tray.ContextMenuStrip=trayMenu;
      tray.DoubleClick+=(s,e)=>Restore(); tray.BalloonTipClicked+=(s,e)=>Restore();
      FormClosing+=OnClosing;
      poll=new Timer { Interval=2000 }; poll.Tick+=(s,e)=>PollEvents(); poll.Start();
#if WEBVIEW
      // Keep the window transparent until navigation succeeds; only show a neutral loading panel if slow.
      Opacity=0; open.Visible=false; install.Visible=false;
      startupDelay=new Timer { Interval=900 };
      startupDelay.Tick+=(s,e)=>{startupDelay.Stop();if(startupPending && !exiting)Opacity=1;};
      startupTimeout=new Timer { Interval=20000 };
      startupTimeout.Tick+=(s,e)=>ShowFailure(T("独立窗口加载超时。请使用备用浏览器或退出后重试。", "Desktop startup timed out. Open in browser or restart the app."));
      Shown+=Init;
#else
      status.Text=T("WebView2 SDK 不可用，已保留后台扫描服务。请使用备用浏览器；联网后重启安装器重试桌面组件。", "WebView2 SDK unavailable. The local service remains active. Open in browser, then rerun setup when online.");
#endif
    }
    void Restore() { Show(); WindowState=FormWindowState.Normal; Activate(); }
    void Quit() {
      if(MessageBox.Show(T("退出将停止当前扫描，已保存的历史记录会保留。确定退出？", "Quit will stop any active scan. Saved history is retained. Quit?"),"Steam Strict Tracker",MessageBoxButtons.YesNo,MessageBoxIcon.Question)==DialogResult.Yes){exiting=true;Close();}
    }
    void OnClosing(object sender, FormClosingEventArgs e) {
      if(!exiting && e.CloseReason==CloseReason.UserClosing) { e.Cancel=true;Hide();tray.ShowBalloonTip(3500,"Steam Strict Tracker",T("程序已进入托盘，后台扫描继续。", "Running in the system tray; scans continue."),ToolTipIcon.Info);return; }
      poll.Stop();tray.Visible=false;tray.Dispose();
#if WEBVIEW
      startupPending=false; startupDelay.Stop();startupTimeout.Stop();startupDelay.Dispose();startupTimeout.Dispose();
#endif
    }
    void External(string url) { try { Uri u; if(Uri.TryCreate(url,UriKind.Absolute,out u) && u.Scheme=="https" && String.IsNullOrEmpty(u.UserInfo)) Process.Start(new ProcessStartInfo(u.AbsoluteUri){UseShellExecute=true}); } catch(Exception e) { MessageBox.Show(e.Message); } }
    void OpenHome(){ try{ Process.Start(new ProcessStartInfo(home.AbsoluteUri){UseShellExecute=true}); }catch(Exception e){MessageBox.Show(e.Message);} }
#if WEBVIEW
    bool Local(string url) { Uri u;return Uri.TryCreate(url,UriKind.Absolute,out u) && u.Scheme=="http" && u.Host=="127.0.0.1" && u.Port==home.Port && String.IsNullOrEmpty(u.UserInfo); }
    void ShowFailure(string message) {
      if(exiting || IsDisposed)return;
      startupPending=false;startupDelay.Stop();startupTimeout.Stop();
      Console.Error.WriteLine("Desktop host: "+message);
      view.Visible=false;status.Text=message;open.Visible=true;install.Visible=true;fallback.Visible=true;Opacity=1;
    }
    void ShowReady() {
      if(!startupPending || exiting || IsDisposed)return;
      startupPending=false;startupDelay.Stop();startupTimeout.Stop();
      fallback.Visible=false;view.Visible=true;Opacity=1;
      Console.WriteLine("Desktop host: initial navigation succeeded");
    }
    async void Init(object sender,EventArgs e) {
      startupDelay.Start();startupTimeout.Start();
      try {
        var handle=view.Handle; // ensure HWND exists even while the control is initially hidden
        var opts=new CoreWebView2EnvironmentOptions(); opts.AllowSingleSignOnUsingOSPrimaryAccount=false;
        var env=await CoreWebView2Environment.CreateAsync(null,(Environment.GetEnvironmentVariable("SST_WEBVIEW_DATA_DIR") ?? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"SteamStrictTracker","webview2")),opts);
        if(!startupPending || exiting || IsDisposed)return;
        await view.EnsureCoreWebView2Async(env);
        if(!startupPending || exiting || IsDisposed)return;
        var core=view.CoreWebView2;
        core.Settings.AreDevToolsEnabled=false;core.Settings.IsPasswordAutosaveEnabled=false;core.Settings.IsGeneralAutofillEnabled=false;core.Settings.IsWebMessageEnabled=false;
        core.NavigationStarting+=(s,a)=>{
          if(!Local(a.Uri)){a.Cancel=true;if(a.IsUserInitiated)External(a.Uri);return;}
          if(startupPending && !startupNavigationId.HasValue)startupNavigationId=a.NavigationId;
        };
        core.NavigationCompleted+=(s,a)=>{
          if(!startupPending || !startupNavigationId.HasValue || a.NavigationId!=startupNavigationId.Value)return;
          if(a.IsSuccess && Local(core.Source))ShowReady();
          else ShowFailure(T("主界面加载失败。请使用备用浏览器或退出后重试。", "Dashboard failed to load. Open in browser or restart the app.")+"\n"+a.WebErrorStatus);
        };
        core.NewWindowRequested+=(s,a)=>{a.Handled=true;if(a.IsUserInitiated){if(Local(a.Uri))core.Navigate(a.Uri);else External(a.Uri);}};
        core.PermissionRequested+=(s,a)=>{a.State=CoreWebView2PermissionState.Deny;};
        core.ProcessFailed+=(s,a)=>ShowFailure(T("桌面渲染进程异常，请使用备用浏览器或重启程序。", "Desktop rendering failed. Use the browser fallback or restart the app."));
        core.Navigate(home.AbsoluteUri);
      } catch(Exception ex) {if(startupPending)ShowFailure(T("独立窗口初始化失败。可使用备用浏览器，或安装 Microsoft WebView2 Runtime 后重试。\n", "Desktop initialization failed. Use the browser fallback or install Microsoft WebView2 Runtime and retry.\n")+ex.Message);}
    }
#endif
    void PollEvents(){
      try {
        string path=Path.Combine(session,"events.jsonl"); if(!File.Exists(path))return;
        string text; using(var file=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.ReadWrite))using(var reader=new StreamReader(file,Encoding.UTF8)){text=reader.ReadToEnd();}
        string[] lines=text.Split('\n');var serializer=new JavaScriptSerializer();
        while(eventCount<lines.Length-1){
          string line=lines[eventCount++]; if(String.IsNullOrWhiteSpace(line))continue;
          var d=serializer.Deserialize<Dictionary<string,object>>(line); string outcome=Convert.ToString(d["outcome"]);string mode=Convert.ToString(d["mode"]); int count=Convert.ToInt32(d["new_items"]), apps=Convert.ToInt32(d["new_apps"]);
          string title=T("成就扫描结束", "Achievement scan finished"), msg=T("已处理 ", "Processed ")+d["done"]+" / "+d["total"];
          if(mode=="import") title=T("游戏库同步结束", "Library sync finished");
          if(outcome=="stopped")title=T("扫描已停止", "Scan stopped"); else if(outcome=="failed")title=T("扫描失败，请检查软件", "Scan failed; check the app");
          if(count>0)msg+="\n"+T("新发现未解锁成就：", "New missing achievements: ")+count+T(" 项 / 涉及 "," across ")+apps+T(" 款游戏", " games");
          tray.ShowBalloonTip(5000,title,msg,outcome=="failed"?ToolTipIcon.Warning:ToolTipIcon.Info);
        }
      } catch(IOException){} catch(UnauthorizedAccessException){} catch(Exception){}
    }
  }
}
