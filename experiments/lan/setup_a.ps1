# Thiết lập máy A cho hai máy qua dây LAN. Chạy trong PowerShell QUYỀN ADMIN:
#   powershell -ExecutionPolicy Bypass -File experiments\lan\setup_a.ps1 [-StaticIp 192.168.50.1] [-Adapter Ethernet]
# Làm:
#   1. (tuỳ chọn) đặt IP tĩnh cho cổng dây, KHÔNG gateway (Internet vẫn qua Wi-Fi);
#   2. mạng của cổng dây và Wi-Fi để Private; mở tường lửa chia sẻ file + ping;
#   3. tạo tài khoản local `teamb` (máy B đăng nhập share bằng tài khoản này);
#   4. chia sẻ results\live thành \\<IP>\live, cấp quyền ghi cho teamb ở cả share lẫn NTFS.
# Gỡ sau khi thi: Remove-SmbShare live -Force; Remove-LocalUser teamb
param(
    [string]$StaticIp = "",
    [string]$Adapter = "Ethernet",
    [string]$User = "teamb"
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$live = Join-Path $root "results\live"

if ($StaticIp) {
    Write-Host "== Đặt IP tĩnh $StaticIp/24 cho cổng '$Adapter' (không gateway)"
    # netsh: tắt DHCP IPv4 và đặt IP tĩnh trong một lệnh, chạy được cả khi chưa cắm dây
    # (New-NetIPAddress báo "Inconsistent parameters ... Dhcp Enabled" khi DHCP IPv4 còn bật)
    netsh interface ipv4 set address name="$Adapter" static $StaticIp 255.255.255.0
    if ($LASTEXITCODE -ne 0) { throw "netsh không đặt được IP cho cổng '$Adapter' (xem tên cổng bằng Get-NetAdapter)" }
}

Write-Host "== Mạng Private + mở tường lửa chia sẻ file/ping"
Get-NetConnectionProfile | Set-NetConnectionProfile -NetworkCategory Private
Enable-NetFirewallRule -Group "@FirewallAPI.dll,-28502"

Write-Host "== Tài khoản local '$User' cho máy B"
if (-not (Get-LocalUser -Name $User -ErrorAction SilentlyContinue)) {
    $pw = Read-Host -AsSecureString "Đặt mật khẩu cho $User (nhớ để nhập ở máy B)"
    New-LocalUser -Name $User -Password $pw -PasswordNeverExpires -AccountNeverExpires | Out-Null
} else {
    Write-Host "   đã có"
}

Write-Host "== Chia sẻ $live thành \\$env:COMPUTERNAME\live"
New-Item -ItemType Directory -Force $live | Out-Null
if (Get-SmbShare -Name live -ErrorAction SilentlyContinue) { Remove-SmbShare -Name live -Force }
New-SmbShare -Name live -Path $live -ChangeAccess "$env:COMPUTERNAME\$User" -FullAccess "$env:USERDOMAIN\$env:USERNAME" | Out-Null
# quyền NTFS: thiếu bước này thì share cho phép nhưng ghi file vẫn bị Access denied
icacls $live /grant "${env:COMPUTERNAME}\${User}:(OI)(CI)M" | Out-Null

Write-Host ""
Write-Host "== XONG. Địa chỉ IPv4 của máy A:"
Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' } |
    Select-Object InterfaceAlias, IPAddress | Format-Table -AutoSize
Write-Host "Trên máy B (Windows):  net use \\<IP máy A>\live /user:$env:COMPUTERNAME\$User"
Write-Host "Trên máy B (Linux):    sudo mount -t cifs //<IP máy A>/live /mnt/live -o username=$User,domain=$env:COMPUTERNAME,uid=`$(id -u),gid=`$(id -g),vers=3.0"
Write-Host "   (thiếu domain=$env:COMPUTERNAME thì Linux báo mount error(13): Permission denied)"
