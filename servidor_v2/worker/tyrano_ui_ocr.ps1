param([string]$Image,[string]$Language="en-US",[switch]$Server)
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false)
[Console]::InputEncoding=[System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null=[Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]
$null=[Windows.Storage.FileAccessMode,Windows.Storage,ContentType=WindowsRuntime]
$null=[Windows.Storage.Streams.IRandomAccessStream,Windows.Storage.Streams,ContentType=WindowsRuntime]
$null=[Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics.Imaging,ContentType=WindowsRuntime]
$null=[Windows.Graphics.Imaging.SoftwareBitmap,Windows.Graphics.Imaging,ContentType=WindowsRuntime]
$null=[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
$null=[Windows.Media.Ocr.OcrResult,Windows.Foundation,ContentType=WindowsRuntime]
$null=[Windows.Globalization.Language,Windows.Globalization,ContentType=WindowsRuntime]
$asTask=([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
   $_.Name -eq 'AsTask' -and $_.IsGenericMethodDefinition -and $_.GetParameters().Count -eq 1 -and
   $_.GetParameters()[0].ParameterType.Name.StartsWith('IAsyncOperation') -and $_.GetGenericArguments().Count -eq 1
 } | Select-Object -First 1)
function Await($operation,[Type]$type) {
 $t=$asTask.MakeGenericMethod($type).Invoke($null,@($operation))
 $t.Wait(-1)|Out-Null
 return $t.Result
}
$engine=[Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage([Windows.Globalization.Language]::new($Language))
if (!$engine) { $engine=[Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages() }
if (!$engine) { throw 'OCR_LANGUAGE_NOT_INSTALLED' }
function Recognize($Image) {
$file=Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($Image)) ([Windows.Storage.StorageFile])
$stream=Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
try {
 $decoder=Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
 $bitmap=Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
 try {
  $result=Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
  $lines=@()
  foreach($line in $result.Lines) {
   if ($line.Words.Count -eq 0) { continue }
   $l=1e9;$t=1e9;$r=0;$b=0;$words=@()
   foreach($word in $line.Words) {$q=$word.BoundingRect;$l=[Math]::Min($l,$q.X);$t=[Math]::Min($t,$q.Y);$r=[Math]::Max($r,$q.X+$q.Width);$b=[Math]::Max($b,$q.Y+$q.Height);$words+=@{text=$word.Text;x=[int]$q.X;y=[int]$q.Y;w=[int]$q.Width;h=[int]$q.Height}}
   $lines+=@{text=$line.Text;x=[int]$l;y=[int]$t;w=[int]($r-$l);h=[int]($b-$t);words=$words}
  }
  @{language=$engine.RecognizerLanguage.LanguageTag;lines=$lines} | ConvertTo-Json -Depth 6 -Compress
 } finally { $bitmap.Dispose() }
} finally { $stream.Dispose() }

}
if ($Server) {
  while ($null -ne ($line=[Console]::ReadLine())) {
    try { $req=$line | ConvertFrom-Json; Recognize $req.image } catch { @{error='OCR_FRAME_FAILED'} | ConvertTo-Json -Compress }
  }
} else { Recognize $Image }


