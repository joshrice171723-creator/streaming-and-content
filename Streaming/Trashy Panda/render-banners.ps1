$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
$sourcePath=Join-Path (Get-Location) 'Main - OBS.png'
$studio=[System.Drawing.Image]::FromFile($sourcePath)
function Make-Banner {
  param([string]$Name,[int]$Width,[int]$Height,[int]$BandLeft,[int]$BandTop,[int]$ArtWidth,[int]$BandHeight,[int]$TitleX,[int]$TitleY,[int]$FontSize)
  $image=[System.Drawing.Bitmap]::new($Width,$Height)
  $g=[System.Drawing.Graphics]::FromImage($image)
  $g.SmoothingMode=[System.Drawing.Drawing2D.SmoothingMode]::HighQuality
  $g.InterpolationMode=[System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
  $g.TextRenderingHint=[System.Drawing.Text.TextRenderingHint]::AntiAliasGridFit
  $bounds=[System.Drawing.Rectangle]::new(0,0,$Width,$Height)
  $g.DrawImage($studio,$bounds)
  $shade=[System.Drawing.Drawing2D.LinearGradientBrush]::new($bounds,[System.Drawing.Color]::FromArgb(221,6,24,24),[System.Drawing.Color]::FromArgb(245,4,15,19),0.0)
  $g.FillRectangle($shade,$bounds)
  $shade.Dispose()
  $artFrame=[System.Drawing.Rectangle]::new($BandLeft,$BandTop,$ArtWidth,$BandHeight)
  $fit=[double]$BandHeight / $studio.Height
  $paintWidth=[int]($studio.Width*$fit)
  $g.SetClip($artFrame)
  $g.DrawImage($studio,[System.Drawing.Rectangle]::new($BandLeft,$BandTop,$paintWidth,$BandHeight))
  $g.ResetClip()
  $fade=[System.Drawing.Drawing2D.LinearGradientBrush]::new($artFrame,[System.Drawing.Color]::FromArgb(0,5,22,23),[System.Drawing.Color]::FromArgb(255,5,22,23),0.0)
  $blend=[System.Drawing.Drawing2D.Blend]::new()
  $blend.Positions=[single[]]@(0,0.5,1)
  $blend.Factors=[single[]]@(0,0,1)
  $fade.Blend=$blend
  $g.FillRectangle($fade,$artFrame)
  $fade.Dispose()
  $mainFont=[System.Drawing.Font]::new('Bahnschrift',$FontSize,[System.Drawing.FontStyle]::Bold,[System.Drawing.GraphicsUnit]::Pixel)
  $accent=[System.Drawing.SolidBrush]::new([System.Drawing.Color]::FromArgb(251,158,83))
  $nameColor=[System.Drawing.SolidBrush]::new([System.Drawing.Color]::FromArgb(245,244,231))
  $g.FillRectangle($accent,$TitleX+4,$TitleY-12,[int]($FontSize*0.86),5)
  $format=[System.Drawing.StringFormat]::GenericTypographic
  $g.DrawString('TRASHY PANDA',$mainFont,$nameColor,[System.Drawing.PointF]::new($TitleX,$TitleY+11),$format)
  $path=Join-Path (Get-Location) $Name
  $image.Save($path,[System.Drawing.Imaging.ImageFormat]::Png)
  $mainFont.Dispose()
  $accent.Dispose()
  $nameColor.Dispose()
  $g.Dispose()
  $image.Dispose()
  Get-Item -LiteralPath $path | Select-Object Name,Length
}
try {
  Make-Banner 'Trashy Panda - YouTube Banner.png' 2560 1440 528 522 662 396 1175 667 103
  Make-Banner 'Trashy Panda - Kick Banner.png' 1920 1080 126 234 1000 612 915 474 109
} finally {
  $studio.Dispose()
}