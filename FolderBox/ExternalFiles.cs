using System.Diagnostics;
using System.IO.Compression;
using System.ComponentModel;
using System.Runtime.InteropServices;

sealed class ExternalFiles:IDisposable
{
    // Warning only. Windows decides how to open each file.
    static readonly HashSet<string> Active=new(
        (".exe .com .scr .pif .msi .msp .mst .msix .appx .application .bat .cmd .ps1 .psm1 .vbs .vbe .js .jse .wsf .wsh .hta "+
         ".lnk .url .website .reg .cpl .msc .jar .py .pyw .sh .chm .scf .inf .gadget .docm .xlsm .pptm .xlam .ppam .sct .ahk").Split(' '),
        StringComparer.OrdinalIgnoreCase);
    internal static bool Warn(string name)=>Active.Contains(Path.GetExtension(name));
    readonly Dictionary<ZipArchiveEntry,string> copies=new();
    public string Prepare(ZipArchiveEntry entry){
        string name=entry.Name;
        if(name.Length==0||name.IndexOfAny(Path.GetInvalidFileNameChars())>=0||
           name.TrimEnd(' ','.')!=name||System.Text.RegularExpressions.Regex.IsMatch(name.Split('.')[0].TrimEnd(),@"^(CON|AUX|PRN|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[0-9¹²³])$",System.Text.RegularExpressions.RegexOptions.IgnoreCase|System.Text.RegularExpressions.RegexOptions.CultureInvariant))
            throw new IOException("Windows에서 사용할 수 없는 파일 이름입니다.");
        if(copies.TryGetValue(entry,out var existing)&&File.Exists(existing))return existing;
        var dir=Directory.CreateTempSubdirectory("FolderBox-View-");
        string path=Path.Combine(dir.FullName,name);
        copies[entry]=path;
        try{
            using(var output=new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.None))
            using(var src=entry.Open()){
                src.CopyTo(output);
                if(output.Length!=entry.Length)throw new InvalidDataException();
            }
            File.SetAttributes(path,FileAttributes.ReadOnly);
            return path;
        }catch{Remove(entry);throw;}
    }
    [DllImport("shell32.dll",CharSet=CharSet.Unicode,ExactSpelling=true)]
    static extern int SHOpenWithDialog(IntPtr owner,ref OpenInfo info);
    [StructLayout(LayoutKind.Sequential,CharSet=CharSet.Unicode)]
    struct OpenInfo{public string File;public IntPtr Class;public uint Flags;}
    public void Launch(ZipArchiveEntry entry,IntPtr owner,bool choose=false){
        if(Warn(entry.Name)&&MessageBox.Show(Control.FromHandle(owner),
            $"이 파일은 프로그램을 실행하거나 PC 설정을 변경할 수 있습니다.\n\n{entry.FullName}\n\n신뢰하는 파일만 여세요. 계속할까요?",
            "파일 실행 확인",MessageBoxButtons.YesNo,MessageBoxIcon.Warning,MessageBoxDefaultButton.Button2)!=DialogResult.Yes)return;
        var path=Prepare(entry);
        if(Vault.Link(path)||Vault.Link(Path.GetDirectoryName(path)))throw new IOException("임시 경로가 변경되었습니다.");
        if(!choose){
            try{
                Process.Start(new ProcessStartInfo(path){UseShellExecute=true,WorkingDirectory=Path.GetDirectoryName(path)})?.Dispose();
                return;
            }catch(Win32Exception ex)when(ex.NativeErrorCode is 1155 or 31){}
            catch(Win32Exception ex)when(ex.NativeErrorCode==1223){return;}
        }
        var info=new OpenInfo{File=path,Flags=4};
        int hr=SHOpenWithDialog(owner,ref info);
        if(hr<0&&hr!=unchecked((int)0x800704C7))Marshal.ThrowExceptionForHR(hr);
    }
    void Remove(ZipArchiveEntry entry){
        string path=copies[entry];
        try{
            if(File.Exists(path)){
                if(Vault.Link(path)||Vault.Link(Path.GetDirectoryName(path)))throw new IOException("임시 경로가 변경되었습니다.");
                File.SetAttributes(path,FileAttributes.Normal);
                File.Delete(path);
            }
            var dir=Path.GetDirectoryName(path);
            // Other files may be user-created exports. Never delete those or trap the viewer.
            if(Directory.Exists(dir)&&!Directory.EnumerateFileSystemEntries(dir).Any())Directory.Delete(dir,false);
            copies.Remove(entry);
        }catch(IOException){}catch(UnauthorizedAccessException){}
    }
    public string Cleanup(){
        foreach(var e in copies.Keys.ToArray())Remove(e);
        return copies.Count==0?null:Path.GetDirectoryName(copies.Values.First());
    }
    public void Dispose()=>Cleanup();
}