param(
    [switch]$Check,
    [string]$WorkspaceRoot = (Join-Path $PSScriptRoot '..\..\..'),
    [ValidateRange(1,65535)][int]$PosePort = 17872,
    [ValidateRange(1,65535)][int]$TrackerPort = 17849
)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.Net.Http
[Windows.Forms.Application]::EnableVisualStyles()

$workspace = [IO.Path]::GetFullPath($WorkspaceRoot)
$referenceRoot = Join-Path $workspace 'Studio Assets\Raccoon Avatar\Tencent HY 3D\Stylized Modular - Active\05 - Review Previews\V06 Seated - Expression Concepts'
$python = Join-Path $env:LOCALAPPDATA 'WoW Broadcast\Tracking\.venv\Scripts\python.exe'
$deviceTool = Join-Path $workspace 'Streaming\Raccoon Studio\Raccoon Private Runtime\camera-device.py'
$productionPanelRoot = Join-Path $workspace 'Streaming\Raccoon Studio\Final OBS Setup'
$poseService = Join-Path $PSScriptRoot 'Face Tracking Service.mjs'
$ownsPoseService = !$Check -and $PSScriptRoot -eq $productionPanelRoot -and $PosePort -eq 17872 -and $TrackerPort -eq 17849
$identity = 'cad60648e18563c4f3699840860a92ebbd6ad1546ef2ca5960441c01c8187279'
$poses = [ordered]@{
    Shock = @{
        Name = 'Shock'
        Reference = 'Individual References\02 Shock - Front.png'
        Guide = 'Raise your brows, open your eyes wide, and drop your jaw.'
    }
    Glare = @{
        Name = 'Angry Glare'
        Reference = 'Individual References\03 Angry Glare - Front.png'
        Guide = 'Lower your brows, narrow your eyes, and hold your mouth tense.'
    }
    Smirk = @{
        Name = 'Skeptical Smirk'
        Reference = 'Individual References\04 Skeptical Smirk - Front.png'
        Guide = 'Lift one corner of your mouth. Keep the other side relaxed.'
    }
    Tongue = @{
        Name = 'Tongue Out'
        Reference = 'V06 Seated - Tongue Out Reference.png'
        Guide = 'Face the camera and stick your tongue out past your lower lip.'
    }
}
$poseKeys = @($poses.Keys)
$referenceImages = @{}
$referenceErrors = @{}

$surface = [Drawing.Color]::FromArgb(15, 24, 29)
$panelColor = [Drawing.Color]::FromArgb(23, 37, 43)
$buttonColor = [Drawing.Color]::FromArgb(36, 59, 66)
$disabledButtonColor = [Drawing.Color]::FromArgb(107, 123, 130)
$lineColor = [Drawing.Color]::FromArgb(63, 91, 98)
$muted = [Drawing.Color]::FromArgb(193, 208, 212)
$accent = [Drawing.Color]::FromArgb(138, 244, 209)
$accentFill = [Drawing.Color]::FromArgb(33, 86, 76)
$warning = [Drawing.Color]::FromArgb(255, 196, 149)

$form = New-Object Windows.Forms.Form
$form.Text = 'Raccoon Studio Face Tracking'
$form.ClientSize = [Drawing.Size]::new(1052, 798)
$form.AutoScroll = $true
$form.AutoScrollMinSize = $form.ClientSize
$form.FormBorderStyle = 'Sizable'
$form.MinimumSize = [Drawing.Size]::new(720, 500)
$form.MaximizeBox = $false
$form.StartPosition = 'CenterScreen'
$form.BackColor = $surface
$form.ForeColor = [Drawing.Color]::White
$form.Font = [Drawing.Font]::new('Segoe UI', 10)
$form.AutoScaleMode = 'Dpi'

function Add-PanelLabel($Parent, $Text, $X, $Y, $Width, $Height) {
    $label = New-Object Windows.Forms.Label
    $label.Text = $Text
    $label.SetBounds($X, $Y, $Width, $Height)
    $Parent.Controls.Add($label)
    return $label
}

function Add-PanelButton($Parent, $Text, $X, $Y, $Width, $Height) {
    $button = New-Object Windows.Forms.Button
    $button.Text = $Text
    $button.AccessibleName = $Text
    $button.UseMnemonic = $false
    $button.FlatStyle = 'Flat'
    $button.FlatAppearance.BorderColor = $lineColor
    $button.BackColor = $buttonColor
    $button.Add_EnabledChanged({
        $this.BackColor = if ($this.Enabled) { $buttonColor } else { $disabledButtonColor }
    })
    $button.SetBounds($X, $Y, $Width, $Height)
    $Parent.Controls.Add($button)
    return $button
}

$title = Add-PanelLabel $form 'Pose fitting' 20 13 1012 40
$title.Font = [Drawing.Font]::new('Segoe UI', 21, [Drawing.FontStyle]::Bold)
$poseBox = New-Object Windows.Forms.ComboBox
$poseBox.AccessibleName = 'Pose'
$poseBox.DropDownStyle = 'DropDownList'
$poseBox.SetBounds(518, 86, 514, 28)
foreach ($key in $poseKeys) { [void]$poseBox.Items.Add($poses[$key].Name) }
$form.Controls.Add($poseBox)

$photo = New-Object Windows.Forms.PictureBox
$photo.BackColor = $panelColor
$photo.SizeMode = 'Zoom'
$photo.SetBounds(20, 62, 478, 478)
$form.Controls.Add($photo)
$referenceError = Add-PanelLabel $form '' 48 268 422 60
$referenceError.TextAlign = 'MiddleCenter'
$referenceError.BackColor = $panelColor
$referenceError.ForeColor = $warning
$referenceError.Visible = $false

$poseLabel = Add-PanelLabel $form 'Pose' 518 61 514 24
$poseGuide = Add-PanelLabel $form '' 518 123 514 46
$poseGuide.ForeColor = $muted
$previewButton = Add-PanelButton $form 'Preview on raccoon' 518 172 250 38
$followButton = Add-PanelButton $form 'Follow webcam' 782 172 250 38
$strengthLabel = Add-PanelLabel $form 'Preview strength 100%' 518 226 170 30
$strengthLabel.ForeColor = $muted
$strength = New-Object Windows.Forms.TrackBar
$strength.AccessibleName = 'Preview strength'
$strength.SetBounds(686, 217, 346, 36)
$strength.Maximum = 100
$strength.SmallChange = 1
$strength.LargeChange = 10
$strength.TickFrequency = 25
$strength.Value = 100
$form.Controls.Add($strength)
$previewStatus = Add-PanelLabel $form '' 518 256 514 42
$previewStatus.ForeColor = $accent

