function Get-MeshMindLanHost {
    $candidates = @([System.Net.NetworkInformation.NetworkInterface]::GetAllNetworkInterfaces() |
        Where-Object { $_.OperationalStatus -eq 'Up' -and $_.NetworkInterfaceType -in @('Ethernet','Wireless80211') -and $_.Description -notmatch 'Virtual|Hyper-V|Wi-Fi Direct|VPN|TAP|Loopback' } |
        ForEach-Object { $_.GetIPProperties().UnicastAddresses } |
        Where-Object { $_.Address.AddressFamily -eq 'InterNetwork' -and $_.Address.IPAddressToString -match '^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.)' } |
        ForEach-Object { $_.Address.IPAddressToString } | Select-Object -Unique)
    if ($env:MESHMIND_HOST_IP) {
        if ($env:MESHMIND_HOST_IP -notin $candidates) { throw "MESHMIND_HOST_IP must be a private address on an active physical network adapter. Detected: $($candidates -join ', ')" }
        return $env:MESHMIND_HOST_IP
    }
    if ($candidates.Count -eq 1) { return $candidates[0] }
    if ($candidates.Count -eq 0) { throw 'No active private LAN address detected. Connect to a private network.' }
    throw "Multiple private LAN addresses detected: $($candidates -join ', '). Set MESHMIND_HOST_IP to the one member laptops can reach."
}
