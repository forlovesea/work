using Microsoft.Win32;
using System.IO.Pipes;
using System.Runtime.InteropServices;
using System.Collections.Concurrent;

static class ShellFiles
{
    [DllImport("shell32.dll")]
    static extern void SHChangeNotify(int id, uint flags, IntPtr item, IntPtr other);
    [DllImport("shell32.dll",CharSet=CharSet.Unicode,ExactSpelling=true)]
    static extern int SHParseDisplayName(string name,IntPtr context,out IntPtr pidl,uint flags,IntPtr attributes);
    [DllImport("shell32.dll",ExactSpelling=true)]
    static extern int SHOpenFolderAndSelectItems(IntPtr pidl,uint count,IntPtr children,uint flags);

    public static void RevealBackup(string path)
    {
        IntPtr item=IntPtr.Zero;
        try{
            Marshal.ThrowExceptionForHR(SHParseDisplayName(path,IntPtr.Zero,out item,0,IntPtr.Zero));
            if(item!=IntPtr.Zero&&SHOpenFolderAndSelectItems(item,0,IntPtr.Zero,0)>=0)return;
        }catch(Exception){ /* Fall back to opening just the directory. */ }
        finally{if(item!=IntPtr.Zero)Marshal.FreeCoTaskMem(item);}
        try{
            System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(
                Path.GetDirectoryName(path)){UseShellExecute=true})?.Dispose();
        }catch(Exception){
            MessageBox.Show("백업을 저장했지만 탐색기를 열지 못했습니다.\n"+path,"FolderBox",MessageBoxButtons.OK,MessageBoxIcon.Information);
        }
    }

    public static void Register()
    {
        RegisterType(".folderbox","FolderBox.LockedFolder","FolderBox 잠긴 폴더","locked");
        RegisterType(".fbb","FolderBox.Backup","FolderBox 백업 정리함","archive");
        RegisterType(".fbox","FolderBox.Backup","FolderBox 백업 정리함","archive");
    }
    static void RegisterType(string suffix,string name,string title,string asset)
    {
        using var classes=Registry.CurrentUser.CreateSubKey(@"Software\Classes");
        using var extension=classes.CreateSubKey(suffix);
        var existing=extension.GetValue("") as string;
        if(!string.IsNullOrEmpty(existing)&&existing!=name)return;
        string dir=Directory.CreateDirectory(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"FolderBox")).FullName;
        string icon=Path.Combine(dir,asset+"-v1.ico");
        if(existing==name&&File.Exists(icon)){
            using var current=classes.OpenSubKey(name+@"\shell\open\command");
            using var image=classes.OpenSubKey(name+@"\DefaultIcon");
            if((string)current?.GetValue("")=="\""+Environment.ProcessPath+"\" \"%1\"" &&
               (string)image?.GetValue("")=="\""+icon+"\",0")return;
        }
        bool changed=false;
        using var input=typeof(ShellFiles).Assembly.GetManifestResourceStream("FolderBox."+asset+".ico");
        using var memory=new MemoryStream();
        input.CopyTo(memory);
        byte[] bytes=memory.ToArray();
        if(!File.Exists(icon)||!File.ReadAllBytes(icon).SequenceEqual(bytes)){
            File.WriteAllBytes(icon,bytes);changed=true;
        }
        void Set(RegistryKey key,string value){
            if((key.GetValue("") as string)==value)return;
            key.SetValue("",value);changed=true;
        }
        using var type=classes.CreateSubKey(name);
        using var picture=type.CreateSubKey("DefaultIcon");
        using var command=type.CreateSubKey(@"shell\open\command");
        Set(type,title);
        Set(picture,"\""+icon+"\",0");
        Set(command,"\""+Environment.ProcessPath+"\" \"%1\"");
        Set(extension,name);
        if(changed)SHChangeNotify(0x08000000,0,IntPtr.Zero,IntPtr.Zero);
    }
    static readonly string Pipe="FolderBox.Open."+System.Diagnostics.Process.GetCurrentProcess().SessionId;
    public static readonly ConcurrentQueue<string> Queue=new();
    public static bool Valid(string path)=>path!=null&&Path.IsPathFullyQualified(path)&&(path.EndsWith(Vault.Suffix,StringComparison.OrdinalIgnoreCase)||BackupFiles.IsBackup(path));
    public static void Send(string path){
        using var client=new NamedPipeClientStream(".",Pipe,PipeDirection.Out,PipeOptions.CurrentUserOnly);
        client.Connect(2000);
        using var writer=new BinaryWriter(client);
        writer.Write(path);
    }
    public static void Listen(Action notify){
        Task.Run(()=>{
            while(true){
                try{
                    using var server=new NamedPipeServerStream(Pipe,PipeDirection.In,1,PipeTransmissionMode.Byte,PipeOptions.CurrentUserOnly);
                    server.WaitForConnection();
                    using var reader=new BinaryReader(server);
                    var path=reader.ReadString();
                    if(Valid(path)){Queue.Enqueue(path);notify();}
                }catch(IOException){Thread.Sleep(200);}
            }
        });
    }
}