$tabs = New-Object Windows.Forms.TabControl
$tabs.SetBounds(518, 294, 514, 353)
$form.Controls.Add($tabs)
function Add-PanelTab([string]$Name) {
    $page = [Windows.Forms.TabPage]::new($Name)
    $page.BackColor = $panelColor
    $page.ForeColor = [Drawing.Color]::White
    $tabs.TabPages.Add($page)
    return $page
}
$takeTab = Add-PanelTab 'Webcam take'
$fitTab = Add-PanelTab 'Cue fit'
$motionTab = Add-PanelTab 'Motion'

$takeCue = Add-PanelLabel $takeTab '' 10 12 486 33
$takeCue.Font = [Drawing.Font]::new('Segoe UI', 17, [Drawing.FontStyle]::Bold)
$takeStatus = Add-PanelLabel $takeTab '' 10 51 486 47
$takeStatus.ForeColor = $muted
$takeProgress = Add-PanelLabel $takeTab '' 10 98 486 25
$takeProgress.ForeColor = $accent
$startNeutral = Add-PanelButton $takeTab 'Start neutral' 10 126 236 35
$stopNeutral = Add-PanelButton $takeTab 'Stop neutral' 260 126 236 35
$startActive = Add-PanelButton $takeTab 'Start active pose' 10 169 236 35
$stopActive = Add-PanelButton $takeTab 'Stop active pose & fit' 260 169 236 35
$cancelTake = Add-PanelButton $takeTab 'Cancel take' 10 212 236 35
$takeResult = Add-PanelLabel $takeTab '' 10 258 486 62

$fitLabel = Add-PanelLabel $fitTab '' 10 9 486 42
$fitLabel.ForeColor = $muted
function Add-SettingsGrid($Parent, [string]$Name, [int]$Y, [int]$Height, [int]$RowHeight) {
    $grid = New-Object Windows.Forms.DataGridView
    $grid.AccessibleName = $Name
    $grid.AllowUserToAddRows = $false
    $grid.AllowUserToDeleteRows = $false
    $grid.AllowUserToResizeRows = $false
    $grid.MultiSelect = $false
    $grid.RowHeadersVisible = $false
    $grid.BackgroundColor = $surface
    $grid.GridColor = $lineColor
    $grid.DefaultCellStyle.BackColor = $surface
    $grid.DefaultCellStyle.ForeColor = [Drawing.Color]::White
    $grid.DefaultCellStyle.SelectionBackColor = $accentFill
    $grid.RowTemplate.Height = $RowHeight
    $grid.SetBounds(10, $Y, 486, $Height)
    $Parent.Controls.Add($grid)
    return $grid
}
function Add-SettingsColumn($Grid, [string]$Name, [string]$Header, [int]$Width, [bool]$ReadOnly) {
    $column = [Windows.Forms.DataGridViewTextBoxColumn]::new()
    $column.Name = $Name
    $column.HeaderText = $Header
    $column.Width = $Width
    $column.ReadOnly = $ReadOnly
    $column.SortMode = 'NotSortable'
    if ($Name -ne 'cue') { $column.DefaultCellStyle.Alignment = 'MiddleRight' }
    if (!$ReadOnly) { $column.DefaultCellStyle.BackColor = $buttonColor }
    [void]$Grid.Columns.Add($column)
}
$fitRows = Add-SettingsGrid $fitTab 'Live and saved cue values' 48 160 26
Add-SettingsColumn $fitRows 'cue' 'Cue' 180 $true
Add-SettingsColumn $fitRows 'live' 'Live' 68 $true
Add-SettingsColumn $fitRows 'neutral' 'Neutral' 68 $true
Add-SettingsColumn $fitRows 'start' 'Trigger' 72 $false
Add-SettingsColumn $fitRows 'full' 'Full' 72 $false
$applyFit = Add-PanelButton $fitTab 'Save cue edits' 10 220 236 34
$undoFit = Add-PanelButton $fitTab 'Undo last change' 260 220 236 34
$fitStatus = Add-PanelLabel $fitTab '' 10 263 486 45

$motionNames = [ordered]@{
    jaw = 'Jaw opening'
    smile = 'Smile'
    gazeX = 'Horizontal gaze'
    gazeY = 'Vertical gaze'
    browL = 'Left brow'
    browR = 'Right brow'
    turn = 'Head turn'
    tilt = 'Head tilt'
    sway = 'Sway'
}
$motionHelp = Add-PanelLabel $motionTab 'Live input is the camera reading. Start and full set where motion begins and reaches its limit.' 10 8 486 42
$motionHelp.ForeColor = $muted
$motionRows = Add-SettingsGrid $motionTab 'Live input and motion settings' 51 218 21
Add-SettingsColumn $motionRows 'cue' 'Movement' 129 $true
Add-SettingsColumn $motionRows 'live' 'Live %' 61 $true
Add-SettingsColumn $motionRows 'start' 'Start %' 62 $false
Add-SettingsColumn $motionRows 'full' 'Full %' 59 $false
Add-SettingsColumn $motionRows 'gain' 'Strength %' 83 $false
Add-SettingsColumn $motionRows 'speed' 'Speed %' 70 $false
$motionRows.Columns['start'].ToolTipText = 'Use 0% to 100%. Leave at least 1 point between start and full.'
$motionRows.Columns['full'].ToolTipText = $motionRows.Columns['start'].ToolTipText
$motionRows.Columns['gain'].ToolTipText = 'Use 0% to 200%. The default is 100%.'
$motionRows.Columns['speed'].ToolTipText = 'Use 25% to 250%. The default is 100%.'
$applyMotion = Add-PanelButton $motionTab 'Apply motion settings' 10 277 236 30
$defaultMotion = Add-PanelButton $motionTab 'Defaults' 260 277 236 30
$motionStatus = Add-PanelLabel $motionTab '' 10 310 486 18

