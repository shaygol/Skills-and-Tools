---
name: lan-device-identifier
description: Discover and identify the devices on the user's own local network (LAN) from a Windows/PowerShell machine - list connected IPs, resolve MAC vendors, hostnames and likely device types, and flag risky open services. Use this skill whenever the user asks who or what is connected to their Wi-Fi/LAN/router, "what IPs are on my network", "what is this device / MAC / IP", wants to find an unknown or suspicious device, or wants to investigate a device deeper, even if they never say "scan" or "LAN".
---

# LAN device identifier (Windows / PowerShell)

Goal: turn "which IPs are on my network?" into a table of named, explained devices, using the lightest-touch method that answers the question and escalating only for devices that are still unknown.

## Ground rules

These exist because the scan touches devices the user may not fully own, and because identifiers leaving the network are a privacy cost.

- **Own network only.** If the subnet is clearly not the user's (workplace, hotel, a network they don't administer), stop and ask before scanning.
- **Read-only and quiet.** No logins, default-password attempts, exploits or traffic capture. Use slow timing and short timeouts so cheap IoT devices and the router are not disturbed. "Quiet" means low-impact, not evasion: do not spoof MACs or hide the scan.
- **Keep identifiers on the machine by default.** Look up MAC vendors in a local database (nmap's `nmap-mac-prefixes`), not an online API. Only if a prefix is missing locally and the user wants it resolved, ask first, saying exactly what would be sent (only the 3-byte prefix such as `D8-3A-DD`, never full MACs, IPs or hostnames) and to which service, and wait for a yes. Never put the user's name, email, hostnames or full MACs in any outside request.
- **Escalate gradually.** Do passive steps for everyone, active port scans only for devices that remain unidentified.

## Workflow

Use the PowerShell tool. Run independent commands in parallel.

### 1. Run `ipconfig` first and verify what is actually connected
Start with plain `ipconfig` (it is the ground truth for this PC). Read it to confirm which adapters are really up (a Wi-Fi adapter can show "Media disconnected"), this PC's IPv4 address, subnet mask (gives the range to sweep, not always a /24), and the default gateway (the router, used later for DNS lookups). Do not assume the subnet or gateway from earlier in the conversation; networks and connections change. Then confirm adapter MACs:
```powershell
ipconfig
Get-NetIPAddress -AddressFamily IPv4 | Where-Object IPAddress -like '192.168.*' | Select IPAddress, InterfaceAlias
Get-NetAdapter | Where Status -eq Up | Select Name, InterfaceDescription, MacAddress
```
Adjust the filter for `10.*` / `172.16-31.*` networks. Ignore virtual adapters (WSL/Hyper-V `172.x`, VPNs); mention them so the user is not confused. Record this PC's own IPs and MACs so it can be labeled "this PC" later (the same PC can appear twice, e.g. Ethernet and Wi-Fi).

#### 1b. Check what this PC itself exposes to the LAN
The PC running the scan is part of the network, and it is the one machine you can inspect without probing. List what is listening on all interfaces and check for remote-access services, because those are what the other devices (and anyone on the Wi-Fi) can reach:
```powershell
Get-NetTCPConnection -State Listen | Where-Object { $_.LocalAddress -in '0.0.0.0','::' } |
  Sort-Object LocalPort | Select LocalPort, @{n='Process';e={(Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue).ProcessName}} -Unique | Format-Table -AutoSize
Get-Service sshd, TermService, RemoteRegistry, TlntSvr -ErrorAction SilentlyContinue | Select Name, Status, StartType
```
Report anything unexpected (SSH on 22, RDP on 3389, SMB on 445 is normal on Windows, Telnet). Report only; do not change services on your own. If the user asks to disable one, a plain `Stop-Service`/`Set-Service` fails without admin rights, so relaunch it elevated and tell the user a UAC prompt will appear that they must approve:
```powershell
Start-Process powershell -Verb RunAs -Wait -WindowStyle Hidden -ArgumentList '-NoProfile','-Command','Stop-Service sshd -Force; Set-Service sshd -StartupType Disabled'
Get-Service sshd | Select Name, Status, StartType   # verify it is Stopped / Disabled
```
Give the one-line command to undo it (`Set-Service sshd -StartupType Automatic; Start-Service sshd`). Changes apply to this PC only; other machines on the LAN are the user's to change.

### 2. Enumerate hosts
Read the neighbor table first, then ping-sweep the /24 to populate it. Use async pings with a hard wait cap, because sequential pings or inline DNS lookups hang for minutes.
```powershell
$tasks = 1..254 | ForEach-Object { (New-Object System.Net.NetworkInformation.Ping).SendPingAsync("192.168.1.$_", 1000) }
try { [void][System.Threading.Tasks.Task]::WaitAll([System.Threading.Tasks.Task[]]$tasks, 15000) } catch {}
Start-Sleep 1
Get-NetNeighbor -AddressFamily IPv4 | Where-Object { $_.IPAddress -like '192.168.1.*' -and $_.State -in 'Reachable','Stale','Delay','Probe' } |
  Sort-Object { [version]$_.IPAddress } | Select IPAddress, LinkLayerAddress, State, InterfaceAlias | Format-Table -AutoSize
```
Notes: the ARP cache alone misses quiet devices, so always sweep. `Probe` means Windows is still verifying the entry, so a device may have just left. Devices that block ping or sleep can be missed; say so.

### 3. Identify the vendor from the MAC
- Take the first 3 bytes (OUI). If the second hex digit of the first byte is `2`, `6`, `A` or `E` (e.g. `52-25-37`, `FE-E8-A2`) the MAC is locally administered/randomized, which is typical of phones using private Wi-Fi addresses. There is no vendor to look up; label it "randomized MAC (likely phone/tablet)".
- For the rest, use the local database that ships with nmap (about 46,000 prefixes, no network traffic). Find it next to the nmap binary and match the first 6 hex digits:
  ```powershell
  $f = Join-Path (Split-Path (Get-Command nmap).Source) 'nmap-mac-prefixes'
  $map = @{}
  Get-Content $f | Where-Object { $_ -and $_ -notmatch '^#' } | ForEach-Object { $p = $_ -split '\s+',2; $map[$p[0].ToUpper()] = $p[1] }
  # then per neighbor: $map[(($mac -replace '-','').ToUpper()).Substring(0,6)]
  ```
  If nmap is not installed, say so and offer to install it or to do the online prefix lookup (with permission, per the ground rules). A prefix missing from the file (newer vendors, e.g. Midea `30-52-23` in some versions) is shown as "not in local database"; use the hostname and other steps to fill the gap rather than going online unprompted.
- Vendor is a hint, not an identity. ODM/module makers (Wistron, USI, Marvell, Espressif, Tuya) build many brands; say what category the vendor suggests and treat it as unconfirmed until another step confirms it.

### 4. Get hostnames (usually the most revealing step)
Ask the router's DNS, because it holds DHCP client names. Wrap each lookup in a job with a short timeout, because a plain `GetHostEntry` can hang.
```powershell
foreach ($ip in $ips) {
  $j = Start-Job { param($i) try { (Resolve-DnsName $i -Server 192.168.1.1 -DnsOnly -QuickTimeout -ErrorAction Stop).NameHost } catch { '' } } -ArgumentList $ip
  if (Wait-Job $j -Timeout 3) { $n = Receive-Job $j } else { $n = '(timeout)'; Stop-Job $j }
  Remove-Job $j -Force; "{0,-16} {1}" -f $ip, $n
}
```
Replace `192.168.1.1` with the gateway. Names like `Galaxy-S24`, `Johns-iPhone`, `raspberrypi` identify devices outright. Beware stale names: DHCP may keep an old hostname for a MAC, so two IPs sharing one name usually means one machine with two interfaces or an old lease, not two machines. Cross-check against step 1.

### 5. Passive service discovery (mDNS + SSDP)
Send one mDNS service-enumeration query to `224.0.0.251:5353` and one SSDP `M-SEARCH` to `239.255.255.250:1900` from a `UdpClient`, then listen for about 5 seconds. Bind the client to this PC's LAN IP from step 1 and set the multicast interface to it (`New-Object System.Net.Sockets.UdpClient((New-Object System.Net.IPEndPoint($local,0)))` then `$udp.Client.SetSocketOption('IP','MulticastInterface',$local.GetAddressBytes())`). Without this, Windows can pick a disconnected Wi-Fi or virtual adapter and the send fails with "unreachable host". Print only the `SERVER`, `ST`, `LOCATION` and `USN` lines for SSDP, and dedupe by source IP, because routers answer dozens of times. Useful signals: UPnP gateway = router; `_smb._tcp` = file sharing (Pi, NAS, Windows); `LOCATION` XML files often name the model. Most IoT devices answer nothing here, which is normal.

### 6. Gentle active scan, only for what is still unknown
Check `Get-Command nmap`. If present, scan only the unresolved IPs, slowly:
```powershell
nmap -T2 --top-ports 40 -sV --version-light --max-retries 1 --scan-delay 200ms -Pn <ip1> <ip2>
```
Without nmap, use `Test-NetConnection -Port` on a short list (22, 23, 80, 443, 554, 8008, 8009, 9100, 62078) with a short timeout. Interpretation: 22 SSH (Linux/Pi), 80/443 web UI (fetch the page title/`Server` header and TLS cert subject), 554 camera/RTSP, 8008/8009 Chromecast, 9100 printer, 62078 iPhone. All ports closed or filtered means a locked-down IoT device or a phone; that is itself an answer, so do not keep pushing harder.

### 7. Stop escalating, then report
If a device is still unknown after step 6, suggest non-technical ways to pin it down instead of probing harder: check the router's client list at the gateway IP (hostnames + connection type), power-cycle suspected gadgets and watch which entry disappears, or re-run the sweep periodically to see when it appears.

## Report format

Give a table, one row per device, then short notes:

| IP | Identified as | Evidence |
|---|---|---|

- Put the router first, mark "this PC", and call out the user's own devices by name when hostnames make it obvious.
- Say what is confirmed versus inferred ("probably", "likely") and why.
- Flag risks plainly with a fix: open Telnet (port 23), unexpected web admin pages, default-looking names. Telnet on ISP gear is common but should be turned off if the admin page allows.
- Include a short "this PC" note from step 1b: any remote-access service it exposes, and how to turn it off if the user does not need it.
- List devices that could not be identified and the cheapest next step.
- Mention limits: sleeping/ping-blocking devices may be missing, and virtual adapters were excluded.
