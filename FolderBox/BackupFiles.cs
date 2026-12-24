static class BackupFiles
{
    public const string Extension=".fbb";
    static readonly string[] Suffixes=[".zip.fbox",".tar.gz.fbox",".tar.gz",".zip",".fbox",Extension];
    public static bool IsBackup(string path)=>path.EndsWith(Extension,StringComparison.OrdinalIgnoreCase)||path.EndsWith(".fbox",StringComparison.OrdinalIgnoreCase);
    public static string Normalize(string path,string suffix){
        string name=Path.GetFileName(path);
        while(true){
            var tail=Suffixes.FirstOrDefault(x=>name.EndsWith(x,StringComparison.OrdinalIgnoreCase));
            if(tail==null)break;
            name=name[..^tail.Length];
        }
        if(string.IsNullOrWhiteSpace(name))throw new IOException("백업 파일 이름을 입력하세요.");
        return Path.Combine(Path.GetDirectoryName(path)??"",name+suffix);
    }
    public static bool Encrypted(string path){
        if(!IsBackup(path))return false;
        using var src=File.OpenRead(path);
        Span<byte> magic=stackalloc byte[6];
        src.ReadExactly(magic);
        if(magic.SequenceEqual("FBOX01"u8))return true;
        if(magic.StartsWith("PK"u8)||(magic[0]==31&&magic[1]==139))return false;
        throw new InvalidDataException("지원하지 않거나 손상된 백업입니다.");
    }
}