$cameraPanel = New-Object Windows.Forms.Panel
$cameraPanel.BackColor = $panelColor
$cameraPanel.SetBounds(20, 666, 1012, 113)
$form.Controls.Add($cameraPanel)
$cameraHeading = Add-PanelLabel $cameraPanel '' 12 6 480 29
$cameraHeading.Font = [Drawing.Font]::new('Segoe UI', 14, [Drawing.FontStyle]::Bold)
$cameraBox = New-Object Windows.Forms.ComboBox
$cameraBox.AccessibleName = 'Camera device'
$cameraBox.DropDownStyle = 'DropDownList'
$cameraBox.DropDownWidth = 430
$cameraBox.SetBounds(14, 43, 516, 28)
$cameraPanel.Controls.Add($cameraBox)
$refresh = Add-PanelButton $cameraPanel 'Refresh' 540 39 76 34
$start = Add-PanelButton $cameraPanel 'Start webcam' 628 39 124 34
$recenter = Add-PanelButton $cameraPanel 'Recenter' 762 39 104 34
$stop = Add-PanelButton $cameraPanel 'Stop webcam' 876 39 122 34
$cameraGuide = Add-PanelLabel $cameraPanel '' 14 78 984 33
$cameraGuide.ForeColor = $muted
$cameraMotion = Add-PanelLabel $cameraPanel '' 666 10 332 23
$cameraMotion.ForeColor = $accent
$cameraMotion.TextAlign = 'TopRight'

$handler = [Net.Http.HttpClientHandler]::new()
$handler.UseProxy = $false
$handler.AllowAutoRedirect = $false
$client = [Net.Http.HttpClient]::new($handler)
$client.Timeout = [TimeSpan]::FromSeconds(2.5)
$poseChannel = @{
    Origin = "http://127.0.0.1:$PosePort"
    Poll = '/state'
    NextPoll = [DateTime]::MinValue
    Pending = $null
    Queued = $null
    State = $null
    Error = ''
    ErrorPath = ''
    Completed = ''
    ValidateTracker = $false
    HasPolled = $false
}
$cameraChannel = @{
    Origin = "http://127.0.0.1:$TrackerPort"
    Poll = '/status'
    NextPoll = [DateTime]::MinValue
    Pending = $null
    Queued = $null
    State = $null
    Error = ''
    ErrorPath = ''
    Completed = ''
    ValidateTracker = $true
}
$script:deviceJob = $null
$script:deviceError = ''
$script:devices = @()
$script:poseServiceProcess = $null
$script:poseServiceStarted = $null
$script:fitSignature = ''
$script:fitValidation = ''
$script:motionSignature = ''
$script:motionValidation = ''
$script:strengthSignature = ''
$script:strengthChanged = $null
$script:syncStrength = $false

function Set-PanelAction($Channel, [string]$Path, $Body) {
    if ($Channel.Queued -or $Channel.Pending.IsAction) { return }
    $Channel.Queued = @{ Path = $Path; Body = $Body }
    $Channel.Error = ''
    $Channel.ErrorPath = ''
    $Channel.Completed = ''
    $script:fitValidation = ''
    $script:motionValidation = ''
    Update-Panel
}

function Get-PanelActionPath($Channel) {
    if ($Channel.Queued) { return $Channel.Queued.Path }
    if ($Channel.Pending.IsAction) { return $Channel.Pending.Path }
    return ''
}

function Receive-PanelSnapshot($Channel) {
    $pending = $Channel.Pending
    $Channel.Pending = $null
    if (!$pending.IsAction) { $Channel.HasPolled = $true }
    $response = $null
    try {
        $response = $pending.Task.GetAwaiter().GetResult()
        $text = $response.Content.ReadAsStringAsync().GetAwaiter().GetResult()
        $state = ConvertFrom-Json $text
        if (!$response.IsSuccessStatusCode) {
            if ($state.error) { throw [string]$state.error }
            throw ('Request failed (HTTP {0}).' -f [int]$response.StatusCode)
        }
        if ($Channel.ValidateTracker -and $state.avatarHash -ne $identity) {
            throw 'The raccoon tracker is unavailable. Open your private OBS launcher.'
        }
        if (!$Channel.ValidateTracker -and (!$state.camera -or !$state.profile)) {
            throw 'The pose service returned an invalid state.'
        }
        $Channel.State = $state
        if ($pending.IsAction) { $Channel.Completed = $pending.Path }
    } catch {
        if ($pending.IsAction) {
            $Channel.Error = $_.Exception.Message
            $Channel.ErrorPath = $pending.Path
        }
        else { $Channel.State = $null }
    } finally {
        if ($response) { $response.Dispose() }
        $pending.Request.Dispose()
    }
}

function Update-PanelChannel($Channel) {
    if ($Channel.Pending) {
        if (!$Channel.Pending.Task.IsCompleted) { return }
        Receive-PanelSnapshot $Channel
    }

    $isAction = $null -ne $Channel.Queued
    $now = [DateTime]::UtcNow
    if (!$isAction -and $now -lt $Channel.NextPoll) { return }
    $request = $null
    try {
        if ($isAction) {
            $action = $Channel.Queued
            $Channel.Queued = $null
            $request = [Net.Http.HttpRequestMessage]::new([Net.Http.HttpMethod]::Post, $Channel.Origin + $action.Path)
            $request.Headers.Add('Origin', $Channel.Origin)
            $json = ConvertTo-Json -InputObject $action.Body -Depth 6 -Compress
            $request.Content = [Net.Http.StringContent]::new($json, [Text.Encoding]::UTF8, 'application/json')
        } else {
            $request = [Net.Http.HttpRequestMessage]::new([Net.Http.HttpMethod]::Get, $Channel.Origin + $Channel.Poll)
        }
        $Channel.Pending = @{ Request = $request; Task = $client.SendAsync($request); IsAction = $isAction; Path = $action.Path }
    } catch {
        if ($request) { $request.Dispose() }
        if ($isAction) {
            $Channel.Error = $_.Exception.Message
            $Channel.ErrorPath = $action.Path
        }
        else { $Channel.State = $null }
    }
    $Channel.NextPoll = $now.AddMilliseconds(380)
}

function Start-PoseService {
    if (!$ownsPoseService) { return }
    try {
        $startInfo = [Diagnostics.ProcessStartInfo]::new()
        $startInfo.FileName = (Get-Command 'node.exe' -CommandType Application | Select-Object -First 1).Source
        $startInfo.Arguments = '"' + $poseService + '" --window-owned'
        $startInfo.WorkingDirectory = $PSScriptRoot
        $startInfo.UseShellExecute = $false
        $startInfo.CreateNoWindow = $true
        $startInfo.RedirectStandardInput = $true
        $script:poseServiceProcess = [Diagnostics.Process]::Start($startInfo)
        $script:poseServiceStarted = [DateTime]::UtcNow
    } catch {
        $poseChannel.Error = 'Reopen Raccoon Studio Face Tracking to retry.'
    }
}

