# lan-device-identifier

Lists the devices on your own home network from a Windows PC (PowerShell) and explains what each one is: IP, MAC vendor, hostname and likely device type. It also flags risky open services, on the other devices and on the PC itself.

It works step by step and only escalates when it has to: `ipconfig` and the neighbor table, a ping sweep, a MAC vendor lookup in nmap's local prefix file (no online lookup unless you agree), hostnames from the router's DNS, mDNS/SSDP, and only then a slow nmap scan of the devices that are still unknown. It only reads. It never logs in to a device or tries passwords.

Optional: nmap, for the local MAC vendor database and the last scanning step. No config file.