function Stop-WindowTracking {
    if (!$ownsPoseService) { return }
    if ($cameraChannel.Pending.IsAction) {
        try { [void]$cameraChannel.Pending.Task.Wait(1200) } catch {}
    }
    $service = $script:poseServiceProcess
    if ($service) {
        try {
            if (!$service.HasExited) { $service.StandardInput.Close() }
            if ($service.WaitForExit(2000) -and $service.ExitCode -eq 0) { return }
        } catch {
            Write-Warning $_.Exception.Message
        } finally {
            $service.Dispose()
        }
    }
    if ($cameraChannel.State.state -in 'starting', 'ready', 'stopping', 'error') {
        Invoke-RestMethod -Uri ($cameraChannel.Origin + '/camera/stop') -Method Post -TimeoutSec 2 `
            -Headers @{ Origin = $cameraChannel.Origin } -ContentType 'application/json' -Body '{}' | Out-Null
    }
}

function Start-CameraDeviceJob([string]$DeviceId) {
    if ($script:deviceJob) { return }
    $script:deviceError = ''
    $process = $null
    try {
        $settings = [Diagnostics.ProcessStartInfo]::new()
        $settings.FileName = $python
        if ($DeviceId) {
            if ($DeviceId -notmatch '^[a-f0-9]{24}$') { throw 'Select a connected camera first.' }
            $settings.Arguments = '"' + $deviceTool + '" --select ' + $DeviceId
        } else {
            $settings.Arguments = '"' + $deviceTool + '" --list'
        }
        $settings.UseShellExecute = $false
        $settings.CreateNoWindow = $true
        $settings.RedirectStandardOutput = $true
        $settings.RedirectStandardError = $true
        $process = [Diagnostics.Process]::Start($settings)
        $script:deviceJob = @{
            Process = $process
            Output = $process.StandardOutput.ReadToEndAsync()
            Errors = $process.StandardError.ReadToEndAsync()
            DeviceId = $DeviceId
        }
    } catch {
        if ($process) { $process.Dispose() }
        $script:deviceError = 'Cannot read the camera list. Select Refresh to try again.'
    }
}

function Receive-CameraDeviceJob {
    $job = $script:deviceJob
    if (!$job -or !$job.Process.HasExited -or !$job.Output.IsCompleted -or !$job.Errors.IsCompleted) { return }
    $script:deviceJob = $null
    try {
        $listing = ConvertFrom-Json ($job.Output.GetAwaiter().GetResult())
        if ($job.Process.ExitCode -ne 0) { throw 'Cannot list connected cameras. Select Refresh to try again.' }
        if ($job.DeviceId) {
            if ($listing.selected.id -ne $job.DeviceId) { throw 'That camera is unavailable. Select Refresh to update the list.' }
            $cameraChannel.Error = ''
            $cameraChannel.Queued = @{ Path = '/camera/start'; Body = @{} }
            return
        }

        $cameraBox.BeginUpdate()
        try {
            $cameraBox.Items.Clear()
            $script:devices = @($listing.cameras | Where-Object { $_ })
            foreach ($device in $script:devices) {
                $index = $cameraBox.Items.Add([string]$device.name)
                if ($listing.selected.id -eq $device.id) { $cameraBox.SelectedIndex = $index }
            }
        } finally {
            $cameraBox.EndUpdate()
        }
        if (!$script:devices.Count) { $script:deviceError = 'No cameras found. Connect a camera and select Refresh.' }
    } catch {
        $script:deviceError = [string]$_.Exception.Message
    } finally {
        $job.Process.Dispose()
    }
}

function Get-SelectedPose {
    return $poseKeys[$poseBox.SelectedIndex]
}

function Show-PoseReference {
    $key = Get-SelectedPose
    $pose = $poses[$key]
    $poseGuide.Text = $pose.Guide
    $photo.AccessibleName = $pose.Name + ' reference'
    if (!$referenceImages.ContainsKey($key) -and !$referenceErrors.ContainsKey($key)) {
        $source = $null
        try {
            $source = [Drawing.Bitmap]::new((Join-Path $referenceRoot $pose.Reference))
            if ($key -eq 'Tongue') {
                # Display the front view from this two-view reference.
                $front = [Drawing.Rectangle]::new(0, 0, [int]($source.Width / 2), $source.Height)
                $referenceImages[$key] = $source.Clone($front, $source.PixelFormat)
            } else {
                $referenceImages[$key] = [Drawing.Bitmap]::new($source)
            }
        } catch {
            $referenceErrors[$key] = 'Reference image unavailable.'
        } finally {
            if ($source) { $source.Dispose() }
        }
    }
    $photo.Image = $referenceImages[$key]
    $referenceError.Text = $referenceErrors[$key]
    $referenceError.Visible = $referenceErrors.ContainsKey($key)
    $referenceError.BringToFront()
}

function Get-WebcamGuide($State) {
    if ($State.state -in 'off', 'error') { return 'Choose a camera, then select Start webcam.' }
    if ($State.state -eq 'starting') { return 'Look straight into the camera and hold still.' }
    if ($State.state -eq 'stopping') { return '' }
    if ($State.state -ne 'ready') { return [string]$State.message }
    if (!$State.face -or !$State.calibrated -or $State.frames.stalled) {
        return 'Face the camera and hold still for a moment.'
    }
    if ($State.forwardTarget -eq 'desk-tablet') {
        return 'Look into the Logitech for the tablet. Turn right for the TV or left for the mic.'
    }
    return 'Face the camera and select Recenter to face the mic. Turn right to face the TV.'
}

function Get-WebcamMotion($State) {
    if ($State.state -ne 'ready' -or !$State.face -or !$State.calibrated -or $State.frames.stalled) { return '' }
    $angle = $State.pose.ParamAngleX
    $direction = if ($State.forwardTarget -eq 'desk-tablet') {
        if ($angle -le -43) { 'Mic' }
        elseif ($angle -ge 59) { 'TV' }
        elseif ([Math]::Abs($angle) -gt 14) { 'Turning' }
        else { 'Tablet' }
    } else {
        if ($angle -ge 38) { 'TV' }
        elseif ($angle -ge 7) { 'Turning' }
        elseif ($angle -lt -10) { 'Left' }
        else { 'Mic' }
    }
    return 'Pose {0}   |   Mouth open {1}%' -f $direction, [Math]::Round(100 * $State.pose.ParamMouthOpenY)
}

function Update-CameraControls {
    $state = $cameraChannel.State
    $apiBusy = $cameraChannel.Queued -or $cameraChannel.Pending.IsAction
    $busy = $apiBusy -or $script:deviceJob
    $idle = $state.state -in 'off', 'error'
    $cameraBox.Enabled = $idle -and !$busy
    $refresh.Enabled = !$busy
    $start.Enabled = $idle -and $state.cameraPicker -and $cameraBox.SelectedIndex -ge 0 -and !$busy -and
        (!$ownsPoseService -or ($poseChannel.State -and $script:poseServiceProcess -and !$script:poseServiceProcess.HasExited))
    $stop.Enabled = $state.state -in 'starting', 'ready', 'error' -and !$apiBusy -and !$script:deviceJob.DeviceId
    $recenter.Enabled = $state.state -eq 'ready' -and $state.face -and !$busy -and !$poseChannel.State.recording -and
        (Get-PanelActionPath $poseChannel) -notlike '/take/*'
    $cameraHeading.Text = if (!$state) {
        'Private tracker unavailable'
    } else {
        switch ($state.state) {
            'off' { 'Webcam off' }
            'starting' { 'Starting webcam' }
            'stopping' { 'Stopping webcam' }
            'ready' {
                if ($state.face -and $state.calibrated -and !$state.frames.stalled) { 'Webcam tracking' }
                else { 'Finding your face' }
            }
            default { 'Camera unavailable' }
        }
    }
    $cameraGuide.ForeColor = if ($cameraChannel.Error -or $script:deviceError -or $state.state -eq 'error') {
        $warning
    } else { $muted }
    $cameraGuide.Text = if ($cameraChannel.Error) { $cameraChannel.Error }
        elseif ($script:deviceError) { $script:deviceError }
        elseif ($script:deviceJob) {
            if ($script:deviceJob.DeviceId) { 'Selecting camera...' } else { 'Finding connected cameras...' }
        } elseif (!$state) { 'Open the private seated studio to connect the tracker.' }
        elseif ($state.state -eq 'error' -and $state.message) { $state.message }
        else { Get-WebcamGuide $state }
    $cameraMotion.Text = Get-WebcamMotion $state
}

function Format-FitValue($Value) {
    if ($null -eq $Value) { return '' }
    return ([double]$Value * 100).ToString('0.0', [Globalization.CultureInfo]::InvariantCulture)
}

function Read-EditedPercent($Text, [double]$Saved, [double]$Min, [double]$Max, [string]$Label) {
    $inputText = ([string]$Text).Trim().TrimEnd('%')
    if ($inputText -eq (Format-FitValue $Saved)) { return $Saved }
    $value = [double]0
    if (![double]::TryParse($inputText, [Globalization.NumberStyles]::Float,
            [Globalization.CultureInfo]::InvariantCulture, [ref]$value) -or
        [double]::IsNaN($value) -or $value -lt $Min -or $value -gt $Max) {
        throw ('Enter {0} from {1}% to {2}%.' -f $Label, $Min, $Max)
    }
    return $value / 100
}

function Update-FitReadout($State, $Fit, $Key, [bool]$CanEdit, [string]$Action) {
    $liveCues = if ($State.currentCues) { $State.currentCues.PSObject.Properties[$Key].Value }
    $cues = if ($Fit.cues) { $Fit.cues }
        elseif ($liveCues) { $liveCues | ForEach-Object { [PSCustomObject]@{ id = $_.id; label = $_.label } } }
    $fitLabel.Text = if ($Fit) { "Cue values (%)   |   Saved fit from {0} samples.`nEdit Trigger and Full." -f $Fit.samples }
        else { 'Cue values (%)   |   Complete a take to set thresholds.' }
    $signature = $Key + '|' + (ConvertTo-Json -InputObject $cues -Depth 3 -Compress)
    if ($script:fitSignature -ne $signature) {
        $script:fitSignature = $signature
        $fitRows.SuspendLayout()
        try {
            $fitRows.Rows.Clear()
            foreach ($cue in $cues) {
                $row = $fitRows.Rows[$fitRows.Rows.Add()]
                $row.Tag = $cue
                $row.Cells['cue'].Value = $cue.label
                $row.Cells['cue'].ToolTipText = $cue.label
                $row.Cells['neutral'].Value = Format-FitValue $cue.neutral
                $row.Cells['start'].Value = Format-FitValue $cue.start
                $row.Cells['full'].Value = Format-FitValue $cue.full
                if ($null -ne $cue.restHigh) {
                    $row.Cells['start'].ToolTipText = 'Neutral floor {0}%.' -f (Format-FitValue $cue.restHigh)
                }
                if ($null -ne $cue.max) {
                    $row.Cells['full'].ToolTipText = 'Reachable limit {0}%.' -f (Format-FitValue $cue.max)
                }
            }
        } finally {
            $fitRows.ResumeLayout()
        }
    }
    $live = @{}
    foreach ($cue in $liveCues) { $live[$cue.id] = Format-FitValue $cue.value }
    foreach ($row in $fitRows.Rows) {
        $cell = $row.Cells['live']
        $value = $live[$row.Tag.id]
        if ($cell.Value -ne $value) { $cell.Value = $value }
    }
    $readOnly = !$Fit -or !$CanEdit
    if ($fitRows.ReadOnly -ne $readOnly) { $fitRows.ReadOnly = $readOnly }
    $applyFit.Enabled = !$readOnly
    $undoFit.Enabled = $CanEdit -and $State.canUndo -and $State.canUndo.PSObject.Properties[$Key].Value
    $fitStatus.ForeColor = if ($script:fitValidation -or $poseChannel.ErrorPath -like '/fit/*') { $warning } else { $accent }
    $fitStatus.Text = if ($script:fitValidation) { $script:fitValidation }
        elseif ($poseChannel.ErrorPath -like '/fit/*') { $poseChannel.Error }
        elseif ($Action -like '/fit/*') { 'Applying fit changes...' }
        elseif ($poseChannel.Completed -eq '/fit/tune') { 'Cue edits saved.' }
        elseif ($poseChannel.Completed -eq '/fit/undo') { 'Last fit change undone.' }
        else { '' }
}

function Save-CueEdits {
    try {
        [void]$fitRows.EndEdit()
        $edits = @()
        $changed = $false
        foreach ($row in $fitRows.Rows) {
            $cue = $row.Tag
            $startValue = Read-EditedPercent $row.Cells['start'].Value $cue.start 0 300 ('{0} trigger' -f $cue.label)
            $fullValue = Read-EditedPercent $row.Cells['full'].Value $cue.full 0 300 ('{0} full' -f $cue.label)
            if ($startValue -ne $cue.start -or $fullValue -ne $cue.full) {
                if ($startValue -lt [Math]::Max(0, [double]$cue.restHigh)) {
                    throw ('Raise {0} trigger to {1}% or higher.' -f $cue.label, ([Math]::Ceiling(1000 * $cue.restHigh) / 10))
                }
                if ($fullValue - $startValue -lt 0.009999999) {
                    throw ('Set {0} full at least 1 point above its trigger.' -f $cue.label)
                }
                if ($null -ne $cue.max -and $fullValue -gt $cue.max + 0.000001) {
                    throw ('Set {0} full to {1}% or lower.' -f $cue.label, ([Math]::Floor(1000 * $cue.max) / 10))
                }
                $changed = $true
            }
            $edits += @{ id = $cue.id; start = $startValue; full = $fullValue }
        }
        if (!$changed) { throw 'No cue edits to save.' }
        Set-PanelAction $poseChannel '/fit/tune' @{ pose = Get-SelectedPose; cues = $edits }
    } catch {
        $script:fitValidation = $_.Exception.Message
        Update-Panel
    }
}

function Update-MotionControls($State, [bool]$CanEdit, [string]$Action) {
    $motionAvailable = $State.motion -and $State.motionRanges
    if ($motionAvailable) {
        $signature = ConvertTo-Json -InputObject @($State.motion, $State.motionRanges) -Depth 3 -Compress
        if ($script:motionSignature -ne $signature) {
            $script:motionSignature = $signature
            $motionRows.SuspendLayout()
            try {
                $motionRows.Rows.Clear()
                foreach ($key in $motionNames.Keys) {
                    $range = $State.motionRanges.$key
                    $row = $motionRows.Rows[$motionRows.Rows.Add()]
                    $row.Tag = @{ Key = $key; Range = $range; Gain = $State.motion.$key }
                    $row.Cells['cue'].Value = $motionNames[$key]
                    $row.Cells['start'].Value = Format-FitValue $range.start
                    $row.Cells['full'].Value = Format-FitValue $range.full
                    $row.Cells['gain'].Value = Format-FitValue $State.motion.$key
                    $row.Cells['speed'].Value = Format-FitValue $range.speed
                }
            } finally {
                $motionRows.ResumeLayout()
            }
        }
    }
    foreach ($row in $motionRows.Rows) {
        $key = $row.Tag.Key
        $current = $State.motionInput.$key
        $displayValue = if ($null -ne $current) { Format-FitValue ([Math]::Abs($current)) } else { '' }
        if ($row.Cells['live'].Value -ne $displayValue) {
            $row.Cells['live'].Value = $displayValue
        }
    }
    $readOnly = !$motionAvailable -or !$CanEdit
    if ($motionRows.ReadOnly -ne $readOnly) { $motionRows.ReadOnly = $readOnly }
    $applyMotion.Enabled = !$readOnly
    $defaultMotion.Enabled = !$readOnly
    $motionStatus.ForeColor = if ($script:motionValidation -or $poseChannel.ErrorPath -eq '/motion') { $warning } else { $accent }
    $motionStatus.Text = if ($script:motionValidation) { $script:motionValidation }
        elseif ($poseChannel.ErrorPath -eq '/motion') { $poseChannel.Error }
        elseif ($Action -eq '/motion') { 'Applying motion settings...' }
        elseif ($poseChannel.Completed -eq '/motion') { 'Motion settings saved.' }
        else { '' }
}

function Save-MotionSettings {
    try {
        [void]$motionRows.EndEdit()
        $settings = @{ ranges = @{} }
        foreach ($row in $motionRows.Rows) {
            $key = $row.Tag.Key
            $label = $motionNames[$key]
            $range = $row.Tag.Range
            $startValue = Read-EditedPercent $row.Cells['start'].Value $range.start 0 100 "$label start"
            $fullValue = Read-EditedPercent $row.Cells['full'].Value $range.full 0 100 "$label full"
            if ($fullValue - $startValue -lt 0.009999) { throw ('Set {0} full at least 1 point above its start.' -f $label) }
            $settings[$key] = Read-EditedPercent $row.Cells['gain'].Value $row.Tag.Gain 0 200 "$label strength"
            $settings.ranges[$key] = @{
                start = $startValue
                full = $fullValue
                speed = Read-EditedPercent $row.Cells['speed'].Value $range.speed 25 250 "$label speed"
            }
        }
        Set-PanelAction $poseChannel '/motion' $settings
    } catch {
        $script:motionValidation = $_.Exception.Message
        Update-Panel
    }
}

function Sync-PreviewStrength($State, [string]$Action) {
    if (!$State.preview -or $null -eq $State.previewStrength) {
        $script:strengthSignature = ''
        return
    }
    $newValue = [int][Math]::Round(100 * $State.previewStrength)
    $signature = '{0}|{1}' -f $State.preview, $newValue
    if ($script:strengthSignature -eq $signature -or $script:strengthChanged -or $Action -eq '/preview') { return }
    $script:strengthSignature = $signature
    $script:syncStrength = $true
    try { $strength.Value = $newValue }
    finally { $script:syncStrength = $false }
}

function Send-DebouncedStrength {
    if (!$script:strengthChanged -or [DateTime]::UtcNow -lt $script:strengthChanged -or
        (Get-PanelActionPath $poseChannel)) { return }
    $script:strengthChanged = $null
    $state = $poseChannel.State
    $value = [double]$strength.Value / 100
    if ($state.preview -and !$state.recording -and $state.previewStrength -ne $value) {
        Set-PanelAction $poseChannel '/preview' @{ pose = $state.preview; strength = $value }
    }
}

function Update-TakeControls($State, [string]$Key, [string]$Action, [bool]$CameraBusy, [bool]$Connecting) {
    $camera = $State.camera
    $recording = $State.recording
    $phase = [string]$recording.phase
    $controls = $State.captureControls
    $requirements = $State.captureRequirements
    $tracking = $camera.state -eq 'ready' -and $camera.face -and $camera.calibrated
    $hasSignal = $Key -ne 'Tongue' -or $camera.tongueAvailable
    $fitReady = $tracking -and $camera.fitReady
    $busy = [bool]$Action
    $canStart = !$busy -and !$CameraBusy -and $fitReady -and $hasSignal
    $poseName = $poses[$Key].Name

    $startNeutral.Enabled = $canStart -and $controls.startNeutral -and (!$recording -or $recording.pose -eq $Key)
    $stopNeutral.Enabled = !$busy -and $controls.stopNeutral -and $phase -eq 'neutral'
    $startActive.Enabled = $canStart -and $controls.startPose -and $phase -eq 'awaitPose'
    $stopActive.Enabled = !$busy -and $controls.stopPose -and $phase -eq 'pose'
    $cancelTake.Enabled = !$busy -and $controls.cancel -and $recording
    $startNeutral.BackColor = if (!$startNeutral.Enabled) { $disabledButtonColor }
        elseif ($phase -eq 'awaitPose') { $buttonColor } else { $accentFill }
    foreach ($button in @($stopNeutral, $startActive, $stopActive)) {
        $button.BackColor = if ($button.Enabled) { $accentFill } else { $disabledButtonColor }
    }

    $takeCue.ForeColor = if ($recording -or $Action -like '/take/*') { $accent } else { [Drawing.Color]::White }
    $takeStatus.Text = ''
    if ($Action -like '/take/*') {
        switch ($Action) {
            '/take/start' {
                $takeCue.Text = 'Hold neutral'
                $takeStatus.Text = 'Relax your face. Starting neutral capture...'
            }
            '/take/neutral/stop' { $takeCue.Text = 'Checking neutral samples' }
            '/take/active/start' {
                $takeCue.Text = 'Hold ' + $poseName
                $takeStatus.Text = 'Match the reference. Starting active capture...'
            }
            '/take/stop' { $takeCue.Text = 'Fitting pose' }
            '/take/cancel' { $takeCue.Text = 'Canceling take' }
        }
    } elseif ($phase -eq 'neutral') {
        $takeCue.Text = 'Hold neutral'
        $takeStatus.Text = if (!$fitReady) { 'Face the camera to resume collecting samples.' }
            elseif (!$hasSignal) { 'Wait for tongue tracking to resume.' }
            else { 'Keep your face relaxed. Select Stop neutral when finished.' }
    } elseif ($phase -eq 'awaitPose') {
        $takeCue.Text = 'Neutral ready'
        $takeStatus.Text = if (!$fitReady) { 'Face the camera before starting the active pose.' }
            elseif (!$hasSignal) { 'Wait for tongue tracking before starting the active pose.' }
            elseif ($Key -eq 'Tongue') { 'Stick your tongue out past your lower lip. Check Tongue visibility, then select Start active pose.' }
            else { 'Match the reference, then select Start active pose.' }
    } elseif ($phase -eq 'pose') {
        $takeCue.Text = 'Hold ' + $poseName
        $takeStatus.Text = if (!$fitReady) { 'Face the camera to resume collecting samples.' }
            elseif (!$hasSignal) { 'Wait for tongue tracking to resume.' }
            else { 'Hold the pose. Select Stop active pose & fit when finished.' }
    } elseif (!$State -and $Connecting) {
        $takeCue.Text = 'Connecting to pose service'
    } elseif (!$State -or !$controls) {
        $takeCue.Text = 'Capture controls unavailable'
        $takeStatus.Text = 'Reopen Raccoon Studio Face Tracking to retry.'
    } elseif (!$tracking) {
        $takeCue.Text = 'Waiting for webcam'
        $takeStatus.Text = 'Start the webcam. Face the camera until tracking starts.'
    } elseif (!$fitReady) {
        $takeCue.Text = 'Face the camera'
        $takeStatus.Text = 'Look straight into the camera and hold still.'
    } elseif (!$hasSignal) {
        $takeCue.Text = 'Tongue tracking unavailable'
        $takeStatus.Text = 'Keep your face centered or restart the webcam.'
    } else {
        $takeCue.Text = 'Ready for neutral'
        $takeStatus.Text = if ($Key -eq 'Tongue') {
            'Keep your face relaxed and tongue inside your mouth. Select Start neutral when ready.'
        } else { 'Relax your face and look into the camera. Select Start neutral when ready.' }
    }

    $progress = @()
    switch ($phase) {
        'neutral' {
            $progress += 'Neutral samples {0}' -f $recording.neutralCount
            if ($requirements.neutral) { $progress += 'Minimum {0}' -f $requirements.neutral }
        }
        'awaitPose' { $progress += 'Neutral samples saved {0}' -f $recording.neutralCount }
        'pose' {
            $progress += 'Active samples {0}' -f $recording.count
            if ($requirements.pose) { $progress += 'Minimum {0}' -f $requirements.pose }
        }
    }
    if ($Key -eq 'Tongue' -and $State) {
        $visibility = ($State.currentCues.Tongue | Select-Object -First 1).value
        $progress += if ($null -ne $visibility) { 'Tongue visibility {0}%' -f (Format-FitValue $visibility) }
            else { 'Tongue visibility unavailable' }
    }
    $takeProgress.Text = $progress -join '   |   '

    $result = $State.result
    $showResult = $result.pose -eq $Key -and (!$recording -or $phase -eq 'awaitPose')
    $takeError = $poseChannel.ErrorPath -like '/take/*' -or ($poseChannel.Error -and !$poseChannel.ErrorPath)
    $takeResult.ForeColor = if ($takeError -or ($showResult -and !$result.ok)) { $warning }
        elseif ($showResult) { $accent }
        else { $muted }
    $takeResult.Text = if ($takeError) { $poseChannel.Error }
        elseif ($Action -like '/take/*') { '' }
        elseif ($showResult) {
            if ($result.message) { $result.message } else { $result.summary }
        } elseif ($poseChannel.Completed -eq '/take/cancel') { 'Take canceled.' }
        elseif ($State -and !$recording) { 'Takes collect numeric tracking samples on this computer.' }
        else { '' }
}

function Update-PoseControls {
    $key = Get-SelectedPose
    $state = $poseChannel.State
    $recording = $state.recording
    if ($recording -and $key -ne $recording.pose -and $poses.Contains($recording.pose)) {
        $poseBox.SelectedIndex = [Array]::IndexOf($poseKeys, $recording.pose)
        return
    }
    $camera = $state.camera
    $action = Get-PanelActionPath $poseChannel
    $busy = [bool]$action
    $cameraBusy = $cameraChannel.Queued -or $cameraChannel.Pending.IsAction -or $script:deviceJob.DeviceId
    $oldOverride = $cameraChannel.State.expression -and $cameraChannel.State.expression -ne 'auto'
    $connecting = !$poseChannel.HasPolled -or ($script:poseServiceStarted -and
        ([DateTime]::UtcNow - $script:poseServiceStarted).TotalSeconds -lt 3)
    $poseBox.Enabled = !$recording -and !$busy
    $previewButton.Enabled = $state -and !$recording -and !$busy -and $state.preview -ne $key
    $followButton.Enabled = ($state.preview -or $oldOverride) -and !$recording -and !$busy -and (!$oldOverride -or !$cameraBusy)
    $strength.Enabled = $state -and !$recording -and !$busy
    Sync-PreviewStrength $state $action
    $previewStatus.ForeColor = if ($poseChannel.ErrorPath -eq '/preview') { $warning } else { $accent }
    $previewStatus.Text = if ($poseChannel.ErrorPath -eq '/preview') { $poseChannel.Error }
        elseif ($action -eq '/preview') { 'Updating preview...' }
        elseif ($state.preview) { 'Previewing ' + $poses[$state.preview].Name }
        elseif ($oldOverride) { 'Preview override active' }
        elseif (!$state) { '' }
        elseif ($camera.state -in 'ready','starting') { 'Following webcam' }
        else { 'Webcam off' }

    Update-TakeControls $state $key $action $cameraBusy $connecting
    $fit = if ($state.profile) { $state.profile.PSObject.Properties[$key].Value }
    $canEdit = $state -and !$recording -and !$busy
    Update-FitReadout $state $fit $key $canEdit $action
    Update-MotionControls $state $canEdit $action
}

function Update-Panel {
    Update-CameraControls
    Update-PoseControls
}

function Update-PanelState {
    Receive-CameraDeviceJob
    Update-PanelChannel $cameraChannel
    Update-PanelChannel $poseChannel
    if ($ownsPoseService -and $script:poseServiceProcess -and $script:poseServiceProcess.HasExited -and
        $cameraChannel.State.state -in 'starting','ready' -and !(Get-PanelActionPath $cameraChannel)) {
        Set-PanelAction $cameraChannel '/camera/stop' @{}
    }
    Send-DebouncedStrength
    Update-Panel
}

$poseBox.Add_SelectedIndexChanged({
    if ($poseBox.SelectedIndex -ge 0) {
        $poseChannel.Error = ''
        $poseChannel.ErrorPath = ''
        $poseChannel.Completed = ''
        $script:fitValidation = ''
        Show-PoseReference
        Update-PoseControls
    }
})
$previewButton.Add_Click({
    $script:strengthChanged = $null
    Set-PanelAction $poseChannel '/preview' @{ pose = Get-SelectedPose; strength = [double]$strength.Value / 100 }
})
$strength.Add_ValueChanged({
    $strengthLabel.Text = 'Preview strength {0}%' -f $strength.Value
    if (!$script:syncStrength -and $poseChannel.State.preview) {
        $script:strengthChanged = [DateTime]::UtcNow.AddMilliseconds(300)
    }
})
$followButton.Add_Click({
    $script:strengthChanged = $null
    if ($cameraChannel.State.expression -and $cameraChannel.State.expression -ne 'auto') {
        Set-PanelAction $cameraChannel '/expression' @{expression = 'auto'}
    }
    if ($poseChannel.State.preview) { Set-PanelAction $poseChannel '/preview' @{pose = $null} }
})
$startNeutral.Add_Click({ Set-PanelAction $poseChannel '/take/start' @{pose = Get-SelectedPose} })
$stopNeutral.Add_Click({ Set-PanelAction $poseChannel '/take/neutral/stop' @{} })
$startActive.Add_Click({ Set-PanelAction $poseChannel '/take/active/start' @{} })
$stopActive.Add_Click({ Set-PanelAction $poseChannel '/take/stop' @{} })
$cancelTake.Add_Click({ Set-PanelAction $poseChannel '/take/cancel' @{} })
$applyFit.Add_Click({ Save-CueEdits })
$undoFit.Add_Click({ Set-PanelAction $poseChannel '/fit/undo' @{ pose = Get-SelectedPose } })
$applyMotion.Add_Click({ Save-MotionSettings })
$defaultMotion.Add_Click({
    $script:motionSignature = ''
    Set-PanelAction $poseChannel '/motion' @{ reset = $true }
})
$refresh.Add_Click({ Start-CameraDeviceJob; Update-Panel })
$cameraBox.Add_SelectedIndexChanged({ Update-CameraControls })
$start.Add_Click({
    if ($cameraBox.SelectedIndex -ge 0) {
        $cameraChannel.Error = ''
        Start-CameraDeviceJob $script:devices[$cameraBox.SelectedIndex].id
        Update-Panel
    }
})
$stop.Add_Click({ Set-PanelAction $cameraChannel '/camera/stop' @{} })
$recenter.Add_Click({ Set-PanelAction $cameraChannel '/camera/calibrate' @{} })

$timer = New-Object Windows.Forms.Timer
$timer.Interval = 100
$timer.Add_Tick({ Update-PanelState })

$windowLock = $null
if ($ownsPoseService) {
    $created = $false
    $windowLock = [Threading.Mutex]::new($true, 'Local\Raccoon Studio Face Tracking', [ref]$created)
    if (!$created) {
        $windowLock.Dispose()
        return
    }
}
try {
    $poseBox.SelectedIndex = 0
    Start-PoseService
    Start-CameraDeviceJob
    Update-PanelState
    if ($Check) {
        $deadline = [DateTime]::UtcNow.AddSeconds(7)
        do {
            Start-Sleep -Milliseconds 80
            Update-PanelState
        } while ([DateTime]::UtcNow -lt $deadline -and
            (!$cameraChannel.State -or !$poseChannel.State -or $script:deviceJob))
        for ($i = 0; $i -lt $poseKeys.Count; $i++) {
            $poseBox.SelectedIndex = $i
            if (!$photo.Image) { throw ('Missing image for {0}' -f $poseBox.SelectedItem) }
            Write-Output ('{0} reference {1}x{2}' -f $poseBox.SelectedItem, $photo.Image.Width, $photo.Image.Height)
        }
        Write-Output $cameraHeading.Text
        Write-Output $cameraBox.SelectedItem
        Write-Output $cameraGuide.Text
        Write-Output $previewStatus.Text
        Write-Output $takeCue.Text
        Write-Output ('Start webcam enabled {0}. Stop webcam enabled {1}.' -f $start.Enabled, $stop.Enabled)
        Write-Output ('Start neutral enabled {0}. Stop neutral enabled {1}.' -f $startNeutral.Enabled, $stopNeutral.Enabled)
        Write-Output ('Start active pose enabled {0}. Stop active pose & fit enabled {1}.' -f $startActive.Enabled, $stopActive.Enabled)
        Write-Output ('Cancel take enabled {0}.' -f $cancelTake.Enabled)
    } else {
        $timer.Start()
        [void]$form.ShowDialog()
    }
} finally {
    $timer.Stop()
    try { Stop-WindowTracking } catch { Write-Warning $_.Exception.Message }
    $timer.Dispose()
    $form.Dispose()
    $client.Dispose()
    if ($script:deviceJob) { $script:deviceJob.Process.Dispose() }
    foreach ($img in $referenceImages.Values) { $img.Dispose() }
    if ($windowLock) {
        $windowLock.ReleaseMutex()
        $windowLock.Dispose()
    }
}
